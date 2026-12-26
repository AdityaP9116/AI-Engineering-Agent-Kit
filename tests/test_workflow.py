import subprocess

import pytest
from plans import owner_approves

from aek import knowledge, workflow
from aek.core import Error, required


def _diagnosis(i=1, hypothesis="Index bounds"):
    return {
        "observation": "width 33 fails", "hypothesis": hypothesis,
        "experiment": f"run reproducer {i}", "result": "mismatch",
        "evidence": f"git:fixture/log-{i}",
    }


def _execute(conn, root, attempt, hypothesis="Index bounds"):
    workflow.advance(conn, root, "task", "diagnose", _diagnosis(attempt, hypothesis))
    workflow.advance(conn, root, "task", "plan", {
        "steps": ["fix boundaries"], "revision_reason": "new bounds evidence",
    })
    owner_approves(root, conn, "task")
    return workflow.advance(conn, root, "task", "execute", {"summary": "Changed guard"})


def _verify(conn, root, passed):
    return workflow.advance(conn, root, "task", "verify", {
        "results": {"matches": {"passed": passed, "evidence": "git:tests/log"}},
    })


def test_stage_gates_recovery_and_handoff(project):
    root, store = project
    with store.transaction() as conn:
        workflow.create(conn, "task", "Fix kernel", ["matches"], {"category": "debugging"})
        with pytest.raises(Error, match="cannot run"):
            workflow.advance(conn, root, "task", "execute", {})
        workflow.advance(conn, root, "task", "understand", {"scope": "shape 33"})
        workflow.advance(conn, root, "task", "block", {"reason": "test fixture missing"})
        workflow.advance(conn, root, "task", "resume", {"resolution": "recovered fixture"})
        _execute(conn, root, 1)
        with pytest.raises(Error, match="every acceptance"):
            workflow.advance(conn, root, "task", "verify", {"results": {}})
        assert _verify(conn, root, False)["stage"] == "DIAGNOSE_OR_RESEARCH"
        with pytest.raises(Error, match="new diagnostic evidence"):
            workflow.advance(conn, root, "task", "diagnose", _diagnosis())
        _execute(conn, root, 2)
        _verify(conn, root, False)
        with pytest.raises(Error, match="Retry limit"):
            workflow.advance(conn, root, "task", "diagnose", _diagnosis(3, "INDEX   BOUNDS"))
        _execute(conn, root, 3, "Alignment assumption")
        _verify(conn, root, True)
        workflow.advance(conn, root, "task", "review", {
            "disposition": "accepted", "reviewer": "fixture", "evidence": "inspected diff",
        })
        knowledge.handoff(conn, "handoff", {
            "task_id": "task", "objective": "Resume kernel work", "next_action": "Benchmark",
        })
        done = workflow.advance(conn, root, "task", "record", {"handoff": "handoff", "summary": "Recorded"})
        assert done["stage"] == "COMPLETE" and done["attempt"] == 3
    with store.transaction(write=False) as conn:
        assert required(conn, "workflow", "task") == done


def _openspec(root):
    folder = root / "openspec/changes/sample-change"
    spec = folder / "specs/capability/spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("Synthetic spec", encoding="utf-8")
    for name in ["proposal", "design", "tasks"]:
        (folder / f"{name}.md").write_text("- [ ] description", encoding="utf-8")
    return folder


def test_openspec_authorization_and_drift(project):
    root, store = project
    folder = _openspec(root)
    with store.transaction() as conn:
        workflow.create(conn, "task", "Large change", ["entry point"], {"complexity": 3}, "sample-change")
        workflow.advance(conn, root, "task", "understand", {"scope": "one entry point"})
        workflow.advance(conn, root, "task", "diagnose", _diagnosis())
        with pytest.raises(Error, match="Unknown plan"):
            workflow.advance(conn, root, "task", "plan", {})
        approval = workflow.approve_plan(conn, root, "sample-change", "reviewer")
        (folder / "tasks.md").write_text("- [x] description", encoding="utf-8")
        assert workflow.openspec_fingerprint(root, "sample-change") == approval["fingerprint"]
        accepted = workflow.advance(conn, root, "task", "plan", {})
        assert accepted["plan"]["change"] == "sample-change"
        (folder / "design.md").write_text("Changed interface", encoding="utf-8")
        with pytest.raises(Error, match="Plan changed"):
            workflow.advance(conn, root, "task", "execute", {"summary": "Changed entry point"})
        workflow.advance(conn, root, "task", "rediagnose", {"reason": "revised interface"})


def test_native_openspec_command_and_incompatible_version(project, monkeypatch):
    root, _ = project
    _openspec(root)
    calls = []

    def command(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, b"2.1.0\n", b"")

    monkeypatch.setattr(workflow, "trusted_command", lambda name, root: "trusted-openspec")
    monkeypatch.setattr(workflow.subprocess, "run", command)
    assert workflow.check_openspec(root, "sample-change")["native_version"] == "2.1.0"
    assert calls == [
        ["trusted-openspec", "--version"],
        ["trusted-openspec", "validate", "sample-change", "--strict"],
    ]
    monkeypatch.setattr(workflow.subprocess, "run", lambda argv, **_: subprocess.CompletedProcess(
        argv, 0, b"1.2.0", b"",
    ))
    with pytest.raises(Error, match="2.x"):
        workflow.check_openspec(root, "sample-change")


def test_revised_plan_required_after_review_block(project):
    root, store = project
    with store.transaction() as conn:
        workflow.create(conn, "task", "Fix kernel", ["matches"], {})
        workflow.advance(conn, root, "task", "understand", {"scope": "kernel inputs"})
        _execute(conn, root, 1)
        _verify(conn, root, True)
        workflow.advance(conn, root, "task", "review", {
            "disposition": "changes-required", "reviewer": "fixture", "evidence": "review",
            "findings": ["Missing edge case"],
        })
        workflow.advance(conn, root, "task", "diagnose", _diagnosis(2))
        with pytest.raises(Error, match="Revision rationale"):
            workflow.advance(conn, root, "task", "plan", {"steps": ["include boundary test"]})
