"""Exercise the coordination CLI in disposable same-project clones on two hosts.

Run seed once per OS, route in the primary clone, then apply in each target
clone. Transfer only the synthetic observation and contract JSON files.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import subprocess
from pathlib import Path

from aek.cli import main

PROJECT = "aek-coordination-demo"
GROUP = "demo-shared-host"


def cli(root, *args):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        if main(["--root", str(root), *args]):
            raise RuntimeError("AEK fixture command failed")
    return json.loads(output.getvalue())


def git(root, *args):
    fixture_env = os.environ | {
        "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
    }
    return subprocess.check_output([
        "git", "-C", str(root), "-c", "user.name=AEK Demo",
        "-c", "user.email=fixture@example.invalid", "-c", "core.autocrlf=false",
        "-c", "core.hooksPath=/dev/null", *args,
    ], env=fixture_env, text=True, timeout=25).strip()


def data_file(root, key, data):
    # The fixture's data lives outside tracked files.
    name = f".aek/local/{key}.json"
    (root / name).write_text(json.dumps(data), encoding="utf-8")
    return name


def seed(root, identity):
    root.mkdir()
    git(root, "init", "-q", "--initial-branch=main", "--object-format=sha1")
    git(root, "remote", "add", "origin", "https://example.invalid/aek/demo.git")
    (root / "windows.txt").write_bytes(b"base\n")
    (root / "ubuntu.txt").write_bytes(b"base\n")
    git(root, "add", "ubuntu.txt", "windows.txt")
    git(root, "commit", "-qm", "Deterministic demo base")
    cli(root, "init", "--id", PROJECT)
    return cli(root, "environments", "discover", identity, "--group", GROUP)


def route(root, observations):
    for info in observations:
        cli(root, "environments", "register", info["id"], "--observed", "--data", data_file(root, info["id"], info))
    cli(root, "workflow", "start", "demo", "--objective", "Independent fixture file updates",
        "--criterion", "both fixture files reviewed")
    for event, evidence in (
        ("understand", {"scope": "One separate file per OS"}),
        ("diagnose", {"observation": "Two base files", "hypothesis": "Independent changes are possible",
                      "experiment": "Inspect fixture files", "result": "No shared change path", "evidence": "Git base"}),
        ("plan", {"steps": ["Assign independent scopes", "Review each commit on its own host"]}),
    ):
        cli(root, "workflow", "step", "demo", event, "--data", data_file(root, event, evidence))
    base = git(root, "rev-parse", "HEAD")
    packets = {}
    for task, os_name, tool, role in (("windows", "windows", "gcc", "primary"), ("ubuntu", "linux", "clang", "specialist")):
        requirements = {"os": os_name, "provider": "codex", "tools": [tool], "write": True}
        placement = cli(root, "environments", "route", "--data", data_file(root, task + "-route", requirements))
        assert placement["recommended"] == task
        inputs = {
            "task_id": "demo", "role": role, "primary": "fixture-primary", "provider": "codex", "target": task,
            "base": base, "objective": f"Update only {task}.txt", "scope": [f"{task}.txt"],
            "requirements": requirements, "acceptance": ["Expected fixture text"],
            "verification": ["Read the resulting file and inspect the Git diff."],
            "deliverables": ["A reviewed Git commit"], "review": ["Confirm the single changed path"],
        }
        name = data_file(root, task + "-plan", inputs)
        plan = cli(root, "delegate", "plan", task, "--data", name)
        cli(root, "delegate", "plan", task, "--data", name, "--approve", plan["digest"])
        packets[task] = cli(root, "delegate", "export", task)
    return packets


def apply(root, task, filename=None):
    if filename:
        packet = json.loads(filename.read_text(encoding="utf-8-sig"))[task]
        cli(root, "delegate", "adopt", task, "--data", data_file(root, "assignment", packet),
            "--approve", packet["digest"])
    source = cli(root, "delegate", "status", task)
    preview = cli(root, "workspace", "create", task)
    work = cli(root, "workspace", "create", task, "--approve", preview["digest"])
    worktree = Path(work["path"])
    packet = cli(root, "delegate", "handoff", task)
    assert packet["native_launch"]["manual"] and packet["native_launch"]["cwd"] == str(worktree)
    cli(root, "delegate", "handoff", task, "--supplied", "Fixture handoff copied to local deterministic implementer")
    cli(root, "delegate", "step", task, "confirm", "--data",
        data_file(root, "confirm", {"evidence": "Synthetic implementation started locally"}))
    target = f"{task}.txt"
    (worktree / target).write_bytes(b"verified fixture\n")
    git(worktree, "add", target)
    git(worktree, "commit", "-qm", "Update approved fixture path")
    head = git(worktree, "rev-parse", "HEAD")
    result = cli(root, "delegate", "step", task, "return", "--data", data_file(root, "result", {
        "commit": head, "behavior": "Updated approved fixture path", "tests": ["Read fixture text"],
        "criteria": {"Expected fixture text": {"passed": True, "evidence": "Verified fixture text"}},
    }))
    assert result["result"]["changed_files"] == [target]
    cli(root, "delegate", "step", task, "verify", "--data",
        data_file(root, "verified", {"reviewer": "fixture-primary", "evidence": "Reviewed actual Git path and text"}))
    assert (root / target).read_bytes() == b"base\n" and git(root, "rev-parse", "HEAD") == source["base"]
    (worktree / "untracked.txt").write_bytes(b"preserve me\n")
    if main(["--root", str(root), "workspace", "cleanup", task]) != 2:
        raise AssertionError("Dirty worktree cleanup should be blocked")
    (worktree / "untracked.txt").unlink()
    cleanup = cli(root, "workspace", "cleanup", task)
    cli(root, "workspace", "cleanup", task, "--approve", cleanup["digest"])
    assert git(root, "rev-parse", f"refs/heads/aek/{task}") == head
    return {"task": task, "commit": head, "verified": True, "original_unchanged": True,
            "cleanup_retained_branch": True, "manual_fixture_handoff": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["seed", "route", "apply"])
    parser.add_argument("root", type=Path)
    parser.add_argument("values", nargs="*")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.operation == "seed":
        result = seed(root, args.values[0])
    elif args.operation == "route":
        result = route(root, [json.loads(Path(name).read_text(encoding="utf-8-sig")) for name in args.values])
    else:
        result = apply(root, args.values[0], Path(args.values[1]) if len(args.values) > 1 else None)
    print(json.dumps(result, indent=2))
