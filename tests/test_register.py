import pytest
from register import env_file, reconcile, saved_uuid

LABELS = ["self.hosted", "linux", "my.pool"]


class FakeBitbucket:
    def __init__(self, *runners):
        self.runners = list(runners)
        self.created, self.deleted = [], []

    def account_uuid(self):
        return "{account}"

    def list(self):
        return list(self.runners)

    def create(self, name, labels):
        self.created.append(name)
        return runner(name, f"{{new-{name}}}", labels=labels)

    def delete(self, uuid):
        self.deleted.append(uuid)


class FakeSecret(dict):
    def read(self):
        return dict(self)

    def write(self, name, value):
        self.pop(name, None)
        if value is not None:
            self[name] = value


def runner(name, uuid, status="ONLINE", labels=LABELS):
    client = {"id": "id", "secret": "secret"}
    return {"name": name, "uuid": uuid, "labels": labels, "state": {"status": status}, "oauth_client": client}


def saved(*runners):
    return FakeSecret({r["name"]: env_file("{account}", r) for r in runners})


def pool(replicas):
    return {"ci-docker": {"replicas": replicas, "labels": LABELS}}


def test_registers_missing_runners():
    bitbucket, secret = FakeBitbucket(), FakeSecret()
    reconcile(pool(2), bitbucket, secret)
    assert bitbucket.created == ["ci-docker-0", "ci-docker-1"]
    assert saved_uuid(secret["ci-docker-1"]) == "{new-ci-docker-1}"
    assert "OAUTH_CLIENT_SECRET='secret'\n" in secret["ci-docker-0"]


@pytest.mark.parametrize("status", ["ONLINE", "OFFLINE", "UNREGISTERED"])
def test_leaves_registered_runners_alone(status):
    existing = runner("ci-docker-0", "{a}", status)
    bitbucket, secret = FakeBitbucket(existing), saved(existing)
    before = dict(secret)
    reconcile(pool(1), bitbucket, secret)
    assert (bitbucket.created, bitbucket.deleted, dict(secret)) == ([], [], before)


def test_replaces_runner_deleted_in_bitbucket():
    bitbucket, secret = FakeBitbucket(), saved(runner("ci-docker-0", "{gone}"))
    reconcile(pool(1), bitbucket, secret)
    assert saved_uuid(secret["ci-docker-0"]) == "{new-ci-docker-0}"


def test_replaces_runner_whose_credentials_are_lost():
    bitbucket, secret = FakeBitbucket(runner("ci-docker-0", "{a}", "OFFLINE")), FakeSecret()
    reconcile(pool(1), bitbucket, secret)
    assert bitbucket.created == ["ci-docker-0"]
    assert bitbucket.deleted == ["{a}"]


def test_shrinking_waits_for_the_runner_to_go_offline():
    first, second = runner("ci-docker-0", "{a}"), runner("ci-docker-1", "{b}")
    bitbucket, secret = FakeBitbucket(first, second), saved(first, second)
    reconcile(pool(1), bitbucket, secret)
    assert bitbucket.deleted == []
    assert "ci-docker-1" in secret

    second["state"]["status"] = "OFFLINE"
    reconcile(pool(1), bitbucket, secret)
    assert bitbucket.deleted == ["{b}"]
    assert list(secret) == ["ci-docker-0"]


def test_never_touches_other_runners():
    others = [runner("Kubernetes Runner", "{x}", "OFFLINE"), runner("ci-docker-gpu-0", "{y}", "OFFLINE")]
    ours = runner("ci-docker-0", "{a}")
    bitbucket = FakeBitbucket(ours, *others)
    reconcile(pool(1), bitbucket, saved(ours))
    assert bitbucket.deleted == []
