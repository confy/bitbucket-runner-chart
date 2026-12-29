import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parent.parent
CHART = ROOT / "charts/bitbucket-runner-chart"
BASE = {
    "bitbucket": {
        "workspace": "w",
        "credentials": {"secretName": "s", "keys": {"BITBUCKET_CLIENT_ID": "id"}},
    }
}


def render(values):
    command = ["helm", "template", "ci", CHART, "--namespace", "ci", "-f", "-"]
    result = subprocess.run(command, input=yaml.safe_dump(BASE | values), capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    documents = [d for d in yaml.safe_load_all(result.stdout) if d]
    return {(d["kind"], d["metadata"]["name"]): d for d in documents}


def pod_spec(documents, pool):
    return documents["StatefulSet", f"ci-{pool}"]["spec"]["template"]["spec"]


def test_lists_are_added_to_and_the_rest_is_replaced():
    env = [{"name": "A", "value": "1"}]
    documents = render(
        {
            "pools": {"docker": {"replicas": 1, "labels": ["l"]}},
            "shared": {"container": {"env": env, "imagePullPolicy": "Always"}},
            "runner": {"container": {"image": "mine", "imagePullPolicy": "Never"}},
            "pod": {
                "spec": {"containers": [{"name": "extra", "image": "x"}], "terminationGracePeriodSeconds": 5}
            },
        }
    )
    spec = pod_spec(documents, "docker")
    runner, extra = spec["containers"]
    dind = spec["initContainers"][0]
    assert [e["name"] for e in runner["env"]] == ["POD_NAME", "WORKING_DIRECTORY", "A"]
    assert [e["name"] for e in dind["env"]] == ["PRUNE_ABOVE_GIB", "A"]
    assert (runner["image"], runner["imagePullPolicy"], dind["imagePullPolicy"]) == (
        "mine",
        "Never",
        "Always",
    )
    assert extra["name"] == "extra"
    assert spec["terminationGracePeriodSeconds"] == 5


def test_pool_overrides_stay_in_their_pool():
    big = {
        "dind": {
            "container": {"resources": {"limits": {"cpu": "8"}}},
            "storage": {"hostPath": {"path": "/d"}},
        }
    }
    documents = render(
        {
            "pools": {
                "big": {"replicas": 1, "labels": ["l"], **big},
                "small": {"replicas": 1, "labels": ["l"]},
            },
            "dind": {"storage": {"emptyDir": {"sizeLimit": "1Gi"}}},
        }
    )
    big, small = pod_spec(documents, "big"), pod_spec(documents, "small")
    assert big["initContainers"][0]["resources"]["limits"] == {"cpu": "8"}
    assert big["initContainers"][0]["resources"]["requests"]["memory"] == "1Gi"
    assert "limits" not in small["initContainers"][0]["resources"]
    storage = {
        name: next(v for v in s["volumes"] if v["name"] == "docker-data")
        for name, s in {"big": big, "small": small}.items()
    }
    assert storage["big"] == {"name": "docker-data", "hostPath": {"path": "/d"}}
    assert storage["small"] == {"name": "docker-data", "emptyDir": {"sizeLimit": "1Gi"}}


@pytest.mark.parametrize("example", sorted((ROOT / "examples").glob("*.yaml")), ids=lambda path: path.stem)
def test_examples_render(example):
    assert any(kind == "StatefulSet" for kind, _ in render(yaml.safe_load(example.read_text())))
