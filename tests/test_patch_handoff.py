import io
import json
import shutil
import subprocess

import pytest
from test_modular_workflow import git, prepare
from test_modular_workflow import project as project_fixture

project = project_fixture

from aek import workflow
from aek import workflow_modules as modules
from aek.core import Store, settings


def test_patch_contract_has_no_worker_write_scope(project):
    with Store(project).transaction() as conn:
        contract = modules.create_contract(project, conn, settings(project)["project"]["id"],
            None, "bug-fixing", {"patch_only": {"attempt": "trial",
                                                "output_files": ["code.py"]}})
        assert contract["files"] == []
        assert contract["base"] is None
        assert contract["patch_only"]["output_files"] == ["code.py"]


PATCH = """diff --git a/code.py b/code.py
--- a/code.py
+++ b/code.py
@@ -1 +1 @@
-value = 1
+value = 2
"""


@pytest.mark.parametrize("reject", [False, True])
def test_replayed_patch_attempt_and_review_gates(project, monkeypatch, tmp_path_factory, reject):
    import hashlib
    import hmac

    from aek import knowledge, patch_handoff, workflow_continuity
    from aek.core import Error

    # The grader acts outside AEK in a disposable clone. The source never changes.
    replay = tmp_path_factory.mktemp("replay")
    git(replay, "clone", "-q", "--no-local", str(project), ".")
    before = (replay / "code.py").read_bytes()
    subprocess.run(["git", "apply", "-"], input=PATCH.encode(), cwd=replay,
                   check=True, capture_output=True, timeout=15)
    patched = (replay / "code.py").read_bytes()
    assert before == b"value = 1\n" and patched == b"value = 2\n"
    assert (project / "code.py").read_bytes() == before
    grade = hashlib.sha256(b"fixture red-green:" + before + patched).hexdigest()
    review = hashlib.sha256(b"simulated human review: exact scoped diff" + PATCH.encode()).hexdigest()
    key = bytes.fromhex("ab" * 32)
    monkeypatch.setenv(patch_handoff.KEY_ENV, key.hex())

    def signature(payload):
        wire = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        return hmac.new(key, b"aek:patch-receipt:v1\0" + wire, "sha256").hexdigest()

    with Store(project).transaction() as conn:
        pid = settings(project)["project"]["id"]
        contract = modules.create_contract(project, conn, pid, None, "bug-fixing",
            {"patch_only": {"attempt": "trial", "output_files": ["code.py"]}})
        workflow.create(conn, "trial", "Fixture", ["correct"], {}, contract=contract)

        def advance(event, value):
            return workflow.advance(conn, project, "trial", event, value)

        for module in contract["modules"]:
            task = prepare(conn, project, "trial")
            out = "output-" + module
            knowledge.knowledge(conn, out, {"kind": "knowledge", "title": "Fixture", "summary": module})
            submit = {"summary": "Fixture", "outputs": ["knowledge:" + out]}
            if module == "implementation":
                receipt = patch_handoff.context(task, PATCH) | {
                    "grader": "grader", "grade_sha256": grade, "reviewer": "reviewer",
                    "review_sha256": review, "replay_passed": True,
                }
                submit |= {"patch": PATCH, "patch_receipt": receipt,
                           "patch_signature": signature(receipt), "discipline_evidence": "Offline fixture"}
                for field, value in (
                    ("attempt", "wrong"), ("base", "a"*40), ("nonce", "wrong"), ("paths", []),
                    ("checkout_identity", "d"*64),
                    ("patch_sha256", "a"*64), ("reviewer", "grader"), ("replay_passed", False),
                    ("output_files", ["code.py", "other.py"]),
                ):
                    invalid = receipt | {field: value}
                    with pytest.raises(Error):
                        advance("execute", submit | {"patch_receipt": invalid, "patch_signature": signature(invalid)})
                with pytest.raises(Error, match="authenticate"):
                    advance("execute", submit | {"patch_signature": "0" * 64})
                (project / "code.py").write_bytes(patched)
                with pytest.raises(Error, match="pinned clean"):
                    advance("execute", submit)
                status = workflow_continuity.resume(project, conn, pid, task)
                assert any("pinned clean" in s for s in status["checks_to_resolve"])
                assert status["scope"]["patch_only"]["output_files"] == ["code.py"]
                (project / "code.py").write_bytes(before)
                advance("execute", submit)
            else:
                advance("submit", submit)
            signed = module in {"implementation", "verification"}
            if signed:
                with pytest.raises(Error, match="signed passing"):
                    advance("verify", {"results": {"correct": {"passed": True, "evidence": "unbound"}}})
            advance("verify", {"results": {"correct": {"passed": True,
                                                      "evidence": grade if signed else "fixture"}}})
            if signed:
                with pytest.raises(Error, match="signed independent review"):
                    advance("review", {"disposition": "accepted", "reviewer": "other", "evidence": review})
            if module == "verification" and reject:
                result = advance("review", {"disposition": "changes-required", "reviewer": "reviewer",
                                             "evidence": "Additional finding", "findings": ["Replace the patch"]})
                assert result["stage"] == "BLOCKED"
                assert result["history"][-1]["evidence"]["restart_required"] is True
                with pytest.raises(Error, match="fresh patch-only task"):
                    advance("resume", {"resolution": "Reuse old receipt"})
                replacement = modules.create_contract(project, conn, pid, None, "bug-fixing",
                    {"patch_only": {"attempt": "revised", "output_files": ["code.py"]}})
                assert replacement["patch_only"]["nonce"] != contract["patch_only"]["nonce"]
                break
            advance("review", {"disposition": "accepted", "reviewer": "reviewer",
                               "evidence": review if signed else "fixture"})
            hand = "handoff-" + module
            knowledge.handoff(conn, hand, {"task_id": "trial", "objective": "Fixture",
                                          "next_action": "Continue"}, root=project, project=pid)
            result = advance("record", {"handoff": hand, "summary": "Fixture"})
            if module == "verification":
                assert result["stage"] == "COMPLETE"
            else:
                advance("next", {})


@pytest.mark.parametrize("bad", [
    PATCH.replace("code.py", "../code.py"),
    PATCH.replace("---", "new file mode 100644\n---", 1),
    PATCH.replace("---", "GIT binary patch\n---", 1),
    PATCH.replace("@@ -1", "@@ -1,2"),
    PATCH + PATCH,
])
def test_patch_parser_rejects_unsupported_patch(bad):
    from aek import patch_handoff
    from aek.core import Error

    with pytest.raises(Error):
        patch_handoff.patch_paths(bad)


@pytest.mark.parametrize("event", ["plan", "execute", "submit"])
def test_patch_only_cli_refuses_identical_copy_before_handoff(project, capsys, monkeypatch, event):
    from aek import cli

    with Store(project).transaction() as conn:
        policy = modules.create_contract(project, conn, settings(project)["project"]["id"], None, "bug-fixing",
            {"patch_only": {"attempt": "trial", "output_files": ["code.py"]}})
        workflow.create(conn, "trial", "Fixture", ["correct"], {}, contract=policy)
        workflow.advance(conn, project, "trial", "understand", {"scope": "Fixture"})
        workflow.advance(conn, project, "trial", "diagnose", {
            "observation": "Baseline", "hypothesis": "Fixture", "experiment": "Read",
            "result": "Seen", "evidence": "Committed fixture",
        })
        if event != "plan":
            workflow.advance(conn, project, "trial", "plan", {"steps": ["Check fixture"]})
    copied = shutil.copytree(project, project.with_name(project.name + "-checkout"))
    def git_state(root):
        def read(*args):
            return subprocess.check_output(["git", "-C", str(root), *args], timeout=15)
        return read("rev-parse", "HEAD"), read("status", "--porcelain")
    assert git_state(copied) == git_state(project)
    assert not git_state(project)[1]
    run = ["--root", str(copied), "workflow"]
    assert cli.main(run + ["context", "trial", "--resume"]) == 0
    resume = json.loads(capsys.readouterr().out)
    assert "Restore the pinned clean patch-only Git worktree" in " ".join(resume["checks_to_resolve"])
    assert "Resolve" in resume["next_action"]
    assert "checkout_identity" not in resume["scope"]["patch_only"]
    payload = json.dumps({"steps": ["Check fixture"], "summary": "Fixture"}).encode()
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(payload)))
    assert cli.main(run + ["step", "trial", event, "--data", "-"]) == 2
    assert "pinned clean Git worktree" in capsys.readouterr().err
    assert cli.main(run + ["context", "trial", "--resume"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["stage"] == ("PLAN" if event == "plan" else "EXECUTE")
