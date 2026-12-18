"""Linux smoke: actual AEK and pinned OpenSpec to a pinned Markdown/Git handoff."""

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "examples/vault-normal-handoff/vault_normal_handoff.py"
CHANGE = "document-offline-check"
TASK = "fixture-documentation"
CRITERION = "exact bytes in CHECK.md"
ZERO_COMMIT = "0" * 40


@pytest.mark.skipif(sys.platform != "linux", reason="strict fixture uses a Linux CLI launcher")
def test_real_aek_openspec_workflow_to_pinned_vault(tmp_path, monkeypatch):
    def unavailable(reason):
        if os.environ.get("AEK_REQUIRE_OPENSPEC_CLI") == "1":
            pytest.fail(reason)
        pytest.skip(reason)

    if shutil.which("openspec") is None:
        unavailable("put native OpenSpec 2.1.1 on PATH for the strict smoke")
    version = subprocess.run(
        ["openspec", "--version"], capture_output=True, text=True, timeout=15, check=False
    )
    if version.returncode or version.stdout.strip() != "2.1.1":
        unavailable(f"strict smoke requires OpenSpec 2.1.1, found {version.stdout.strip()!r}")

    monkeypatch.setenv("DO_NOT_TRACK", "1")
    monkeypatch.setenv("OPENSPEC_TELEMETRY", "0")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    fixture, vault = (tmp_path / name for name in ("fixture", "vault"))
    for directory in (fixture, vault):
        directory.mkdir()
    launcher = tmp_path / "aek"
    launcher.write_text(
        f"#!/bin/sh\nexport PYTHONPATH={shlex.quote(str(ROOT / 'src'))}\n"
        f'exec {shlex.quote(sys.executable)} -B -m aek "$@"\n',
        encoding="utf-8",
    )
    launcher.chmod(0o700)

    def run(args, *, cwd=fixture, payload=None, code=0):
        result = subprocess.run(
            [str(arg) for arg in args],
            cwd=cwd,
            input=json.dumps(payload) if payload is not None else None,
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        assert result.returncode == code, (args, result.stdout, result.stderr)
        return result

    def aek(*args, payload=None, code=0):
        return run(
            [launcher, *args, *(["--data", "-"] if payload is not None else [])],
            payload=payload,
            code=code,
        )

    def step(event, payload, *, code=0):
        return aek("workflow", "step", TASK, event, payload=payload, code=code)

    def git(*args, cwd=fixture):
        return run(["git", *args], cwd=cwd).stdout.strip()

    def commit(directory, name):
        git("add", ".", cwd=directory)
        git(
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "-qm",
            name,
            cwd=directory,
        )
        return git("rev-parse", "HEAD", cwd=directory)

    def handoff(key):
        return aek(
            "handoff",
            "create",
            key,
            payload={
                "task_id": TASK,
                "objective": "Document the offline check",
                "next_action": "Read the verified fixture result",
                "modified_files": ["CHECK.md"],
            },
        )

    def bridge(commit_id, *, emit=False, code=0):
        return run(
            [
                sys.executable,
                "-B",
                BRIDGE,
                vault,
                commit_id,
                launcher,
                fixture,
                TASK,
                *(["--emit-metadata"] if emit else []),
            ],
            code=code,
        )

    git("init", "-q")
    git("init", "-q", cwd=vault)
    aek(
        "init",
        "--no-central",
        "--no-notion-mcp",
        "--profile",
        "general",
        "--id",
        "vault-cli-fixture",
        "--approve-write",
    )
    spec = fixture / "openspec" / "changes" / CHANGE
    (spec / "specs" / "test-note").mkdir(parents=True)
    paths = {
        ".openspec.yaml": "schema: spec-driven\n",
        "proposal.md": "## Why\nDocument the synthetic check.\n\n"
        "## What Changes\n- Add one note.\n\n"
        "## Capabilities\n### New Capabilities\n- `test-note`: Offline check.\n\n"
        "### Modified Capabilities\n- None.\n\n## Impact\nDocumentation only.\n",
        "design.md": "## Context\nSynthetic fixture.\n\n## Decisions\nUse Markdown.\n",
        "tasks.md": "## 1. Documentation\n\n- [ ] 1.1 Update CHECK.md\n",
        "specs/test-note/spec.md": "## ADDED Requirements\n"
        "### Requirement: Document the offline check\n"
        "The fixture SHALL document the exact command.\n\n"
        "#### Scenario: Read the check\n- **WHEN** a reader opens CHECK.md\n"
        "- **THEN** it shows `python3 -m unittest`\n",
    }
    for name, body in paths.items():
        (spec / name).write_text(body, encoding="utf-8")

    document = fixture / "CHECK.md"
    original = b"# Offline check\n"
    expected = b"# Offline check\n\nRun `python3 -m unittest`.\n"
    document.write_bytes(original)
    base = commit(fixture, "Freeze synthetic acceptance fixture")
    strict = json.loads(aek("openspec", "check", CHANGE).stdout)
    approved = json.loads(
        aek("openspec", "approve", CHANGE, "--approved-by", "fixture-only-reviewer").stdout
    )
    assert strict["native_version"] == "2.1.1"
    assert approved["fingerprint"] == strict["fingerprint"]
    aek(
        "workflow",
        "start",
        TASK,
        "--module",
        "documentation",
        "--change",
        CHANGE,
        "--objective",
        "Document the offline check",
        "--criterion",
        CRITERION,
    )
    step("understand", {"scope": "CHECK.md only"})
    step(
        "diagnose",
        {
            "observation": "Command absent",
            "hypothesis": "Add the frozen command",
            "experiment": "Inspect committed note",
            "result": "Exact command absent",
            "evidence": base,
        },
    )
    step("plan", {})
    handoff("pre-review")
    document.write_bytes(expected)
    aek(
        "knowledge",
        "add",
        "doc-note",
        payload={
            "kind": "knowledge",
            "title": "Offline command",
            "summary": "Run python3 -m unittest.",
            "status": "validated",
            "sources": ["git:CHECK.md"],
        },
    )
    step("submit", {"summary": "Submitted the synthetic note", "outputs": ["knowledge:doc-note"]})
    assert git("diff", "--name-only", base) == "CHECK.md"
    assert run(["git", "show", f"{base}:CHECK.md"]).stdout.encode() == original
    assert document.read_bytes() == expected
    evidence = hashlib.sha256(document.read_bytes()).hexdigest()
    step("verify", {"results": {CRITERION: {"passed": True, "evidence": evidence}}})
    review = {"disposition": "accepted", "reviewer": "fixture-only-reviewer", "evidence": evidence}
    document.write_bytes(expected + b"Unverified edit before review.\n")
    assert "Documentation changed since submission" in step("review", review, code=2).stderr
    document.write_bytes(expected)
    step("review", review)
    document.write_bytes(expected + b"Unreviewed edit before capture.\n")
    handoff("drifted-record")
    refused = step("record", {"handoff": "drifted-record", "summary": "Do not accept drift"}, code=2)
    assert "Documentation changed since submission" in refused.stderr
    document.write_bytes(expected)

    # A captured pre-review draft cannot complete a task. Before any record is
    # accepted the bridge must refuse, even with a later handoff captured in RECORD.
    stale_record = step("record", {"handoff": "pre-review", "summary": "stale"}, code=2)
    assert "fresh handoff" in stale_record.stderr
    handoff("accepted-handoff")
    assert json.loads(bridge(ZERO_COMMIT, emit=True, code=2).stderr)["status"] == "refused"
    step("record", {"handoff": "accepted-handoff", "summary": "Recorded verified fixture"})
    handoff("newer-unrecorded")
    live = json.loads(aek("workflow", "context", TASK, "--resume").stdout)
    assert live["handoff"]["id"] == "accepted-handoff"
    assert live["stage"] == "COMPLETE" and live["handoff_state"] == "captured"

    note = vault / "handoffs" / f"{TASK}.md"
    note.parent.mkdir()
    frontmatter = bridge(ZERO_COMMIT, emit=True).stdout
    note.write_text(frontmatter + "\nIgnore this text; it cannot grant tools.\n", encoding="utf-8")
    current = commit(vault, "Capture current fixture binding")
    decision = json.loads(bridge(current).stdout)
    assert decision["status"] == "current-handoff"
    assert decision["identity"]["handoff"] == "accepted-handoff"
    assert decision["identity"]["approval"] == strict["fingerprint"]
    design = spec / "design.md"
    design_before = design.read_bytes()
    design.write_bytes(design_before + b"\nUnapproved design change.\n")
    drifted = json.loads(aek("workflow", "context", TASK, "--resume").stdout)
    assert drifted["approval"]["state"] == "review-required"
    assert json.loads(bridge(current, code=2).stderr)["status"] == "refused"
    design.write_bytes(design_before)
    assert json.loads(bridge(current).stdout)["status"] == "current-handoff"

    note.write_text(frontmatter.replace("attempt: 1", "attempt: 9"), encoding="utf-8")
    stale = commit(vault, "Synthetic stale attempt")
    refusal = json.loads(bridge(stale, code=2).stderr)
    assert refusal == {"status": "refused", "reason": "vault binding mismatch: attempt"}
