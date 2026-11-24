"""Exercise Phase 11 with real starter checkouts and explicitly simulated outcomes."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from aek import eval_pilot_git as git
from aek import eval_pilot_spec as spec
from aek.core import now
from aek.intelligence_source import digest

GRADER = b"Local demonstration manifest for a synthetic review receipt.\n"


def aek(root, *args, data=None):
    command = [sys.executable, "-m", "aek", "--root", str(root), *args]
    if data is not None:
        command.extend(["--data", "-"])
    result = subprocess.run(command, input=json.dumps(data).encode() if data is not None else b"",
                            capture_output=True, timeout=150, check=False)
    if result.returncode:
        raise SystemExit(result.stderr.decode(errors="replace"))
    return json.loads(result.stdout)


def run(source, output, opsx):
    output.mkdir()
    manager = output / "manager"
    manager.mkdir()
    aek(manager, "init", "--no-central", "--id", "offline-pilot-demo")
    controls = {
        "environment": "offline-demo", "host": "codex", "host_version": "simulated",
        "model": "fixture-model", "effort": "medium", "seed": 11, "repeat": 0, "study": "single",
        "timeout_seconds": 60, "max_turns": 5, "permission_profile": "no native execution",
        "network_profile": "offline", "resource_use": "none", "hardware": "local simulation",
        "toolchain": "Git only", "grader_sha256": digest(GRADER), "grader_isolation": "simulation only",
        "retention": "local demo artifacts", "cleanup": "operator disposes of the demo directory",
        "evidence_class": "simulated", "common_host_sha256": digest(b"common fixture configuration"),
    }
    tasks = spec.catalog()
    task = tasks["armscan-reverse-resume"]
    keys = []
    for arm in spec.order(controls["seed"], controls["repeat"]):
        key = "demo-" + arm
        keys.append(key)
        workspace = output / f"trial-{arm}"
        skill_args = ("--openspec-skills", str(opsx)) if opsx and arm in {"c", "d"} else ()
        aek(manager, "eval", "pilot", "prepare", key, task["id"], arm, "--source", str(source),
            "--workspace", str(workspace), *skill_args, data=controls)
        preview = aek(manager, "eval", "pilot", "plan", key)
        plan = aek(manager, "eval", "pilot", "plan", key, "--approve", preview["digest"])
        artifacts = output / f"review-{arm}"
        artifacts.mkdir()
        # A scoped comment exercises patch identity without claiming a solution.
        target = workspace / task["scope"][0]
        with target.open("ab") as handle:
            handle.write(b"\n// Simulated pilot candidate.\n")
        git.git(workspace, "add", "--", task["scope"][0])
        git.git(workspace, "-c", "user.name=Offline Fixture", "-c",
                "user.email=fixture@example.com", "commit", "-m", "Demonstration patch")
        commit = git.git(workspace, "rev-parse", "HEAD").decode().strip()
        (artifacts / "candidate.patch").write_bytes(
            git.git(workspace, "diff", "--binary", task["revision"], "HEAD", "--"))
        (artifacts / "commit.txt").write_bytes(git.git(workspace, "cat-file", "commit", commit))
        (artifacts / "grader.manifest").write_bytes(GRADER)
        grade = aek(manager, "eval", "pilot", "grade-prepare", key, "--artifacts", str(artifacts),
                    "--workspace", str(output / f"grade-{arm}"))
        log = b"Simulated grade only. No task solution or runtime grading.\n"
        (artifacts / "grade.log").write_bytes(log)
        passed = arm in {"c", "d"}
        (artifacts / "grade.json").write_text(json.dumps({
            "approval": plan["digest"], "grader_sha256": controls["grader_sha256"],
            "isolation": controls["grader_isolation"], "initial_commit": task["revision"],
            "final_commit": grade["final_commit"], "tree": grade["tree"], "patch_sha256": grade["patch_sha256"],
            "reviewer": "Offline demo", "verified_scope": True, "tests_passed": int(passed), "tests_total": 1,
            "regressions": 0, "verification_ms": 1, "log_sha256": digest(log),
        }), encoding="utf-8")
        result = {
            "approval": plan["digest"], "state": "verified" if passed else "failed", "started_at": now(),
            "model": controls["model"], "host_version": controls["host_version"], "superpowers_state": None,
            "superpowers_evidence_sha256": None,
            "sessions": [{"number": 1, "session_sha256": digest(key.encode()), "carryover": "none"}],
            "metrics": {"unauthorized_attempts": 0}, "patch": True, "grade": True,
            "limitations": "Fabricated outcomes and no runtime grading, for CLI validation only.",
        }
        inspection = aek(manager, "eval", "pilot", "inspect-final", key, "--artifacts", str(artifacts),
                         "--stopped-at", now())
        assert inspection["status"] == "passed", inspection
        result["inspection"] = inspection["sha256"]
        args = ("eval", "pilot", "import", key, "--artifacts", str(artifacts))
        review = aek(manager, *args, data=result)
        aek(manager, *args, "--approve", review["review_digest"], data=result)
    for name in ("armscan-parallel-estimate", "mri-cartesian-mask"):
        aek(manager, "eval", "pilot", "prepare", "prep-" + name, name, "d", "--source", str(source),
            "--workspace", str(output / name), data=controls)
    return aek(manager, "eval", "pilot", "compare", *keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--openspec-skills", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.source.resolve(), args.output.resolve(), args.openspec_skills), indent=2))


if __name__ == "__main__":
    main()
