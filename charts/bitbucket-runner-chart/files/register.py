"""Register a Bitbucket runner for each pod, and delete the ones no pool needs."""

import base64
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

BITBUCKET = "https://api.bitbucket.org/2.0"
TOKEN_URL = "https://bitbucket.org/site/oauth2/access_token"
SERVICE_ACCOUNT = "/var/run/secrets/kubernetes.io/serviceaccount"


def request(method, url, headers, body=None, context=None):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30, context=context) as response:
            return json.loads(response.read() or "null")
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:500]
        raise SystemExit(f"{method} {url}: {error.code} {detail}") from None


def basic(user, password):
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


def bitbucket_auth(env):
    if "ATLASSIAN_API_TOKEN" in env:
        return basic(env["ATLASSIAN_EMAIL"], env["ATLASSIAN_API_TOKEN"])
    client = basic(env["BITBUCKET_CLIENT_ID"], env["BITBUCKET_CLIENT_SECRET"])
    token = request("POST", TOKEN_URL, {"Authorization": client}, b"grant_type=client_credentials")
    return f"Bearer {token['access_token']}"


class Bitbucket:
    def __init__(self, auth, workspace):
        self.headers = {"Authorization": auth, "Content-Type": "application/json"}
        self.workspace = f"{BITBUCKET}/workspaces/{urllib.parse.quote(workspace)}"
        self.runners = f"{self.workspace}/pipelines-config/runners"

    def account_uuid(self):
        return request("GET", self.workspace, self.headers)["uuid"]

    def list(self):
        url, runners = f"{self.runners}?pagelen=100", []
        while url:
            page = request("GET", url, self.headers)
            runners += page["values"]
            url = page.get("next")
        return runners

    def create(self, name, labels):
        body = json.dumps({"name": name, "labels": labels}).encode()
        return request("POST", self.runners, self.headers, body)

    def delete(self, uuid):
        request("DELETE", f"{self.runners}/{urllib.parse.quote(uuid)}", self.headers)


class CredentialsSecret:
    """The Secret that runner pods mount, with a shell env file for each runner."""

    def __init__(self, namespace, name):
        host, port = os.environ["KUBERNETES_SERVICE_HOST"], os.environ["KUBERNETES_SERVICE_PORT"]
        host = f"[{host}]" if ":" in host else host
        self.url = f"https://{host}:{port}/api/v1/namespaces/{namespace}/secrets/{name}"
        with open(f"{SERVICE_ACCOUNT}/token") as token:
            self.headers = {
                "Authorization": f"Bearer {token.read()}",
                "Content-Type": "application/merge-patch+json",
            }
        self.context = ssl.create_default_context(cafile=f"{SERVICE_ACCOUNT}/ca.crt")

    def read(self):
        data = request("GET", self.url, self.headers, context=self.context).get("data") or {}
        return {name: base64.b64decode(value).decode() for name, value in data.items()}

    def write(self, name, value):
        encoded = None if value is None else base64.b64encode(value.encode()).decode()
        body = json.dumps({"data": {name: encoded}}).encode()
        request("PATCH", self.url, self.headers, body, self.context)


def env_file(account_uuid, runner):
    client = runner["oauth_client"]
    return (
        f"ACCOUNT_UUID='{account_uuid}'\n"
        f"RUNNER_UUID='{runner['uuid']}'\n"
        f"OAUTH_CLIENT_ID='{client['id']}'\n"
        f"OAUTH_CLIENT_SECRET='{client['secret']}'\n"
    )


def saved_uuid(env):
    match = re.search(r"^RUNNER_UUID='(.*)'$", env, re.MULTILINE)
    return match and match[1]


def reconcile(pools, bitbucket, secret):
    wanted = {f"{pool}-{i}": spec["labels"] for pool, spec in pools.items() for i in range(spec["replicas"])}
    saved = {name: saved_uuid(env) for name, env in secret.read().items()}
    runners = bitbucket.list()
    registered = {runner["uuid"]: runner for runner in runners}

    account_uuid = None
    for name, labels in wanted.items():
        runner = registered.get(saved.get(name))
        if runner is None:
            account_uuid = account_uuid or bitbucket.account_uuid()
            secret.write(name, env_file(account_uuid, bitbucket.create(name, labels)))
            print(f"{name}: registered")
        elif set(runner["labels"]) != set(labels):
            print(
                f"{name}: has labels {sorted(runner['labels'])}, delete it in Bitbucket to apply the new ones"
            )

    still_online = set()
    for runner in runners:
        name, uuid = runner["name"], runner["uuid"]
        if name not in wanted.keys() | saved.keys() or (name in wanted and saved.get(name) == uuid):
            continue
        if runner["state"]["status"] == "ONLINE":
            still_online.add(name)
            print(f"{name}: no longer wanted, waiting for {uuid} to go offline")
        else:
            bitbucket.delete(uuid)
            print(f"{name}: deleted {uuid}")

    for name in saved.keys() - wanted.keys() - still_online:
        secret.write(name, None)


def main():
    with open(sys.argv[1]) as file:
        config = json.load(file)
    reconcile(
        config["pools"],
        Bitbucket(bitbucket_auth(os.environ), config["workspace"]),
        CredentialsSecret(config["namespace"], config["secret"]),
    )


if __name__ == "__main__":
    main()
