import hashlib
import io
import json
import shutil
import subprocess
import sys

import pytest
from test_modular_workflow import git, new, prepare
from test_modular_workflow import project as project_fixture

from aek import cli, knowledge, scheduler, workflow
from aek.core import Store, settings

project = project_fixture


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def node(key, role="specialist", deps=(), required=True, worker=None, timeout=5, retries=1):
    return {
        "id": key, "worker": worker or "worker-" + key, "role": role, "required": required,
        "depends_on": list(deps), "artifact": "output-" + key, "expected_sha256": sha("output-" + key),
        "timeout": timeout, "retries": retries,
    }


def graph():
    return {"nodes": [node("a"), node("b"), node("c", deps=("b",), required=False), node("d", "lead", ("a", "b"))]}


@pytest.fixture
def planned(project):
    with Store(project).transaction() as conn:
        new(conn, project, "parent", "planning")
        prepare(conn, project, "parent")
        knowledge.knowledge(conn, "target", {"kind": "knowledge", "title": "Planning result", "summary": "Test fixture"})
    return project


@pytest.fixture
def run(planned, monkeypatch, capsys):
    def call(*parts, data=None, rc=0, root=None):
        if data is not None:
            monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(json.dumps(data).encode())))
            parts += ("--data", "-")
        actual = cli.main(["--root", str(root or planned), *parts])
        capture = capsys.readouterr()
        assert actual == rc, (parts, capture.err)
        return json.loads(capture.out) if rc == 0 else capture.err
    return call


def freeze(run, definition=None, key="graph"):
    definition = definition or graph()
    preview = run("scheduler", "preview", key, "--workflow", "parent", data=definition)
    approval = {
        "reviewer": "graph-reviewer", "approval_digest": preview["approval_digest"],
        "evidence_sha256": sha("Reviewed bounded graph"),
    }
    return run("scheduler", "freeze", key, "--workflow", "parent", data=definition | {"review": approval})


def event(intent, name, **fields):
    return {key: intent[key] for key in ("launch_id", "attempt", "worker")} | {"event_id": name} | fields


def receipt(run, intent, outcome, name=None):
    state = event(intent, name or intent["node"] + "-" + outcome + "-" + str(intent["attempt"]),
                  outcome=outcome, evidence_sha256=sha("fake-controller:" + outcome))
    return run("scheduler", "receipt", "graph", intent["node"], data=state)


def return_artifact(run, intent, value=None):
    key = intent["node"]
    return run("scheduler", "complete", "graph", key,
               data=event(intent, "return-" + key + "-" + str(intent["attempt"]),
                          artifact="output-" + key, artifact_sha256=sha(value or "output-" + key)))


def verify(run, intent, value=None, result="passed"):
    key = intent["node"]
    return run("scheduler", "verify", "graph", key,
               data=event(intent, "check-" + key + "-" + str(intent["attempt"]), result=result,
                          verifier="checker", evidence_sha256=sha("Independent test:" + key),
                          artifact_sha256=sha(value or "output-" + key)))


def submitted(run, rc=0):
    return run("workflow", "step", "parent", "submit", rc=rc,
               data={"summary": "Independently checked plan", "outputs": ["knowledge:target"]})


def test_cli_crash_resume_retry_preserves_sibling_and_parent_requires_fan_in(run):
    initial = freeze(run)
    assert initial["graph"]["adapter"] == "deterministic-fake"
    assert "Finish the independently verified" in submitted(run, rc=2)
    assert run("workflow", "show", "parent")["stage"] == "EXECUTE"
    a, b = run("scheduler", "launch", "graph")["launched"]
    assert (a["node"], b["node"]) == ("a", "b")
    snapshot = run("scheduler", "status", "graph")
    assert run("scheduler", "launch", "graph")["launched"] == []
    assert run("scheduler", "status", "graph") == snapshot
    receipt(run, a, "unknown")
    stuck = event(a, "too-early")
    assert "definitively failed" in run("scheduler", "retry", "graph", "a", data=stuck, rc=2)
    receipt(run, b, "accepted")
    return_artifact(run, b)
    sibling = verify(run, b)["nodes"]["b"]
    c, = run("scheduler", "launch", "graph")["launched"]
    assert c["node"] == "c"
    receipt(run, c, "unknown")
    receipt(run, a, "stopped")
    run("scheduler", "retry", "graph", "a", data=event(a, "retry-a"))
    newer, = run("scheduler", "launch", "graph")["launched"]
    assert newer["attempt"] == 2 and newer["launch_id"] != a["launch_id"]
    foreign = event(a, "late-a", outcome="accepted", evidence_sha256=sha("late"))
    assert "Stale or foreign" in run("scheduler", "receipt", "graph", "a", data=foreign, rc=2)
    receipt(run, newer, "accepted")
    return_artifact(run, newer)
    ready = verify(run, newer)
    assert ready["nodes"]["b"] == sibling
    lead, = run("scheduler", "launch", "graph")["launched"]
    assert lead["node"] == "d"
    receipt(run, lead, "accepted")
    return_artifact(run, lead)
    assert "required" in run("scheduler", "finish", "graph", rc=2)
    verify(run, lead)
    assert "Settle" in run("scheduler", "finish", "graph", rc=2)
    receipt(run, c, "stopped")
    outcome = run("scheduler", "finish", "graph")
    assert outcome["state"] == "finished"
    assert outcome["nodes"]["c"]["state"] == "failed"
    assert outcome["nodes"]["b"] == sibling
    assert run("scheduler", "finish", "graph") == outcome
    assert run("workflow", "show", "parent")["stage"] == "EXECUTE"
    assert submitted(run)["stage"] == "VERIFY"


def test_cli_attempt_permissions_dedup_deadline_and_wrong_evidence(run):
    freeze(run)
    a, b = run("scheduler", "launch", "graph")["launched"]
    foreign = event(a, "foreign", outcome="accepted", evidence_sha256=sha("x")) | {"worker": b["worker"]}
    state = run("scheduler", "status", "graph")
    assert "Stale or foreign" in run("scheduler", "receipt", "graph", "a", data=foreign, rc=2)
    assert state == run("scheduler", "status", "graph")
    accepted = event(a, "accept-a", outcome="accepted", evidence_sha256=sha("origin"))
    run("scheduler", "receipt", "graph", "a", data=accepted)
    state = run("scheduler", "status", "graph")
    assert run("scheduler", "receipt", "graph", "a", data=accepted)["duplicate"]
    assert "already used" in run("scheduler", "receipt", "graph", "a",
                                 data=accepted | {"evidence_sha256": sha("changed")}, rc=2)
    assert state == run("scheduler", "status", "graph")
    bad = event(a, "bad", artifact="other", artifact_sha256=sha("wrong"))
    assert "declared artifact" in run("scheduler", "complete", "graph", "a", data=bad, rc=2)
    return_artifact(run, a, "different content")
    self_check = event(a, "self-check", artifact_sha256=sha("different content"), result="passed",
                       evidence_sha256=sha("proof"), verifier=a["worker"])
    assert "independent" in run("scheduler", "verify", "graph", "a", data=self_check, rc=2)
    assert "expected digest" in run("scheduler", "verify", "graph", "a",
                                    data=self_check | {"verifier": "checker"}, rc=2)
    verify(run, a, "different content", "failed")
    stale = run("scheduler", "tick", "graph", data={"from": 0, "to": 5})
    assert stale["nodes"]["b"]["state"] == "unknown"
    assert run("scheduler", "tick", "graph", data={"from": 0, "to": 5})["duplicate"]
    assert run("scheduler", "launch", "graph")["launched"] == []
    late = event(b, "too-late", outcome="accepted", evidence_sha256=sha("late"))
    assert "After deadline" in run("scheduler", "receipt", "graph", "b", data=late, rc=2)
    receipt(run, b, "stopped")
    run("scheduler", "retry", "graph", "b", data=event(b, "retry-b"))
    newer, = run("scheduler", "launch", "graph")["launched"]
    receipt(run, newer, "stopped")
    assert "retry budget" in run("scheduler", "retry", "graph", "b", data=event(newer, "retry-bx"), rc=2)


@pytest.mark.parametrize("variant", ["cycle", "unknown", "permissions", "required-on-optional", "bad-review"])
def test_invalid_or_unreviewed_graph_does_not_create_state(run, variant):
    graph_data = graph()
    nodes = graph_data["nodes"]
    if variant == "cycle":
        nodes[0]["depends_on"] = ["d"]
    if variant == "unknown":
        nodes[0]["depends_on"] = ["nonexistent"]
    if variant == "permissions":
        nodes[0]["network"] = True
    if variant == "required-on-optional":
        nodes[3]["depends_on"] = ["c"]
    if variant == "bad-review":
        assert "exact graph" in run("scheduler", "freeze", "graph", "--workflow", "parent", rc=2,
                                    data=graph_data | {"review": {"reviewer": "reviewer", "approval_digest": sha("x"),
                                                                   "evidence_sha256": sha("y")}})
    else:
        errors = {"cycle": "cycle", "unknown": "Unknown graph dependency",
                  "permissions": "Expected exactly", "required-on-optional": "cannot depend"}
        assert errors[variant] in run("scheduler", "preview", "graph", "--workflow", "parent", data=graph_data, rc=2)
    assert "Unknown scheduler" in run("scheduler", "status", "graph", rc=2)
    assert submitted(run)["stage"] == "VERIFY"


@pytest.mark.parametrize("variant", ["dirty", "copy", "replan"])
def test_binding_drift_rejects_new_mutations(run, planned, variant):
    freeze(run)
    if variant == "dirty":
        (planned / "code.py").write_text("value = 2\n")
    if variant == "copy":
        planned = shutil.copytree(planned, planned.with_name(planned.name + "-copy"))
    if variant == "replan":
        run("workflow", "step", "parent", "rediagnose", data={"reason": "Reconsider baseline"})
        run("workflow", "step", "parent", "diagnose",
            data={"observation": "Changed inputs", "hypothesis": "Fixture state", "experiment": "Reread",
                  "result": "Confirmed", "evidence": "New fixture proof"})
        run("workflow", "step", "parent", "plan", data={"steps": ["Check fixture"], "revision_reason": "New proof"})
    prior = run("scheduler", "status", "graph", root=planned)
    assert prior["binding_state"] == "not-current"
    run("scheduler", "launch", "graph", root=planned, rc=2)
    assert run("scheduler", "status", "graph", root=planned) == prior


def test_old_store_shape_and_new_records_coexist(planned, run):
    with Store(planned).transaction(write=False) as conn:
        before = conn.execute("SELECT sql FROM sqlite_master WHERE name='records'").fetchone()
    freeze(run)
    with Store(planned).transaction(write=False) as conn:
        assert conn.execute("SELECT sql FROM sqlite_master WHERE name='records'").fetchone() == before
        assert settings(planned)["project"]["id"] == scheduler.status(
            planned, conn, settings(planned)["project"]["id"], "graph"
        )["graph"]["binding"]["project"]
    assert run("workflow", "show", "parent")["stage"] == "EXECUTE"


def test_subprocess_crash_restart_and_concurrent_intent_reservations(run, planned):
    freeze(run)
    base = [sys.executable, "-m", "aek", "--root", str(planned), "scheduler"]
    # The first CLI process commits intents and exits before a fake worker receipt.
    one = subprocess.Popen([*base, "launch", "graph"], stdout=subprocess.PIPE, text=True)
    two = subprocess.Popen([*base, "launch", "graph"], stdout=subprocess.PIPE, text=True)
    first = json.loads(one.communicate(timeout=15)[0])["launched"]
    second = json.loads(two.communicate(timeout=15)[0])["launched"]
    assert one.returncode == two.returncode == 0
    assert sorted(len(result) for result in (first, second)) == [0, 2]
    rest = subprocess.run([*base, "status", "graph"], capture_output=True, text=True, check=True, timeout=15)
    states = json.loads(rest.stdout)["nodes"]
    assert all(states[key]["state"] == "intent" and len(states[key]["attempts"]) == 1 for key in ("a", "b"))
    assert "Reconcile" in run("workflow", "step", "parent", "rediagnose", rc=2, data={"reason": "fixture"})
    assert run("scheduler", "launch", "graph")["launched"] == []


def test_linked_openspec_fingerprint_is_part_of_current_approval(run, planned):
    with Store(planned).transaction() as conn:
        folder = planned / "openspec" / "changes" / "bound-approval"
        folder.mkdir(parents=True)
        for key in ("proposal", "design", "tasks"):
            (folder / (key + ".md")).write_text("# Approved fixture")
        spec = folder / "specs" / "fixture"
        spec.mkdir(parents=True)
        (spec / "spec.md").write_text("# Synthetic specification")
        approval = workflow.approve_plan(conn, planned, "bound-approval", "plan-reviewer")
        new(conn, planned, "approved", "planning", change="bound-approval")
        prepare(conn, planned, "approved")
    git(planned, "add", "openspec")
    git(planned, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "spec")
    data = graph()
    reviewed = run("scheduler", "preview", "spec-graph", "--workflow", "approved", data=data)
    assert reviewed["binding"]["approval"]["fingerprint"] == approval["fingerprint"]
    run("scheduler", "freeze", "spec-graph", "--workflow", "approved", data=data | {
        "review": {"reviewer": "outside", "approval_digest": reviewed["approval_digest"], "evidence_sha256": sha("proof")}
    })
    (folder / "design.md").write_text("# Changed")
    assert "OpenSpec artifacts changed" in run("scheduler", "launch", "spec-graph", rc=2)


def test_lead_and_specialist_limits_with_backlog(run):
    freeze(run, {"nodes": [node("a"), node("b"), node("c"), node("d", "lead"), node("e", worker="worker-a")]})
    initial = run("scheduler", "launch", "graph")["launched"]
    assert [item["node"] for item in initial] == ["a", "b", "d"]
    assert run("scheduler", "launch", "graph")["launched"] == []
    receipt(run, initial[1], "accepted")
    return_artifact(run, initial[1])
    c, = run("scheduler", "launch", "graph")["launched"]
    assert c["node"] == "c"
    assert run("scheduler", "launch", "graph")["launched"] == []


def test_many_idle_ticks_do_not_consume_deadline_or_terminal_recovery(run):
    freeze(run, {"nodes": [node("lead", "lead")]})
    for n in range(300):
        run("scheduler", "tick", "graph", data={"from": n, "to": n + 1})
    idle = run("scheduler", "status", "graph")
    assert idle["events"] == {} and idle["clock_transitions"] == []
    assert idle["clock"] == 300
    assert run("scheduler", "tick", "graph", data={"from": 299, "to": 300})["duplicate"]
    assert run("scheduler", "tick", "graph", data={"from": 5, "to": 6})["stale_tick"]
    assert "watermark changed" in run("scheduler", "tick", "graph", data={"from": 299, "to": 301}, rc=2)
    assert run("scheduler", "status", "graph") == idle
    launched, = run("scheduler", "launch", "graph")["launched"]
    assert launched["deadline"] == 305
    receipt(run, launched, "unknown", "initial-unknown")
    more = event(launched, "repeat-unknown", outcome="unknown", evidence_sha256=sha("same uncertainty"))
    assert "needs reconciliation" in run("scheduler", "receipt", "graph", "lead", data=more, rc=2)
    receipt(run, launched, "accepted")
    before = run("scheduler", "tick", "graph", data={"from": 300, "to": 304})
    assert before["nodes"]["lead"]["state"] == "running"
    at = run("scheduler", "tick", "graph", data={"from": 304, "to": 305})
    assert at["nodes"]["lead"]["state"] == "unknown"
    assert len(at["clock_transitions"]) == 1
    assert run("scheduler", "status", "graph")["clock_transitions"] == at["clock_transitions"]
    run("scheduler", "tick", "graph", data={"from": 305, "to": 306})
    assert len(run("scheduler", "status", "graph")["clock_transitions"]) == 1
    assert run("scheduler", "launch", "graph")["launched"] == []
    receipt(run, launched, "stopped")
    run("scheduler", "retry", "graph", "lead", data=event(launched, "retry-lead"))
    newer, = run("scheduler", "launch", "graph")["launched"]
    assert newer["deadline"] == 311
    receipt(run, newer, "accepted")
    return_artifact(run, newer)
    verify(run, newer)
    assert run("scheduler", "finish", "graph")["state"] == "finished"
