#!/usr/bin/env python3
"""Emit an actual read-only CLI projection of a disposable synthetic Store."""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from aek import (
    installation,
    scheduler,
    task_utilization,
    usage_observations,
    workflow,
    workflow_modules,
)
from aek.core import Store, put, settings
from aek.workspace import digest


def smoke(root):
    def git(*args):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, timeout=10)

    git("init", "-q")
    installation.init(root)
    (root / "fixture.txt").write_text("Synthetic evidence.")
    git("add", ".")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "fixture")
    cfg = settings(root)
    project = cfg["project"]["id"]
    with Store(root).transaction() as conn:
        contract = workflow_modules.create_contract(root, conn, project, "planning", None, {})
        workflow.create(conn, "plan", "Synthetic fixture", ["checked"], {}, contract=contract)
        workflow.advance(conn, root, "plan", "understand", {"scope": "Read-only fixture"})
        workflow.advance(conn, root, "plan", "diagnose", {
            "observation": "Synthetic baseline", "hypothesis": "Fixed inputs", "experiment": "Dry compare",
            "result": "Ready", "evidence": "Fixture ledger",
        })
        workflow.advance(conn, root, "plan", "plan", {"steps": ["Inspect fixture"]})
        expected = hashlib.sha256(b"Synthetic fixture").hexdigest()
        data = {"nodes": [{
            "id": "lead", "worker": "worker-lead", "role": "lead", "required": True, "depends_on": [],
            "artifact": "fixture-output", "expected_sha256": expected, "timeout": 4, "retries": 1,
        }]}
        approved = scheduler.preview(root, conn, project, "fixture-graph", "plan", data)
        scheduler.freeze(root, conn, project, "fixture-graph", "plan", data | {
            "review": {"reviewer": "fixture-reviewer", "approval_digest": digest(approved), "evidence_sha256": expected},
        })
        scheduler.update(root, conn, project, "fixture-graph", "launch")
        put(conn, usage_observations.KIND, "cumulative-fixture", {
            "id": "cumulative-fixture", "scope": task_utilization.scope(root, cfg), "provider": "codex",
            "measurement": {"task": "plan", "origin": "operator-attested", "aggregation": "session-snapshot",
                            "coverage": "self", "session": "synthetic-session", "sequence": 3,
                            "assignment": None, "parent_session": None, "cached_input_subset": True},
            "metrics": {"input_tokens": 12, "output_tokens": 4, "cached_input_tokens": 2,
                        "total_tokens": 16, "tool_calls": 0},
        })
    result = subprocess.run(
        [sys.executable, "-m", "aek", "--root", str(root), "monitor", "report", "--graph", "fixture-graph"],
        text=True, capture_output=True, check=True, timeout=15,
    )
    print(json.dumps(json.loads(result.stdout), sort_keys=True))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="aek-monitor-report-") as scratch:
        smoke(Path(scratch).resolve())
