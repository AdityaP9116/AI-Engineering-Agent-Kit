import json
import shutil
import subprocess

import pytest

from aek import cli, installation, knowledge, scholarly, workflow, workflow_continuity
from aek import workflow_modules as modules
from aek.core import Error, Store, put, required, settings


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True, timeout=20)


@pytest.fixture
def project(tmp_path):
    root = tmp_path.resolve()
    git(root, "init", "-q")
    installation.init(root)
    (root / "code.py").write_bytes(b"value = 1\n")
    git(root, "add", ".")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "base")
    return root


def new(conn, root, key, module, data=None, change=None):
    contract = modules.create_contract(root, conn, settings(root)["project"]["id"], module, None, data or {})
    return workflow.create(conn, key, "Fixture", ["correct"], {}, change, contract=contract)


def prepare(conn, root, key):
    workflow.advance(conn, root, key, "understand", {"scope": "Fixture"})
    workflow.advance(conn, root, key, "diagnose", {
        "observation": "Baseline", "hypothesis": "Fixture", "experiment": "Read evidence",
        "result": "Observed", "evidence": "git:code.py",
    })
    data = {"steps": ["Check fixture"]}
    if modules.current(required(conn, "workflow", key)["contract"]) == "implementation":
        data["execution_discipline"] = {"lane": "degraded-offline", "reason": "No native fixture host"}
    return workflow.advance(conn, root, key, "plan", data)


@pytest.mark.parametrize("module", ["research", "planning", "verification"])
def test_complexity_alone_does_not_require_implementation_spec_for_read_only_module(project, module):
    with Store(project).transaction() as conn:
        contract = modules.create_contract(project, conn, settings(project)["project"]["id"], module, None, {})
        workflow.create(conn, "documentary", "Review documentary evidence", ["Evidence"], {"complexity": 3},
                        contract=contract)
        assert prepare(conn, project, "documentary")["stage"] == "EXECUTE"
        with pytest.raises(Error, match="Use execute for scoped implementation"):
            workflow.advance(conn, project, "documentary", "execute", {})
        workflow.create(conn, "high-risk", "High-consequence review", ["Evidence"], {"risk": 3},
                        contract=contract)
        with pytest.raises(Error, match="approved OpenSpec"):
            prepare(conn, project, "high-risk")


def test_research_guidance_tracks_approval_without_rewriting_the_original_note(project):
    from aek import research, scientific

    cfg = settings(project)
    with Store(project).transaction() as conn:
        phase = research.new_phase(conn, "documentary", {
            "objective": "Review evidence", "questions": ["What is supported?"],
            "next_action": "Review and approve the plan",
        })
        plan = {"motivation": "Review evidence", "scope": "Local files",
                "stopping_condition": "Reviewed findings", "reviewed_by": "fixture"}
        preview = scientific.plan(conn, cfg, phase, plan, None)
        assert scientific.current_guidance(cfg, phase)["plan_approval"] == "not-recorded"
        scientific.plan(conn, cfg, phase, plan, preview["digest"])
        saved = required(conn, "phase", "documentary")
        view = scientific.guidance_view(cfg, saved)
        assert view["recorded_next_action"] == phase["next_action"]
        assert view["next_action"] != phase["next_action"]
        assert view["current_guidance"]["plan_approval"] == "approved"
        stale = saved | {"research_plan": saved["research_plan"] | {"scope": "changed"}}
        assert scientific.current_guidance(cfg, stale)["plan_approval"] == "stale"


def test_documentary_classification_preserves_explicit_and_consequential_gates(project):
    folder = make_spec(project)
    with Store(project).transaction() as conn:
        project_id = settings(project)["project"]["id"]
        for key, module, files in (("build", "implementation", ["code.py"]), ("experiment", "experimentation", [])):
            contract = modules.create_contract(project, conn, project_id, module, None, {"files": files})
            workflow.create(conn, key, "Consequential task", ["Evidence"], {"complexity": 3}, "example",
                            contract=contract)
            with pytest.raises(Error, match="Unknown plan record"):
                prepare(conn, project, key)
        workflow.approve_plan(conn, project, "example", "fixture")
        contract = modules.create_contract(project, conn, project_id, "research", None, {})
        workflow.create(conn, "required", "Research with a formal requirement", ["Evidence"], {"complexity": 3},
                        "example", contract=contract)
        (folder / "design.md").write_bytes(b"Changed after owner approval\n")
        with pytest.raises(Error, match="changed since approval"):
            prepare(conn, project, "required")


def make_spec(root):
    folder = root / "openspec/changes/example"
    (folder / "specs/example").mkdir(parents=True)
    for name in ("proposal.md", "design.md", "tasks.md", "specs/example/spec.md"):
        (folder / name).write_text("Reviewed fixture\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "spec")
    return folder


def test_stale_spec_and_out_of_scope_staging_are_refused(project):
    folder = make_spec(project)
    with Store(project).transaction() as conn:
        workflow.approve_plan(conn, project, "example", "reviewer")
        new(conn, project, "implementation", "implementation", {
            "files": ["code.py"], "depth": "comprehensive", "resources": "maximum",
        }, change="example")
        prepare(conn, project, "implementation")
        (project / "code.py").write_bytes(b"value = 2\n")
        draft = {"summary": "Changed value", "outputs": ["knowledge:result"]}
        knowledge.knowledge(conn, "result", {"kind": "knowledge", "title": "Result", "summary": "Fixture"})
        (folder / "design.md").write_text("Unreviewed edit\n", encoding="utf-8")
        with pytest.raises(Error, match="changed since approval"):
            workflow.advance(conn, project, "implementation", "execute", draft)
        (folder / "design.md").write_text("Reviewed fixture\n", encoding="utf-8")
        (project / "outside.py").write_bytes(b"value = 1\n")
        git(project, "add", "outside.py")
        (project / "outside.py").unlink()
        with pytest.raises(Error, match="approved file scope"):
            workflow.advance(conn, project, "implementation", "execute", draft)


def test_changed_artifact_and_incomplete_dependency_block_plan(project):
    with Store(project).transaction() as conn:
        knowledge.knowledge(conn, "decision", {"kind": "knowledge", "title": "Title", "summary": "First"})
        new(conn, project, "research", "research")
        new(conn, project, "planning", "planning", {"inputs": ["knowledge:decision"], "dependencies": ["research"]})
        with pytest.raises(Error, match="Dependency is incomplete"):
            prepare(conn, project, "planning")


def test_read_only_workflow_preserves_scope_and_failed_criterion(project):
    with Store(project).transaction() as conn:
        with pytest.raises(Error, match="exact writable file scope"):
            new(conn, project, "bad", "verification", {"files": ["code.py"], "depth": "comprehensive"})
        new(conn, project, "review", "verification", {"depth": "comprehensive", "resources": "maximum"})
        knowledge.knowledge(conn, "report", {"kind": "knowledge", "title": "Report", "summary": "Missing result"})
        prepare(conn, project, "review")
        with pytest.raises(Error, match="Use execute for scoped implementation"):
            workflow.advance(conn, project, "review", "execute", {})
        workflow.advance(conn, project, "review", "submit", {"summary": "Fixture", "outputs": ["knowledge:report"]})
        failed = workflow.advance(conn, project, "review", "verify", {
            "results": {"correct": {"passed": False, "evidence": "Missing result"}},
        })
        assert failed["stage"] == "DIAGNOSE_OR_RESEARCH"
        state = workflow_continuity.resume(project, conn, settings(project)["project"]["id"], failed)
        assert state["verification"]["state"] == "failed"
        with pytest.raises(Error, match="cannot run"):
            workflow.advance(conn, project, "review", "next", {})


def test_superseding_input_requires_fresh_contract(project):
    with Store(project).transaction() as conn:
        knowledge.knowledge(conn, "decision", {"kind": "knowledge", "title": "Title", "summary": "First"})
        new(conn, project, "planning", "planning", {"inputs": ["knowledge:decision"]})
        before = required(conn, "knowledge", "decision")
        put(conn, "knowledge", "decision", before | {"summary": "New content"}, replace=True)
        with pytest.raises(Error, match="Artifact changed since selection"):
            prepare(conn, project, "planning")


@pytest.mark.parametrize("change_spec", [False, True])
def test_reviewed_plan_cannot_authorize_implementation_after_evidence_changes(project, change_spec):
    folder = make_spec(project)
    with Store(project).transaction() as conn:
        workflow.approve_plan(conn, project, "example", "reviewer")
        new(conn, project, "planning", "planning", {"planned_files": ["code.py"]}, change="example")
        prepare(conn, project, "planning")
        plan = knowledge.knowledge(conn, "plan-result", {"kind": "knowledge", "title": "Plan", "summary": "Reviewed"})
        workflow.advance(conn, project, "planning", "submit", {"summary": "Ready", "outputs": ["knowledge:plan-result"]})
        workflow.advance(conn, project, "planning", "verify", {"results": {"correct": {"passed": True, "evidence": "Plan"}}})
        workflow.advance(conn, project, "planning", "review", {
            "disposition": "accepted", "reviewer": "reviewer", "evidence": "Plan",
        })
        knowledge.handoff(conn, "planning-handoff", {
            "task_id": "planning", "objective": "Reviewed plan", "next_action": "Implement plan",
        }, root=project, project=settings(project)["project"]["id"])
        workflow.advance(conn, project, "planning", "record", {"handoff": "planning-handoff", "summary": "Ready"})
        new(conn, project, "implementation", "implementation", {
            "files": ["code.py"], "inputs": ["workflow:planning"],
        })
        if change_spec:
            (folder / "design.md").write_bytes(b"Modified design\n")
        else:
            put(conn, "knowledge", "plan-result", plan | {"status": "superseded"}, replace=True)
        with pytest.raises(Error, match="changed since approval|superseded"):
            prepare(conn, project, "implementation")


def test_handoff_is_task_scoped_and_reports_git_drift(project):
    project_id = settings(project)["project"]["id"]
    with Store(project).transaction() as conn:
        task = new(conn, project, "plan", "planning")
        assert workflow_continuity.resume(project, conn, project_id, task)["handoff_state"] == "missing"
        knowledge.handoff(conn, "relevant", {"task_id": "plan", "objective": "Plan", "next_action": "Review"},
                          root=project, project=project_id)
        new(conn, project, "other", "planning")
        knowledge.handoff(conn, "unrelated", {"task_id": "other", "objective": "Other", "next_action": "Ignore"})
        state = workflow_continuity.resume(project, conn, project_id, task)
        assert state["handoff"]["id"] == "relevant"
        assert state["repository"]["since_handoff"] == "matches-observation"
        (project / "code.py").write_bytes(b"value = 3\n")
        assert workflow_continuity.resume(project, conn, project_id, task)["repository"]["since_handoff"] == "changed"
        with pytest.raises(Error, match="belonging to this project"):
            workflow_continuity.resume(project, conn, "other-project", task)


def test_exact_read_preserves_historical_rows_and_rejects_unlinked_artifacts(project):
    project_id = settings(project)["project"]["id"]
    with Store(project).transaction() as conn:
        original = knowledge.knowledge(conn, "decision", {"kind": "knowledge", "title": "Old", "summary": "One"})
        new(conn, project, "task", "planning", {"inputs": ["knowledge:decision"]})
        current = workflow_continuity.artifact(project, conn, project_id, "knowledge:decision", "task")
        assert current["state"] == "current"
        put(conn, "knowledge", "decision", original | {"summary": "Two"}, replace=True)
        changed = workflow_continuity.artifact(project, conn, project_id, "knowledge:decision", "task")
        assert changed["state"] == "changed"
        put(conn, "knowledge", "decision", original | {"status": "superseded"}, replace=True)
        historical = workflow_continuity.artifact(project, conn, project_id, "knowledge:decision", "task")
        assert historical["state"] == "historical-or-incomplete"
        assert historical["record"]["title"] == "Old"
        with pytest.raises(Error, match="superseded"):
            prepare(conn, project, "task")
        with pytest.raises(Error, match="not linked"):
            workflow_continuity.artifact(project, conn, project_id, "knowledge:other", "task")
        with pytest.raises(Error, match="same-project"):
            workflow_continuity.artifact(project, conn, project_id, "other:knowledge/decision")
        conn.execute("DELETE FROM records WHERE kind='knowledge' AND id='decision'")
        state = workflow_continuity.resume(project, conn, project_id, required(conn, "workflow", "task"))
        assert state["artifacts"][0]["state"] == "unavailable-or-stale"
        assert "Unknown knowledge record decision" in state["artifacts"][0]["reason"]


def test_targeted_research_keeps_hypothesis_distinct(project, capsys):
    with Store(project).transaction() as conn:
        put(conn, "phase", "phase", {"id": "phase", "stage": "DISCOVERY"})
        put(conn, "research", "phase/open", {
            "id": "open", "phase": "phase", "kind": "hypothesis", "claim": "Not established",
        })
    assert cli.main(["--root", str(project), "research", "show", "phase", "--item", "open"]) == 0
    assert '"kind": "hypothesis"' in capsys.readouterr().out
    with Store(project).transaction() as conn, pytest.raises(Error, match="completed record"):
        new(conn, project, "plan", "planning", {"inputs": ["phase:phase"]})


def test_retracted_source_leaves_historical_findings_without_applicable_artifact(project):
    project_id = settings(project)["project"]["id"]
    with Store(project).transaction() as conn:
        put(conn, "phase", "phase", {"id": "phase", "stage": "COMPLETE", "synthesis_evidence": ["finding"]})
        put(conn, "research", "phase/source", {"id": "source", "phase": "phase", "kind": "source"})
        put(conn, "research", "phase/finding", {
            "id": "finding", "phase": "phase", "kind": "finding", "evidence": ["source"],
            "claim": "Previously supported claim",
        })
        new(conn, project, "plan", "planning", {"inputs": ["phase:phase"]})
        put(conn, scholarly.CHECK, "phase/source", {"state": "metadata-verified",
                                                   "metadata": {"correction": "retracted"}})
        read = workflow_continuity.artifact(project, conn, project_id, "phase:phase", "plan")
        assert read["state"] == "historical-or-incomplete"
        assert read["cited_evidence"][0]["evidence_freshness"]["issues"] == [{
            "source": "source", "reason": "retracted",
        }]
        with pytest.raises(Error, match="historical-only evidence"):
            prepare(conn, project, "plan")


@pytest.mark.parametrize("variant", ["early", "unobserved", "valid", "drift", "paused", "replan", "copied"])
def test_phase01_modular_record_requires_exact_capture_and_resume_uses_record(project, variant):
    project_id = settings(project)["project"]["id"]
    with Store(project).transaction() as conn:
        new(conn, project, "plan", "planning")
        details = {"task_id": "plan", "objective": "Recorded checkpoint", "next_action": "Review locally"}
        captured = {"root": project, "project": project_id}
        if variant == "early":
            knowledge.handoff(conn, "candidate", details, **captured)
        knowledge.knowledge(conn, "result", {"kind": "knowledge", "title": "Accepted plan", "summary": "Fixture"})
        prepare(conn, project, "plan")
        workflow.advance(conn, project, "plan", "submit", {"summary": "Known result", "outputs": ["knowledge:result"]})
        workflow.advance(conn, project, "plan", "verify", {"results": {
            "correct": {"passed": True, "evidence": "Matches recorded planning output"},
        }})
        workflow.advance(conn, project, "plan", "review", {
            "disposition": "accepted", "reviewer": "Fixture reviewer", "evidence": "Independent read",
        })
        if variant != "early":
            knowledge.handoff(conn, "candidate", details, **(captured if variant != "unobserved" else {}))
        if variant == "drift":
            (project / "code.py").write_text("value = 2\n")
        if variant == "paused":
            workflow.advance(conn, project, "plan", "block", {"reason": "Paused after capture"})
            workflow.advance(conn, project, "plan", "resume", {"resolution": "Resume at RECORD"})
        if variant == "replan":
            workflow.advance(conn, project, "plan", "rediagnose", {"reason": "Review new evidence"})
            workflow.advance(conn, project, "plan", "diagnose", {
                "observation": "Changed", "hypothesis": "New evidence", "experiment": "Read new source",
                "result": "Improved", "evidence": "Second observation",
            })
            workflow.advance(conn, project, "plan", "plan", {
                "steps": ["Review latest result"], "revision_reason": "Changed assumptions",
            })
            workflow.advance(conn, project, "plan", "submit", {
                "summary": "Updated result", "outputs": ["knowledge:result"],
            })
            workflow.advance(conn, project, "plan", "verify", {"results": {
                "correct": {"passed": True, "evidence": "Independent confirmation"},
            }})
            workflow.advance(conn, project, "plan", "review", {
                "disposition": "accepted", "reviewer": "Reviewer", "evidence": "New attempt confirmed",
            })
        if variant == "copied":
            copied = project.with_name(project.name + "-copy")
            shutil.copytree(project, copied)
            assert workflow_continuity._repository(project)["fingerprint"] == (
                workflow_continuity._repository(copied)["fingerprint"]
            )
            clone_state = workflow_continuity.resume(copied, conn, project_id, required(conn, "workflow", "plan"))
            assert clone_state["handoff_state"] == "stale-capture"
            with pytest.raises(Error, match="fresh handoff"):
                workflow.advance(conn, copied, "plan", "record", {"handoff": "candidate", "summary": "Finish"})
            return
        if variant in {"paused", "drift", "replan"}:
            current = required(conn, "workflow", "plan")
            resume = workflow_continuity.resume(project, conn, project_id, current)
            assert resume["handoff_state"] == "stale-capture"
            assert "Resolve" in resume["next_action"]
            assert "Review locally" not in json.dumps(resume)
            assert resume["handoff"]["id"] == "candidate"
        record = {"handoff": "candidate", "summary": "Finish"}
        if variant != "valid":
            with pytest.raises(Error, match="fresh handoff"):
                workflow.advance(conn, project, "plan", "record", record)
            assert required(conn, "workflow", "plan")["stage"] == "RECORD"
            return
        task = workflow.advance(conn, project, "plan", "record", record)
        assert task["stage"] == "COMPLETE"
        knowledge.handoff(conn, "z-later-draft", details | {"next_action": "Unreviewed later note"}, **captured)
        result = workflow_continuity.resume(project, conn, project_id, task)
        assert result["handoff"]["id"] == "candidate"
        assert result["handoff"]["next_action"] == "Review locally"
        assert result["next_action"] == "Select the next authorized task"


@pytest.mark.parametrize("level", ["1", "2"])
@pytest.mark.parametrize("variant", ["current", "stale", "recorded", "previous-stage", "unobserved"])
def test_phase01_task_bound_context_uses_operational_handoff(project, capsys, level, variant):
    project_id = settings(project)["project"]["id"]
    with Store(project).transaction() as conn:
        new(conn, project, "plan", "planning")
        knowledge.knowledge(conn, "result", {"kind": "knowledge", "title": "Accepted plan", "summary": "Fixture"})
        details = {"task_id": "plan", "objective": "Accepted chapter", "next_action": "CANONICAL-OPERATIONAL"}
        captured = {"root": project, "project": project_id}
        if variant == "previous-stage":
            knowledge.handoff(conn, "canonical", details, **captured)
        prepare(conn, project, "plan")
        workflow.advance(conn, project, "plan", "submit", {"summary": "Known result", "outputs": ["knowledge:result"]})
        workflow.advance(conn, project, "plan", "verify", {"results": {
            "correct": {"passed": True, "evidence": "Current planning output"},
        }})
        workflow.advance(conn, project, "plan", "review", {
            "disposition": "accepted", "reviewer": "Fixture reviewer", "evidence": "Independent read",
        })
        if variant != "previous-stage":
            knowledge.handoff(conn, "canonical", details, **(captured if variant != "unobserved" else {}))
        if variant == "recorded":
            workflow.advance(conn, project, "plan", "record", {"handoff": "canonical", "summary": "Complete"})
            knowledge.handoff(conn, "z-unused", details | {"next_action": "UNUSED-DRAFT"}, **captured)
        if variant == "stale":
            workflow.advance(conn, project, "plan", "block", {"reason": "Interrupted"})
            workflow.advance(conn, project, "plan", "resume", {"resolution": "Resume at RECORD"})
    assert cli.main(["--root", str(project), "context", "retrieve", "--workflow", "plan",
                     "--intent", "handoff", "--level", level]) == 0
    output = capsys.readouterr().out
    result = json.loads(output)
    orientation = result["orientation"]
    assert "UNUSED-DRAFT" not in output
    if variant in {"stale", "previous-stage", "unobserved"}:
        assert orientation["handoff_state"] == ("legacy" if variant == "unobserved" else "stale-capture")
        assert "handoff" not in orientation
        assert "CANONICAL-OPERATIONAL" not in output
        assert result["items"] == []
    else:
        assert orientation["handoff_state"] == "captured"
        assert orientation["handoff"]["id"] == "canonical"
        if level == "2":
            assert result["items"] and any(item["source"] == "canonical" for item in result["items"])
