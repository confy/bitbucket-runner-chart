import os
import subprocess
from pathlib import Path

DRAIN = Path(__file__).parent.parent / "charts/bitbucket-runner-chart/files/runner-drain.sh"
STARTED = "[2026-01-01 00:00:00,000] Setting runner state to executing step.\n"
FINISHED = "[2026-01-01 00:00:01,000] Setting runner state to not executing step.\n"


def drains(tmp_path, log, containers=""):
    """Return whether the script stopped the runner."""
    runner, bin_dir = tmp_path / "uuid", tmp_path / "bin"
    runner.mkdir()
    bin_dir.mkdir()
    (runner / "runner.log").write_text(log)
    for path, body in {
        runner / "docker": f"echo {containers}",
        bin_dir / "pkill": f"touch {tmp_path}/stopped",
    }.items():
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)
    env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "WORKING_DIRECTORY": str(tmp_path)}
    try:
        subprocess.run(["sh", DRAIN], env=env, timeout=1)
    except subprocess.TimeoutExpired:
        pass
    return (tmp_path / "stopped").exists()


def test_stops_an_idle_runner(tmp_path):
    assert drains(tmp_path, STARTED + FINISHED + "Updating runner state to ONLINE\n")


def test_stops_a_runner_that_never_had_a_step(tmp_path):
    assert drains(tmp_path, "")


def test_waits_for_the_step(tmp_path):
    assert not drains(tmp_path, FINISHED + STARTED)


def test_waits_for_running_containers(tmp_path):
    assert not drains(tmp_path, FINISHED, containers="abc123")
