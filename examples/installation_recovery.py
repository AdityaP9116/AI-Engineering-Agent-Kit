"""Exercise a previous-version upgrade using two reviewed local wheels and Python 3.12."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

# Exit after publishing one real adapter. The installed candidate has already
# committed its pending journal, but has not committed the applied operation.
INTERRUPT = """
import os
from aek import project_upgrade
from aek.cli import main

publish = project_upgrade._publish

def stop_after_publish(*args):
    publish(*args)
    os._exit(75)

project_upgrade._publish = stop_after_publish
main()
"""


def command(argv, *, env, data=None, expected=0):
    result = subprocess.run(
        argv, env=env, input=json.dumps(data) if data is not None else None,
        text=True, capture_output=True, timeout=90, check=False,
    )
    if result.returncode != expected:
        raise RuntimeError(f"{argv[0]} exited {result.returncode}: {result.stderr[-600:]}")
    return result.stdout


def snapshot(root):
    """Compare exact project records, independently of the CLI's summary."""
    database = root / ".aek/local/state.sqlite3"
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        return connection.execute(
            "SELECT kind,id,data FROM records "
            "WHERE kind NOT IN ('framework-manifest','framework-operation') ORDER BY kind,id"
        ).fetchall()


def qualify(base, old, candidate, old_version, candidate_version, skill):
    env = os.environ.copy()
    for name in ("AEK_NOTION_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CONTEXT7_API_KEY"):
        env.pop(name, None)
    env.update(
        AEK_HOME=str(base / "home"), UV_TOOL_DIR=str(base / "tools"),
        UV_TOOL_BIN_DIR=str(base / "bin"), UV_PYTHON_DOWNLOADS="never",
    )
    exe = base / "bin" / ("aek.exe" if os.name == "nt" else "aek")
    interpreter = base / "tools/ai-engineering-agent-kit" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    root = base / "project"
    other = base / "new"
    existing = base / "adopt"
    for path in (root, other, existing):
        path.mkdir()
        command(["git", "-C", str(path), "init", "-q"], env=env)

    def aek(*args, data=None, expected=0, project=root):
        codes = ("--data", "-") if data is not None else ()
        raw = command(
            [str(exe), "--root", str(project), *args, *codes],
            env=env, data=data, expected=expected,
        )
        return json.loads(raw) if raw else None

    def install(wheel, expected_version, *, force=False):
        options = ["--force"] if force else []
        command(
            ["uv", "tool", "install", "--offline", "--python", sys.executable, *options, str(wheel)],
            env=env,
        )
        assert command([str(exe), "--version"], env=env).split()[-1] == expected_version

    flags = ("--no-central", "--no-notion-mcp")
    prefix = "# Local review policy\n\nPreserve the independent fixture policy.\n\n"

    def adopt(project, key):
        policy = project / "AGENTS.md"
        policy.write_text(prefix, encoding="utf-8")
        options = ("--id", key, *flags)
        preflight = aek("init", *options, "--dry-run", expected=1, project=project)
        assert preflight["files"]["AGENTS.md"] == "conflict"
        aek("init", *options, expected=2, project=project)
        assert not (project / ".aek").exists()
        assert policy.read_text(encoding="utf-8") == prefix
        proposed = aek("init", *options, "--show-file", "AGENTS.md", project=project)["content"]
        policy.write_text(prefix + proposed, encoding="utf-8")
        assert aek("init", *options, "--dry-run", project=project)["files"]["AGENTS.md"] == "unchanged"
        aek("init", *options, project=project)
        assert aek("validate", project=project)["valid"]
        assert policy.read_text(encoding="utf-8") == prefix + proposed
        return policy

    install(old, old_version)
    custom = adopt(root, "phase13-adoption")

    registration = ("projects", "register", str(root), "--as", "fixture")
    proposal = aek(*registration)
    aek(*registration, "--approve", proposal["digest"])
    registered = aek("projects", "status", "fixture")
    aek("projects", "status", "fixture", "--inspect")
    aek("knowledge", "add", "design", data={
        "kind": "decision", "title": "Keep the original API", "summary": "Retain fixture compatibility",
        "alternatives": "Rename the fixture API", "reversal_conditions": "Public contract changes",
    })
    aek("workflow", "start", "fixture", "--objective", "Verify the fixture", "--criterion", "result")
    for step, data in [
        ("understand", {"scope": "fixture"}),
        ("diagnose", {"observation": "Baseline recorded", "hypothesis": "Fixture is reproducible",
                      "experiment": "Use fixed inputs", "result": "Matches", "evidence": "git:fixture"}),
        ("plan", {"steps": ["Check fixture"]}),
        ("execute", {"summary": "Executed fixture check"}),
        ("verify", {"results": {"result": {"passed": True, "evidence": "Fixed expected value"}}}),
        ("review", {"disposition": "accepted", "reviewer": "fixture", "evidence": "Checked result"}),
    ]:
        aek("workflow", "step", "fixture", step, data=data)
    aek("handoff", "create", "next", data={
        "task_id": "fixture", "objective": "Retain result", "next_action": "Consult verified evidence",
    })
    aek("workflow", "step", "fixture", "record", data={"handoff": "next", "summary": "Recorded"})
    assert aek("workflow", "show", "fixture")["stage"] == "COMPLETE"
    source_records = snapshot(root)
    preserved = {p: p.read_bytes() for p in (root / ".aek/project.toml", custom)}
    private = root / ".aek/local"
    backup = base / "backup"
    shutil.copytree(private, backup)

    install(candidate, candidate_version, force=True)
    adopt(existing, "phase13-candidate-adoption")
    aek("doctor", project=other)
    aek("init", "--id", "phase13-fresh", *flags, "--dry-run", project=other)
    assert not (other / ".aek").exists()
    aek("init", "--id", "phase13-fresh", *flags, project=other)
    assert aek("validate", project=other)["valid"]
    core = {row["name"]: row["readiness"] for row in
            aek("integrations", "--project", project=other)["integrations"]}
    assert core["graphify"]["configuration"] == core["serena"]["configuration"] == "disabled"
    assert core["notion-rest"]["authorization"] == "required"
    with (existing / ".aek/project.toml").open("a", encoding="utf-8") as stream:
        stream.write("\n[intelligence]\ngraphify = true\n")
    custom_status = {row["name"]: row["readiness"] for row in
                     aek("integrations", "--project", project=existing)["integrations"]}
    assert custom_status["graphify"]["configuration"] == "configured"
    assert custom_status["graphify"]["qualification"] == "not-qualified"
    new_registration = ("projects", "register", str(other), "--as", "second")
    second = aek(*new_registration)
    aek(*new_registration, "--approve", second["digest"])
    assert not aek("handoff", "list", project=other)
    assert aek("projects", "status", "fixture") == registered
    assert snapshot(root) == source_records

    preview = aek("upgrade", "--dry-run")
    changes = preview["changes"]
    assert set(changes) == {
        f"{provider}/skills/{skill}/SKILL.md"
        for provider in (".agents", ".claude")
    }
    original = {name: (root / name).read_bytes() for name in changes}
    assert all(change["before"] and change["before"] != change["after"] for change in changes.values())
    aek("upgrade", "--approve", "0" * 64, expected=2)
    assert all((root / name).read_bytes() == original[name] for name in changes)
    command(
        [str(interpreter), "-c", INTERRUPT, "--root", str(root),
         "upgrade", "--approve", preview["digest"]],
        env=env, expected=75,
    )
    assert sum((root / name).read_bytes() != previous for name, previous in original.items()) == 1
    assert aek("upgrade", "history")[0]["state"] == "pending"
    pending = aek("upgrade", "--dry-run")
    assert pending["state"] == "pending" and pending["digest"] == preview["digest"]
    assert aek("upgrade", "--approve", pending["digest"])["state"] == "applied"
    for name, change in changes.items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == change["after"]
    assert aek("validate")["valid"]
    assert snapshot(root) == source_records
    assert all(path.read_bytes() == content for path, content in preserved.items())
    assert aek("projects", "status", "fixture") == registered

    rollback = aek("upgrade", "rollback", pending["digest"])
    assert aek("upgrade", "rollback", pending["digest"], "--approve", rollback["digest"])["state"] == "applied"
    assert all((root / name).read_bytes() == content for name, content in original.items())
    assert snapshot(root) == source_records
    private.rename(base / "post-rollback-store")
    shutil.copytree(backup, private)
    assert snapshot(root) == source_records
    assert aek("workflow", "show", "fixture")["stage"] == "COMPLETE"
    assert "next" in json.dumps(aek("handoff", "list"))
    assert aek("projects", "status", "fixture") == registered
    assert all(path.read_bytes() == content for path, content in preserved.items())
    install(old, old_version, force=True)
    assert aek("validate")["valid"]
    return {"old": old_version, "candidate": candidate_version, "changed": sorted(changes),
            "records": len(source_records), "recovered_pending": True, "rollback": True,
            "backup_restored": True, "python": sys.version.split()[0]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--from-version", default="0.4.0")
    parser.add_argument("--to-version", default="0.4.1")
    parser.add_argument("--changed-skill", default="aek-project-initialization")
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 12):
        parser.error("run with the Python 3.12 interpreter to qualify")
    with TemporaryDirectory(prefix="aek-phase13-") as directory:
        result = qualify(Path(directory), args.old.resolve(strict=True), args.candidate.resolve(strict=True),
                         args.from_version, args.to_version, args.changed_skill)
    for label, path in (("old_sha256", args.old), ("candidate_sha256", args.candidate)):
        with path.open("rb") as wheel:
            result[label] = hashlib.file_digest(wheel, "sha256").hexdigest()
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
