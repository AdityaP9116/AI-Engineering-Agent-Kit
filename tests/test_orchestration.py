"""Offline integration tests over existing routing, environment and delegation commands."""

import copy
import json
import platform
from datetime import UTC, datetime, timedelta

import pytest
from test_coordination import PROJECT, git, observation

from aek import coordination, installation, knowledge, orchestration, orchestration_models, workflow
from aek import environment_registry as env
from aek.cli import main
from aek.core import Error, Store, get, put, settings
from aek.orchestration_outcomes import OUTCOME

BASE = {
    "id": "fixture-standard", "provider": "openai", "tier": "STANDARD", "efforts": ["low", "medium"],
    "context": 8_000, "tools": [], "available": True, "billing": "included",
}


def parent(root, key):
    with Store(root).transaction() as conn:
        workflow.create(conn, key, "Implement the fixture", ["fixture correctness"], {"complexity": 2})
        workflow.advance(conn, root, key, "understand", {"scope": "Only fixture.txt"})
        workflow.advance(conn, root, key, "diagnose", {
            "observation": "The expected invariant is known", "hypothesis": "The fixture preserves it",
            "experiment": "Inspect fixture", "result": "The fixture can be checked independently",
            "evidence": "git:fixture.txt",
        })
        workflow.advance(conn, root, key, "plan", {"steps": ["Verify the fixture independently"]})


def configure(root, *models):
    path = root / ".aek/project.toml"
    text = path.read_text(encoding="utf-8").split("[[models]]", 1)[0]
    for model in models:
        text += "\n[[models]]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in model.items())
    path.write_text(text, encoding="utf-8")


def observe(root, key=BASE["id"], host="codex", target="local", state="authenticated"):
    with Store(root).transaction() as conn:
        return orchestration_models.observe(settings(root), conn, get(conn, env.KIND, target),
                                            host, key, {"state": state, "evidence": "Synthetic host fixture"})


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    installation.init(root, key=PROJECT)
    (root / "fixture.txt").write_text("six is even\n", encoding="utf-8")
    git(root, "add", "fixture.txt")
    git(root, "commit", "-qm", "Fixture")
    parent(root, "parent")
    configure(root, BASE)
    local = observation(root)
    local["gpus"] = []
    with Store(root).transaction() as conn:
        env.register(conn, PROJECT, "local", local, observed=True)
    observe(root)
    return root


def decide(root, data, cfg=None):
    with Store(root).transaction(write=False) as conn:
        return orchestration.decide(root, cfg or settings(root), conn, data)


def call(root, capsys, *args, data=None, error=None):
    tail = []
    if data is not None:
        path = root / ".aek/local/request.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        tail = ["--data", ".aek/local/request.json"]
    code = main(["--root", str(root), *args, *tail])
    result = capsys.readouterr()
    if error:
        assert code == 2 and error in result.err, result
        return result.err
    assert not code, result.err
    return json.loads(result.out)


def request(task="parent"):
    return {
        "task_id": task, "current": {"host": "codex", "model": BASE["id"], "environment": "local"},
        "specialist": {"purpose": "independent-review", "role": "Numerical Correctness Reviewer",
                       "objective": "Check the fixture invariant independently",
                       "why": "A separate derivation can identify a counterexample to the invariant"},
    }


def handoff(root):
    return {
        "primary": "fixture-primary", "base": git(root, "rev-parse", "HEAD"),
        "acceptance": ["invariant checked"], "verification": ["Check the fixture by reading the committed bytes"],
        "deliverables": ["A short counterexample report"], "review": ["Compare evidence against the invariant"],
    }


def test_read_only_recommendation_retains_current_and_classifies_ambiguity(project, capsys, monkeypatch):
    before = (project / ".aek/local/state.sqlite3").read_bytes()

    def unexpected(*args, **kwargs):
        pytest.fail("Recommendation attempted to launch a process")

    monkeypatch.setattr(env, "git", unexpected)
    monkeypatch.setattr(env, "process", unexpected)
    data = {"task": {"ambiguity": 3}, "current": request()["current"]}
    result = call(project, capsys, "orchestration", "recommend", data=data)
    assert result["strategy"] == "current-session" and result["model"]["selected"]["retains_current"]
    assert result["task"]["effort"] == "medium" and result["task"]["provenance"]["ambiguity"] == "supplied"
    assert result["task"]["provenance"]["context_tokens"] == "default"
    assert result["context"]["requested_tokens_estimate"] is None
    assert result["task"]["cautions"] and result["specialist"]["state"] == "unnecessary"
    assert result["overhead"]["dispatches"] == result["overhead"]["requests"] == 0
    assert (project / ".aek/local/state.sqlite3").read_bytes() == before
    secret = "sk-" + "synthetic-secret"
    assert secret not in call(project, capsys, "orchestration", "recommend",
                              data={"current": {"host": "codex", "model": secret}}, error="potential credential")
    assert decide(project, {"task": {"category": "mechanical", "complexity": 1}})["strategy"] == "deterministic"


def test_routing_distinguishes_legacy_defaults_from_explicit_empty_inputs(project, capsys):
    request = {"task": {"context_tokens": 0, "tools": [], "previous_failures": 0}}
    result = call(project, capsys, "orchestration", "recommend", data=request)
    assert result["context"]["requested_tokens_estimate"] == 0
    for field in request["task"]:
        assert result["task"]["provenance"][field] == "supplied"
        assert field not in result["task"]["unknown"]


def test_model_sources_effort_billing_and_exact_profile(project, capsys):
    stronger = BASE | {"id": "advanced", "tier": "ADVANCED", "tools": ["analysis"], "efforts": ["medium"]}
    paid = stronger | {"id": "paid", "billing": "additional"}
    uncertain = stronger | {"id": "uncertain", "billing": "unknown"}
    configure(project, BASE, stronger, paid, uncertain)
    data = {"task": {"complexity": 3, "tools": ["analysis"]}, "current": request()["current"], "effort": "xhigh"}
    call(project, capsys, "orchestration", "observe", "advanced", "--host", "codex", "--environment", "local",
         data={"state": "host-metadata", "evidence": "Synthetic picker listing"})
    result = decide(project, data)
    assert result["model"]["selected"] is None
    assert any(row["availability"] == "host-metadata" for row in result["model"]["blocked"])
    assert sum("billing" in " ".join(row["reasons"]) for row in result["model"]["blocked"]) == 2
    observe(project, "advanced", state="exercised")
    result = decide(project, data)
    choice = result["model"]["selected"]
    assert result["strategy"] == "manual-model-handoff"
    assert choice["effort"] == "medium" and choice["host_effort_adjusted"]
    assert choice["availability"] == "exercised" and result["model"]["manual_handoff"]["host"] == "codex"
    configure(project, BASE, stronger | {"context": 9000}, paid)
    assert decide(project, data)["model"]["selected"] is None
    configure(project)
    result = decide(project, {})
    assert result["primary"]["conditional"] and result["model"]["notes"]


def add_environment(root, key, *, os_name, kind, gpu=True, host="claude", identity=None):
    data = observation(root, key, os_name, kind)
    if os_name == "windows":
        data["repository"].update(path="C:/aek-fixture/remote", git_common="C:/aek-fixture/remote/.git")
    else:
        data["repository"].update(path="/fixture/target", git_common="/fixture/target/.git")
    if identity:
        data["repository"]["identity"] = identity
    if not gpu:
        data["gpus"] = []
    if host != "codex":
        data["tools"][host] = data["tools"].pop("codex") | {"path": "/fixture/" + host}
    with Store(root).transaction() as conn:
        env.register(conn, PROJECT, key, data, observed=True)


def test_joint_placement_gpu_host_identity_and_staleness(project):
    claude = BASE | {"id": "fixture-claude", "provider": "anthropic"}
    configure(project, BASE, claude)
    add_environment(project, "wsl-gpu", os_name="linux", kind="wsl")
    add_environment(project, "win-gpu", os_name="windows", kind="native", host="codex", identity="f" * 64)
    observe(project, "fixture-claude", "claude", "wsl-gpu")
    data = {"current": request()["current"], "requirements": {"gpu_compute": "8.6", "gpu_mib": 1000,
                                                            "os": "linux", "kind": "wsl"}}
    result = decide(project, data)
    assert result["model"]["selected"]["host"] == "claude"
    assert result["environment"]["selected"] == "wsl-gpu"
    assert result["model"]["manual_handoff"]["launch_argv"][:3] == ["claude", "--model", "fixture-claude"]
    wrong = result["environment"]["placement"]["codex"]
    assert any("Callable codex" in row["missing"] for row in wrong if row["environment"] == "wsl-gpu")
    assert any("Read access to the matching Git repository" in row["missing"] for row in wrong
               if row["environment"] == "win-gpu")
    with Store(project).transaction() as conn:
        env.reserve(conn, "gpu-reserved", {"resource_group": "laptop", "gpu_mib": 7000, "note": "Fixture reservation"})
    assert decide(project, data)["strategy"] == "blocked"
    with Store(project).transaction() as conn:
        env.release(conn, "gpu-reserved")
        remote = get(conn, env.KIND, "wsl-gpu")
        for check in remote["verification"].values():
            check["at"] = (datetime.now(UTC) - timedelta(days=8)).isoformat()
        put(conn, env.KIND, "wsl-gpu", remote, replace=True)
    result = decide(project, data)
    assert result["strategy"] == "blocked"
    assert any(row["availability"] == "stale" for row in result["model"]["blocked"])
    with Store(project).transaction() as conn:
        remote = get(conn, env.KIND, "wsl-gpu")
        remote["verified_at"] = (datetime.now(UTC) - timedelta(days=8)).isoformat()
        put(conn, env.KIND, "wsl-gpu", remote, replace=True)
    result = decide(project, data)
    assert "Fresh observed capabilities" in next(row["missing"] for row in result["environment"]["placement"]["claude"]
                                                 if row["environment"] == "wsl-gpu")


def test_specialist_requires_distinct_purpose_scope_approval_and_budget(project):
    data = request()
    cfg = settings(project)
    assert decide(project, data)["specialist"]["state"] == "justified"
    assert decide(project, data | {"task_id": "missing"})["specialist"]["state"] == "conditional"
    economy = copy.deepcopy(cfg)
    economy["project"]["mode"] = "economy"
    assert "No specialist slot" in " ".join(decide(project, data, economy)["specialist"]["blockers"])
    data["specialist"]["objective"] = "Implement the FIXTURE."
    assert "distinct question" in " ".join(decide(project, data)["specialist"]["blockers"])
    data = request()
    data["specialist"]["context_tokens"] = 700
    result = decide(project, data | {"context_budget": 100})
    assert "Reduce specialist context" in " ".join(result["specialist"]["blockers"])
    with pytest.raises(Error, match="Network|network-enabled"):
        decide(project, {"requirements": {"network": True}})
    for folder in (".agents", ".claude"):
        assert (project / folder / "skills/aek-orchestration-planning/SKILL.md").is_file()


def approved(project, capsys, key, parent_key="parent"):
    call(project, capsys, "orchestration", "recommend", "--record", key, data=request(parent_key))
    data = handoff(project) | {"sources": ["aek:knowledge/fixture-proof"]}
    preview = call(project, capsys, "orchestration", "preview-handoff", key, "--recommendation", key, data=data)
    assert not preview["recorded"] and preview["handoff_packet"]["context"]["workflow"] == f"aek:workflow/{parent_key}"
    assert knowledge.estimated_tokens(preview["handoff_packet"]) <= preview["contract"]["context_budget"]
    assert preview["handoff_packet"]["context"]["pointers"] == ["aek:knowledge/fixture-proof"]
    assert "unrelated fixture bytes" not in json.dumps(preview["handoff_packet"])
    call(project, capsys, "delegate", "plan", key, "--approve", preview["digest"],
         data=preview["request"] | {"verification": ["Changed instructions"]}, error="approval must match")
    call(project, capsys, "delegate", "plan", key, "--approve", preview["digest"],
         data=preview["request"] | {"scope": ["unexpected"]}, error="Writable scope")
    with Store(project).transaction(write=False) as conn:
        assert get(conn, coordination.KIND, key) is None
    return call(project, capsys, "delegate", "plan", key, "--approve", preview["digest"], data=preview["request"])


def proof(project):
    with Store(project).transaction() as conn:
        for key, title in (("fixture-proof", "Check fixture invariant"), ("unrelated", "Unrelated fixture information")):
            knowledge.knowledge(conn, key, {"kind": "knowledge", "title": title, "summary": "unrelated fixture bytes",
                                           "status": "validated", "sources": ["git:fixture.txt"]})


def finish(project, capsys, key, contribution="not-useful"):
    row = call(project, capsys, "delegate", "handoff", key, "--supplied", "Supplied to the fixture reviewer")
    assert row["native_launch"]["manual"] and "--model" in row["native_launch"]["argv"]
    call(project, capsys, "delegate", "step", key, "confirm", data={"evidence": "Operator ran a read-only fixture check"})
    assert git(project, "show", "HEAD:fixture.txt") == "six is even"
    call(project, capsys, "delegate", "step", key, "return", data={
        "commit": git(project, "rev-parse", "HEAD"), "behavior": "Verified a deterministic local fixture",
        "tests": ["git show of committed fixture"], "criteria": {
            "invariant checked": {"passed": True, "evidence": "Six modulo two equals zero"},
        },
    })
    return call(project, capsys, "delegate", "step", key, "verify", data={
        "reviewer": "Fixture reviewer", "evidence": "Independently checked approved commit and fixture",
        "contribution": contribution, "contribution_evidence": "The fixture only reproduced evidence already present",
    })


def test_bounded_preview_exact_approval_and_verified_attribution(project, capsys):
    proof(project)
    entry = approved(project, capsys, "first")
    assert entry["state"] == "approved" and not entry["workspace_plan"]
    assert call(project, capsys, "delegate", "export", "first")["digest"] == entry["approval"]
    assert decide(project, request())["specialist"]["active"] == 1
    result = decide(project, request())
    assert any("already has this objective" in why for why in result["specialist"]["blockers"])
    actual = {"strategy": "reviewed-specialist-handoff", "assignment": "first", "host": "codex",
              "model": BASE["id"], "assessment": "not-useful", "rationale": "No distinct evidence in this fixture"}
    call(project, capsys, "orchestration", "outcome", "first", data=actual, error="Verify the result")
    with Store(project).transaction(write=False) as conn:
        assert get(conn, OUTCOME, "first") is None
    checked = finish(project, capsys, "first")
    assert checked["review_result"]["execution_attestation"] == "operator-attested"
    assert checked["review_result"]["repository_verification"]["approved_commit"] == entry["base"]
    row = call(project, capsys, "orchestration", "outcome", "first", data=actual | {
        "reported": {"tool_calls": 1, "elapsed_ms": 25},
    })
    assert row["reported_usage"]["input_tokens"] is None and row["reported_usage"]["tool_calls"] == 1
    assert row["authority"]["handoff_metrics"]["packet_tokens_estimate"] > 0
    assert call(project, capsys, "usage", "report")["known_totals"] == {"tool_calls": 1}
    report = call(project, capsys, "orchestration", "report", "first")
    assert report["assignments"][0]["state"] == "verified" and report["outcome"]["authority"]["kind"] == "verified-assignment"


def test_comparable_history_needs_distinct_verified_review_and_allows_override(project, capsys):
    proof(project)
    parent(project, "second-parent")
    for key, workflow_key in (("first", "parent"), ("second", "second-parent")):
        approved(project, capsys, key, workflow_key)
        finish(project, capsys, key)
        call(project, capsys, "orchestration", "outcome", key, data={
            "strategy": "reviewed-specialist-handoff", "assignment": key, "host": "codex", "model": BASE["id"],
            "assessment": "not-useful", "rationale": "Reviewed fixture did not add distinct evidence",
        })
    result = decide(project, request())
    assert result["specialist"]["state"] == "historically-discouraged"
    assert set(result["history"]["reference_ids"]) == {"first", "second"}
    assert decide(project, request() | {"ignore_history": True})["specialist"]["state"] == "justified"
    assert decide(project, request() | {"task": {"verification": "security"}})["history"]["reference_ids"] == []


def test_stale_recommendation_and_legacy_routes_keep_boundaries(project, capsys):
    call(project, capsys, "orchestration", "recommend", "--record", "first", data=request())
    observe(project, state="blocked")
    call(project, capsys, "orchestration", "preview-handoff", "first", "--recommendation", "first",
         data=handoff(project), error="conditions changed")
    assert call(project, capsys, "models", "recommend", "--host", "codex", data={})["model"] == BASE["id"]
    with Store(project).transaction(write=False) as conn:
        assert get(conn, coordination.KIND, "first") is None
    assert settings(project)["schema"] == 1
    assert platform.system().lower() in env.OS


def test_handoff_rechecks_target_model_without_claiming_execution(project, capsys):
    proof(project)
    approved(project, capsys, "first")
    observe(project, state="blocked")
    call(project, capsys, "delegate", "handoff", "first", "--supplied", "Receipt",
         error="Refresh model availability")
    entry = call(project, capsys, "delegate", "status", "first")
    assert entry["state"] == "approved" and "handoff" not in entry
    observe(project)
    assert call(project, capsys, "delegate", "handoff", "first")["state"] == "handoff-preview"


def test_actual_primary_outcome_requires_reviewed_parent_execution(project, capsys):
    data = request()
    data.pop("specialist")
    call(project, capsys, "orchestration", "recommend", "--record", "primary-result", data=data)
    actual = {"strategy": "focused-local-evidence", "host": "codex", "model": BASE["id"],
              "rationale": "Operator inspected the pinned source"}
    call(project, capsys, "orchestration", "outcome", "primary-result", data=actual, error="Finish workflow")
    with Store(project).transaction() as conn:
        workflow.advance(conn, project, "parent", "execute", {"summary": "Read the pinned fixture"})
        workflow.advance(conn, project, "parent", "verify", {"results": {
            "fixture correctness": {"passed": True, "evidence": "Read committed bytes"},
        }})
        workflow.advance(conn, project, "parent", "review", {
            "reviewer": "Fixture reviewer", "disposition": "accepted", "evidence": "Confirmed the bytes",
        })
    recorded = call(project, capsys, "orchestration", "outcome", "primary-result", data=actual)
    assert recorded["recommended"] == "current-session"
    assert recorded["actual"] == "focused-local-evidence"
    assert recorded["authority"]["kind"] == "reviewed-workflow"
    assert not any(number is not None for number in recorded["reported_usage"].values())


@pytest.mark.parametrize("tamper", ["none", "mismatched-pause", "foreign-module"])
def test_phase01_primary_outcome_accepts_only_exact_current_review_chain(project, capsys, tamper):
    data = request()
    data.pop("specialist")
    call(project, capsys, "orchestration", "recommend", "--record", "wrapped-outcome", data=data)
    with Store(project).transaction() as conn:
        workflow.advance(conn, project, "parent", "execute", {"summary": "Read pinned fixture"})
        workflow.advance(conn, project, "parent", "verify", {"results": {
            "fixture correctness": {"passed": True, "evidence": "Read committed bytes"},
        }})
        if tamper != "foreign-module":
            workflow.advance(conn, project, "parent", "block", {"reason": "Pause before review"})
            workflow.advance(conn, project, "parent", "resume", {"resolution": "Preserved verification"})
        task = workflow.advance(conn, project, "parent", "review", {
            "reviewer": "Fixture reviewer", "disposition": "accepted", "evidence": "Confirmed bytes",
        })
        if tamper != "foreign-module":
            workflow.advance(conn, project, "parent", "block", {"reason": "Pause at record"})
            task = workflow.advance(conn, project, "parent", "resume", {"resolution": "Preserved review"})
        if tamper != "none":
            if tamper == "mismatched-pause":
                task["history"][-2]["evidence"]["resume_to"] = "VERIFY"
            else:
                next(row for row in reversed(task["history"]) if row["event"] == "verify")["module"] = "other"
            put(conn, "workflow", "parent", task, replace=True)
    if tamper != "none":
        error = "orchestration outcome"
    else:
        error = None
    actual = {"strategy": "focused-local-evidence", "host": "codex", "rationale": "Scope-bound result"}
    result = call(project, capsys, "orchestration", "outcome", "wrapped-outcome", data=actual, error=error)
    if tamper == "none":
        assert result["authority"]["review"]["reviewer"] == "Fixture reviewer"


def test_phase01_outcome_cannot_reuse_identical_plan_body_across_modules(project, capsys):
    flow = "recipe"

    def step(event, evidence):
        return call(project, capsys, "workflow", "step", flow, event, data=evidence)

    def plan():
        step("understand", {"scope": "Local fixture"})
        step("diagnose", {"observation": "Fixture", "hypothesis": "Current section", "experiment": "Read source",
                          "result": "Known", "evidence": "Pinned file"})
        step("plan", {"steps": ["Read source"]})

    def review(key):
        call(project, capsys, "knowledge", "add", key, data={
            "kind": "knowledge", "title": "Artifact", "summary": "Reviewed input",
        })
        step("submit", {"summary": "Fixture proof", "outputs": [f"knowledge:{key}"]})
        step("verify", {"results": {"correct": {"passed": True, "evidence": "Matched fixture"}}})
        step("review", {"reviewer": "Fixture", "disposition": "accepted", "evidence": "Matched source"})

    call(project, capsys, "workflow", "start", flow, "--recipe", "project-planning",
         "--objective", "Review two artifact modules", "--criterion", "correct")
    plan()
    call(project, capsys, "orchestration", "recommend", "--record", "first-plan", data={"task_id": flow})
    review("architecture")
    call(project, capsys, "handoff", "create", "close-one", data={
        "task_id": flow, "objective": "Record first module", "next_action": "Plan second module",
    })
    step("record", {"handoff": "close-one", "summary": "Current first module"})
    step("next", {})
    plan()
    call(project, capsys, "orchestration", "recommend", "--record", "second-plan", data={"task_id": flow})
    review("planning")
    actual = {"strategy": "deterministic", "rationale": "Read-only verification"}
    call(project, capsys, "orchestration", "outcome", "first-plan", data=actual, error="recorded plan attempt")
    assert call(project, capsys, "orchestration", "outcome", "second-plan", data=actual)["authority"]["kind"] == (
        "reviewed-workflow"
    )
