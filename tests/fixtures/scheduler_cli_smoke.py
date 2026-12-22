#!/usr/bin/env python3
"""Run the Phase 2 fake scheduler through newly started CLI processes."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

EXPECTED = "offline fixture read-only proof"


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def run(root, env):
    def aek(*args, data=None, expected=0):
        if data is not None:
            args += ("--data", "-")
        result = subprocess.run(
            [sys.executable, "-m", "aek", "--root", str(root), *args], cwd=root, env=env, text=True, check=False,
            input=json.dumps(data) if data is not None else None, capture_output=True, timeout=15,
        )
        if result.returncode != expected:
            raise RuntimeError((args, result.returncode, result.stderr))
        return json.loads(result.stdout) if expected == 0 else result.stderr.strip()

    def git(*args):
        subprocess.run(["git", *args], cwd=root, env=env, check=True, capture_output=True, timeout=15)

    git("init", "-q")
    aek("init", "--id", "scheduler-fixture")
    (root / "fixture.txt").write_text("Synthetic read-only fixture.")
    git("add", ".")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "Fixture")
    aek("workflow", "start", "parent", "--module", "planning", "--objective", "Check a fixture",
        "--criterion", "checked")
    aek("workflow", "step", "parent", "understand", data={"scope": EXPECTED})
    aek("workflow", "step", "parent", "diagnose",
        data={"observation": "Fixture present", "hypothesis": "Expected evidence", "experiment": "Dry parse",
              "result": "Consistent", "evidence": "Synthetic fixture proof"})
    aek("workflow", "step", "parent", "plan", data={"steps": ["Compare independent result"]})
    graph = {
        "nodes": [{"id": "lead", "worker": "fake-worker", "role": "lead", "required": True,
                   "depends_on": [], "artifact": "fixture-output", "expected_sha256": sha(EXPECTED),
                   "timeout": 5, "retries": 1}],
    }
    reviewed = aek("scheduler", "preview", "smoke", "--workflow", "parent", data=graph)
    aek("scheduler", "freeze", "smoke", "--workflow", "parent",
        data=graph | {"review": {"reviewer": "independent-reviewer", "approval_digest": reviewed["approval_digest"],
                                 "evidence_sha256": sha("reviewed synthetic graph")}})
    launched = aek("scheduler", "launch", "smoke")["launched"]
    assert len(launched) == 1
    ownership = {key: launched[0][key] for key in ("worker", "attempt", "launch_id")}
    assert aek("scheduler", "launch", "smoke")["launched"] == []
    assert "required" in aek("scheduler", "finish", "smoke", expected=2)
    aek("scheduler", "receipt", "smoke", "lead",
        data=ownership | {"event_id": "accepted", "outcome": "accepted", "evidence_sha256": sha("accepted receipt")})
    aek("scheduler", "complete", "smoke", "lead",
        data=ownership | {"event_id": "returned", "artifact": "fixture-output", "artifact_sha256": sha(EXPECTED)})
    aek("scheduler", "verify", "smoke", "lead",
        data=ownership | {"event_id": "verified", "verifier": "independent-test", "result": "passed",
                          "artifact_sha256": sha(EXPECTED), "evidence_sha256": sha("independent fixture test")})
    result = aek("scheduler", "finish", "smoke")
    assert result["state"] == "finished" and len(result["fan_in"]) == 64
    return {
        "fake_worker_only": True, "no_duplicate_launch": True, "scheduler_state": result["state"],
        "parent_stage": aek("workflow", "show", "parent")["stage"], "verify_events": len(result["events"]),
    }


if __name__ == "__main__":
    env = os.environ.copy()
    with tempfile.TemporaryDirectory(prefix="aek-scheduler-fixture-") as directory:
        sandbox = Path(directory)
        home, project = sandbox / "home", sandbox / "project"
        home.mkdir()
        project.mkdir()
        env.update(HOME=str(home), AEK_HOME=str(home / ".aek"), GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0", PYTHONDONTWRITEBYTECODE="1")
        print(json.dumps(run(project, env), sort_keys=True))
