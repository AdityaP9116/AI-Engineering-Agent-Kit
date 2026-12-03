"""Qualify source and installed AEK in a new disposable directory."""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from installation_recovery import INTERRUPT, command, snapshot


def cli(python, root, env, *args, data=None, expected=0):
    payload = ["--data", "-"] if data is not None else []
    result = command(
        [str(python), "-m", "aek", "--root", str(root), *args, *payload],
        env=env, data=data, expected=expected,
    )
    return json.loads(result) if result else None


def smoke(python, base, env):
    profiles = ("ml-research", "ai-kernels", "general", "full-stack")
    for profile in profiles:
        root = base / profile
        root.mkdir(parents=True)
        flags = ("--profile", profile, "--no-central", "--no-notion-mcp")
        cli(python, root, env, "init", "--dry-run", *flags)
        assert not list(root.iterdir())
        cli(python, root, env, "init", *flags)
        assert cli(python, root, env, "validate")["valid"]
        has_profile = (root / ".aek/PROFILE.md").read_text(encoding="utf-8").startswith(
            "# full-stack engineering profile"
        )
        assert has_profile == (profile == "full-stack")

    research = base / "ml-research"
    cli(python, research, env, "research", "new-phase", "fixture", data={
        "objective": "Study the synthetic measurement", "questions": ["What was recorded?"],
    })
    cli(python, research, env, "research", "add", "fixture", "source", "notes", data={
        "title": "Fixture notes", "reference": "git:fixture/notes.md",
        "method": "Read the synthetic record", "limitations": "Synthetic",
        "chronology": {
            "type": "documentary-observation", "occurred_at": "2026-01-01T00:00:00Z",
            "revision": "fixture-v1",
        },
    })
    review = cli(python, research, env, "research", "show", "fixture", "--review")
    assert "fixture-v1" in json.dumps(review)
    assert cli(python, base / "ai-kernels", env, "eval", "run")["passed"]

    learning = base / "general"
    command(["git", "-C", str(learning), "init", "-q"], env=env)
    (learning / "recipe.py").write_bytes(b"def servings(n):\n    return n * 2\n")
    command(["git", "-C", str(learning), "add", "recipe.py"], env=env)
    records = snapshot(learning)
    reading = cli(python, learning, env, "intelligence", "understand", "recipe.py")
    assert reading["reading_path"][0]["evidence"][0]["line"] == 1
    assert snapshot(learning) == records

    plans = []
    for profile in profiles:
        root = base / profile
        plan = cli(python, root, env, "upgrade", "--dry-run")
        assert not plan["changes"] and not plan["adopt"]
        plans.append({"profile": profile, "digest": plan["digest"], "changes": []})
    return plans


def recovery(previous, candidate, root, env):
    root.mkdir()
    cli(previous, root, env, "init", "--no-central", "--no-notion-mcp")
    cli(previous, root, env, "handoff", "create", "migration", data={
        "objective": "Preserve a synthetic record", "next_action": "Read after recovery",
    })
    records = snapshot(root)
    config = (root / ".aek/project.toml").read_bytes()
    clean = cli(candidate, root, env, "upgrade", "--dry-run")
    assert not clean["changes"] and not clean["adopt"]

    # Seed two missing managed files in this fixture to create a repair case.
    paths = [".agents/skills/aek-context-optimization/SKILL.md",
             ".claude/skills/aek-context-optimization/SKILL.md"]
    original = {path: (root / path).read_bytes() for path in paths}
    for path in paths:
        (root / path).unlink()
    plan = cli(candidate, root, env, "upgrade", "--dry-run")
    assert set(plan["changes"]) == set(paths)
    assert all(not (root / path).exists() for path in paths)
    cli(candidate, root, env, "upgrade", "--approve", "0" * 64, expected=2)
    command([str(candidate), "-c", INTERRUPT, "--root", str(root), "upgrade",
             "--approve", plan["digest"]], env=env, expected=75)
    assert sum((root / path).exists() for path in paths) == 1
    pending = cli(candidate, root, env, "upgrade", "history")[0]
    assert pending["state"] == "pending"
    assert cli(candidate, root, env, "upgrade", "--approve", plan["digest"])["state"] == "applied"
    assert all((root / path).read_bytes() == original[path] for path in paths)
    rollback = cli(candidate, root, env, "upgrade", "rollback", plan["digest"])
    result = cli(candidate, root, env, "upgrade", "rollback", plan["digest"],
                 "--approve", rollback["digest"])
    assert result["state"] == "applied" and all(not (root / path).exists() for path in paths)
    assert (root / ".aek/project.toml").read_bytes() == config
    assert snapshot(root) == records
    assert "migration" in json.dumps(cli(candidate, root, env, "handoff", "list"))
    return {"clean_migration_changes": 0, "repaired_then_rolled_back": len(paths),
            "interruption_exit": 75, "preserved_records": len(records)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "candidate_python", "previous_python"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--work-parent", type=Path)
    args = parser.parse_args()
    source, candidate, previous = (
        p.resolve(strict=True) for p in (args.source, args.candidate_python, args.previous_python)
    )
    # Keep the venv launchers as supplied. Resolving their symlinks bypasses the venv on Linux.
    candidate, previous = args.candidate_python.absolute(), args.previous_python.absolute()
    with TemporaryDirectory(prefix="aek-phase-f-smoke-", dir=args.work_parent) as directory:
        root = Path(directory)
        env = {k: v for k, v in os.environ.items() if k.upper() in {
            "PATH", "SYSTEMROOT", "WINDIR", "PATHEXT", "COMSPEC", "WSL_DISTRO_NAME",
        }}
        env.update(AEK_HOME=str(root / "management"), HOME=directory, USERPROFILE=directory,
                   LOCALAPPDATA=directory, TMP=directory, TEMP=directory, TMPDIR=directory,
                   GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                   PYTHONDONTWRITEBYTECODE="1")
        assert shutil.which("git", path=env.get("PATH"))
        results = {
            "source_portfolio_preview": smoke(sys.executable, root / "source", env | {
                "PYTHONPATH": str(source / "src"),
            }),
            "installed_portfolio_preview": smoke(candidate, root / "installed", env),
            "migration": recovery(previous, candidate, root / "migration", env),
        }
        print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
