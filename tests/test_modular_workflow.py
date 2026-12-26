import io
import json
import subprocess

import pytest
from plans import owner_approves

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
    return workflow.advance(conn, root, key, "plan", {"steps": ["Check fixture"]})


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
        owner_approves(project, conn, "implementation")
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
        })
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


def test_completed_resume_uses_recorded_review_capture_not_later_note(project):
    project_id = settings(project)["project"]["id"]
    task_id = "continuity"
    with Store(project).transaction() as conn:
        new(conn, project, task_id, "planning")
        prepare(conn, project, task_id)
        note = {"task_id": task_id, "objective": "Review fixture", "next_action": "Read evidence"}
        knowledge.handoff(conn, "early-note", note, root=project, project=project_id)
        knowledge.knowledge(conn, "continuity-output", {
            "kind": "knowledge", "title": "Reviewed fixture", "summary": "Ready",
        })
        workflow.advance(conn, project, task_id, "submit", {
            "summary": "Ready", "outputs": ["knowledge:continuity-output"],
        })
        workflow.advance(conn, project, task_id, "verify", {
            "results": {"correct": {"passed": True, "evidence": "Verified fixture"}},
        })
        workflow.advance(conn, project, task_id, "review", {
            "disposition": "accepted", "reviewer": "reviewer", "evidence": "Reviewed fixture",
        })
        with pytest.raises(Error, match="Capture a fresh handoff"):
            workflow.advance(conn, project, task_id, "record", {"handoff": "early-note", "summary": "Ready"})
        old = knowledge.handoff(conn, "pre-upgrade-note", note, root=project, project=project_id)
        weak = old["continuity"].copy()
        for field in ("attempt", "plan", "accepted_review"):
            weak.pop(field)
        weak["repository"] = {k: value for k, value in weak["repository"].items() if k != "checkout_identity"}
        put(conn, "handoff", "pre-upgrade-note", old | {"continuity": weak}, replace=True)
        with pytest.raises(Error, match="Capture a fresh handoff"):
            workflow.advance(conn, project, task_id, "record", {"handoff": "pre-upgrade-note", "summary": "Ready"})
        saved = knowledge.handoff(conn, "recorded-note", note, root=project, project=project_id)
        assert saved["continuity"]["accepted_review"]
        assert saved["continuity"]["attempt"] == 1
        assert saved["continuity"]["repository"]["checkout_identity"]
        done = workflow.advance(conn, project, task_id, "record", {"handoff": "recorded-note", "summary": "Ready"})
        knowledge.handoff(conn, "z-later-note", note, root=project, project=project_id)
        view = workflow_continuity.resume(project, conn, project_id, done)
        assert view["stage"] == "COMPLETE"
        assert view["handoff"]["id"] == "recorded-note"
        assert view["repository"]["since_handoff"] == "matches-observation"
        assert view["checks_to_resolve"] == []
        output = required(conn, "knowledge", "continuity-output")
        put(conn, "knowledge", "continuity-output", output | {"status": "superseded"}, replace=True)
        drift = workflow_continuity.resume(project, conn, project_id, done)
        assert "Review changed or unavailable artifacts" in drift["checks_to_resolve"]



def test_completed_resume_refuses_drift_in_reviewed_untracked_bytes(project):
    make_spec(project)
    project_id = settings(project)["project"]["id"]
    task_id = "implementation"
    candidate = project / "candidate.py"
    with Store(project).transaction() as conn:
        workflow.approve_plan(conn, project, "example", "reviewer")
        new(conn, project, task_id, "implementation", {"files": ["candidate.py"]}, change="example")
        prepare(conn, project, task_id)
        owner_approves(project, conn, task_id)
        candidate.write_bytes(b"value = 2\n")
        knowledge.knowledge(conn, "implementation-output", {
            "kind": "knowledge", "title": "Candidate", "summary": "Fixture passed",
        })
        workflow.advance(conn, project, task_id, "execute", {
            "summary": "Changed value", "outputs": ["knowledge:implementation-output"],
        })
        workflow.advance(conn, project, task_id, "verify", {
            "results": {"correct": {"passed": True, "evidence": "Candidate bytes reviewed"}},
        })
        workflow.advance(conn, project, task_id, "review", {
            "disposition": "accepted", "reviewer": "reviewer", "evidence": "Reviewed candidate",
        })
        note = {"task_id": task_id, "objective": "Fixture", "next_action": "Record reviewed candidate"}
        knowledge.handoff(conn, "accepted-code-note", note, root=project, project=project_id)
        done = workflow.advance(conn, project, task_id, "record", {
            "handoff": "accepted-code-note", "summary": "Recorded",
        })
        fresh = workflow_continuity.resume(project, conn, project_id, done)
        assert fresh["checks_to_resolve"] == []
        candidate.write_bytes(b"value = 9\n")
        stale = workflow_continuity.resume(project, conn, project_id, done)
        assert stale["repository"]["since_handoff"] == "matches-observation"
        assert "Reviewed implementation snapshot changed or could not be verified" in stale["checks_to_resolve"]
        assert stale["next_action"] == "Resolve the recorded checks before continuing"


def plain_task_at_record(conn, root, **identity):
    workflow.create(conn, "plain", "Fixture", ["correct"], {}, **identity)
    prepare(conn, root, "plain")
    owner_approves(root, conn, "plain")
    workflow.advance(conn, root, "plain", "execute", {"summary": "Changed value"})
    workflow.advance(conn, root, "plain", "verify", {
        "results": {"correct": {"passed": True, "evidence": "Verified fixture"}},
    })
    return workflow.advance(conn, root, "plain", "review", {
        "disposition": "accepted", "reviewer": "reviewer", "evidence": "Reviewed fixture",
    })


PLAIN_NOTE = {"task_id": "plain", "objective": "Fixture", "next_action": "Read evidence"}


def test_plain_task_resumes_from_the_cli_before_and_after_completion(project, capsys, monkeypatch):
    def aek(*args, data=None):
        monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(json.dumps(data or {}).encode())))
        assert cli.main(["--root", str(project), *args]) == 0, capsys.readouterr().err
        return json.loads(capsys.readouterr().out)

    def resume():
        return aek("workflow", "context", "plain", "--resume")

    aek("workflow", "start", "plain", "--objective", "Fixture", "--criterion", "correct")
    started = resume()
    assert (started["stage"], started["module"], started["scope"]) == ("UNDERSTAND", None, {})
    assert started["checks_to_resolve"] == ["No task-bound handoff is available"]

    aek("handoff", "create", "early", "--data", "-", data=PLAIN_NOTE)
    fresh = resume()
    assert fresh["handoff_state"] == "captured" and fresh["checks_to_resolve"] == []
    assert fresh["next_action"] == "Read evidence"

    steps = [
        ("understand", {"scope": "Fixture"}),
        ("diagnose", {key: "Fixture" for key in ("observation", "hypothesis", "experiment", "result", "evidence")}),
        ("plan", {"steps": ["Check fixture"]}),
        ("execute", {"summary": "Changed value"}),
        ("verify", {"results": {"correct": {"passed": True, "evidence": "Verified fixture"}}}),
        ("review", {"disposition": "accepted", "reviewer": "reviewer", "evidence": "Reviewed fixture"}),
    ]
    for event, evidence in steps:
        aek("workflow", "step", "plain", event, "--data", "-", data=evidence)
        if event == "plan":
            preview = aek("workflow", "approve", "plain")
            aek("workflow", "approve", "plain", "--approve", preview["digest"], "--approved-by", "owner")
    stale = resume()
    assert stale["handoff_state"] == "stale-capture"
    assert stale["handoff"]["next_action"] == "Read evidence"
    assert stale["handoff"]["stale_note"] == workflow_continuity.STALE_NOTE
    assert stale["next_action"] == "Resolve the recorded checks before continuing"

    aek("handoff", "create", "recorded", "--data", "-", data=PLAIN_NOTE)
    aek("workflow", "step", "plain", "record", "--data", "-", data={"handoff": "recorded", "summary": "Done"})
    aek("handoff", "create", "z-later", "--data", "-", data=PLAIN_NOTE)
    done = resume()
    assert done["stage"] == "COMPLETE" and done["handoff"]["id"] == "recorded"
    assert done["verification"]["state"] == "passed" and done["checks_to_resolve"] == []
    assert done["next_action"] == "Select the next authorized task"

    (project / "code.py").write_bytes(b"value = 3\n")
    drifted = resume()
    assert drifted["repository"]["since_handoff"] == "changed"
    assert "Inspect Git changes since the handoff" in drifted["checks_to_resolve"]


@pytest.mark.parametrize("module", [None, "planning"])
def test_commit_after_a_handoff_keeps_its_next_step_visible_and_marked_as_old(project, module):
    project_id = settings(project)["project"]["id"]
    note = PLAIN_NOTE | {"completed": ["Parser reads minutes"], "next_action": "Parse hours"}
    with Store(project).transaction() as conn:
        task = new(conn, project, "plain", module) if module else workflow.create(
            conn, "plain", "Fixture", ["correct"], {}, project=project_id)
        knowledge.handoff(conn, "paused", note, root=project, project=project_id)
        fresh = workflow_continuity.resume(project, conn, project_id, task)
        assert fresh["handoff_state"] == "captured" and "stale_note" not in fresh["handoff"]

        (project / "code.py").write_bytes(b"value = 2\n")
        git(project, "-c", "user.name=Teammate", "-c", "user.email=teammate@example.invalid",
            "commit", "-qam", "later change")
        view = workflow_continuity.resume(project, conn, project_id, task)
        assert view["handoff"]["next_action"] == "Parse hours"
        assert view["handoff"]["summary"] == "Parser reads minutes Parse hours"
        assert view["handoff"]["stale_note"].startswith("Written before the current task and Git state.")

        assert view["handoff_state"] == "stale-capture"
        assert view["repository"]["since_handoff"] == "changed"
        assert view["checks_to_resolve"] == [
            "The draft handoff is stale; capture a fresh handoff for the current workflow",
            "Inspect Git changes since the handoff",
        ]
        assert view["next_action"] == "Resolve the recorded checks before continuing"
        saved = required(conn, "handoff", "paused")
        assert "stale_note" not in saved
        put(conn, "handoff", "paused", saved | {"stale_note": "Current"}, replace=True)
        marked = workflow_continuity.resume(project, conn, project_id, task)
        assert marked["handoff"]["stale_note"] == workflow_continuity.STALE_NOTE

        knowledge.handoff(conn, "refreshed", note, root=project, project=project_id)
        again = workflow_continuity.resume(project, conn, project_id, task)
        assert again["handoff"]["id"] == "refreshed" and "stale_note" not in again["handoff"]
        assert again["next_action"] == "Parse hours" and again["checks_to_resolve"] == []


def test_plain_task_from_another_project_is_refused(project):
    project_id = settings(project)["project"]["id"]
    with Store(project).transaction() as conn:
        task = plain_task_at_record(conn, project, project=project_id)
        with pytest.raises(Error, match="belonging to this project"):
            workflow_continuity.resume(project, conn, "other-project", task)
        with pytest.raises(Error, match="belonging to this project"):
            knowledge.handoff(conn, "foreign", PLAIN_NOTE, root=project, project="other-project")

        # Without a recorded project the handoff observation still identifies the owner.
        knowledge.handoff(conn, "saved", PLAIN_NOTE, root=project, project=project_id)
        unlabeled = {key: value for key, value in task.items() if key != "project"}
        assert workflow_continuity.resume(project, conn, project_id, unlabeled)["checks_to_resolve"] == []
        with pytest.raises(Error, match="different project"):
            workflow_continuity.resume(project, conn, "other-project", unlabeled)
        put(conn, "workflow", "plain", unlabeled, replace=True)
        knowledge.handoff(conn, "unobserved", PLAIN_NOTE)
        with pytest.raises(Error, match="different project"):
            knowledge.handoff(conn, "rebound", PLAIN_NOTE, root=project, project="other-project")


def test_plain_task_completed_with_an_earlier_handoff_is_flagged(project):
    project_id = settings(project)["project"]["id"]
    with Store(project).transaction() as conn:
        workflow.create(conn, "plain", "Fixture", ["correct"], {}, project=project_id)
        knowledge.handoff(conn, "early", PLAIN_NOTE, root=project, project=project_id)
        prepare(conn, project, "plain")
        owner_approves(project, conn, "plain")
        workflow.advance(conn, project, "plain", "execute", {"summary": "Changed value"})
        workflow.advance(conn, project, "plain", "verify", {
            "results": {"correct": {"passed": True, "evidence": "Verified fixture"}},
        })
        workflow.advance(conn, project, "plain", "review", {
            "disposition": "accepted", "reviewer": "reviewer", "evidence": "Reviewed fixture",
        })
        done = workflow.advance(conn, project, "plain", "record", {"handoff": "early", "summary": "Done"})
        view = workflow_continuity.resume(project, conn, project_id, done)
        assert view["handoff_state"] == "stale-capture"
        assert view["handoff"]["next_action"] == "Read evidence"
        assert view["handoff"]["stale_note"] == workflow_continuity.STALE_NOTE
        assert view["checks_to_resolve"] == [
            "The recorded handoff predates later workflow steps; review the task history",
        ]


def test_plain_task_recorded_by_an_earlier_version_resumes_with_open_checks(project):
    project_id = settings(project)["project"]["id"]
    with Store(project).transaction() as conn:
        plain_task_at_record(conn, project)
        knowledge.handoff(conn, "old", PLAIN_NOTE)
        done = workflow.advance(conn, project, "plain", "record", {"handoff": "old", "summary": "Done"})
        view = workflow_continuity.resume(project, conn, project_id, done)
        assert view["stage"] == "COMPLETE" and view["handoff_state"] == "legacy"
        assert view["checks_to_resolve"] == [
            "This handoff has no recorded repository observation",
            "This earlier task has no recorded project; confirm it belongs here",
        ]
        assert view["next_action"] == "Resolve the recorded checks before continuing"

        knowledge.handoff(conn, "swapped", PLAIN_NOTE)
        swapped = required(conn, "handoff", "old") | {"task_id": "another"}
        put(conn, "handoff", "old", swapped, replace=True)
        with pytest.raises(Error, match="different task"):
            workflow_continuity.resume(project, conn, project_id, done)


def test_plain_task_handoff_saved_without_git_is_flagged(project, monkeypatch):
    project_id = settings(project)["project"]["id"]
    with Store(project).transaction() as conn:
        task = workflow.create(conn, "plain", "Fixture", ["correct"], {}, project=project_id)
        with monkeypatch.context() as patch:
            patch.setattr(workflow_continuity, "_repository", lambda root: {"state": "unavailable"})
            knowledge.handoff(conn, "blind", PLAIN_NOTE, root=project, project=project_id)
        view = workflow_continuity.resume(project, conn, project_id, task)
        assert "This handoff has no recorded repository observation" in view["checks_to_resolve"]
        task["stage"] = "COMPLETE"
        task["history"] = [{"event": "record", "evidence": {"handoff": "blind"}, "at": "", "to": "COMPLETE"}]
        done = workflow_continuity.resume(project, conn, project_id, task)
        assert done["handoff_state"] == "captured"
        assert done["checks_to_resolve"] == ["This handoff has no recorded repository observation"]


def test_plain_task_resume_keeps_the_openspec_approval_check(project):
    folder = make_spec(project)
    project_id = settings(project)["project"]["id"]
    with Store(project).transaction() as conn:
        workflow.create(conn, "major", "Large change", ["correct"], {"complexity": 3}, project=project_id)
        unplanned = workflow_continuity.resume(project, conn, project_id, required(conn, "workflow", "major"))
        assert unplanned["approval"]["state"] == "review-required"

        workflow.approve_plan(conn, project, "example", "reviewer")
        task = workflow.create(conn, "plain", "Fixture", ["correct"], {}, "example", project=project_id)
        assert workflow_continuity.resume(project, conn, project_id, task)["approval"]["state"] == "applicable"
        (folder / "design.md").write_text("Unreviewed edit\n", encoding="utf-8")
        drifted = workflow_continuity.resume(project, conn, project_id, task)
        assert "changed since approval" in drifted["approval"]["reason"]
        assert "Resolve plan applicability before implementation" in drifted["checks_to_resolve"]
