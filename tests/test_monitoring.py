import hashlib
import json

import pytest
from test_modular_workflow import project as project_fixture
from test_native_readonly import ack, bound, fixture_key, ids, send, stop, usage
from test_scheduler import (
    event,
    freeze,
    node,
    planned,
    receipt,
    return_artifact,
    run,
    sha,
    submitted,
    verify,
)

from aek import cli, monitoring, scheduler, task_utilization, usage_observations
from aek.core import Store, put, settings

project = project_fixture
__all__ = ("fixture_key", "planned", "run")


def metric(report, key):
    return report["graphs"][0]["workflow_usage"]["streams"][0]["metrics"][key]


def report(run):
    return run("monitor", "report", "--graph", "graph")


def selected(report, key):
    return next(node for node in report["graphs"][0]["nodes"] if node["id"] == key)


def snapshot(project):
    return hashlib.sha256(Store(project).path.read_bytes()).hexdigest()


def test_empty_monitor_report_does_not_write_project_database(project, capsys):
    before = snapshot(project)
    args = ["--root", str(project), "monitor", "report"]
    assert cli.main(args) == 0
    empty = json.loads(capsys.readouterr().out)
    assert empty["graphs"] == [] and empty["capture"] == "unavailable"
    assert empty["native_terminal"] == "unqualified"
    assert empty["native_whole_scope"] == "unverified"
    assert cli.main(args) == 0
    assert json.loads(capsys.readouterr().out) == empty
    assert snapshot(project) == before


def _seed_usage(project, conn, index, sequence, metrics, **overrides):
    config = settings(project)
    row = {
        "id": f"evidence-{index}", "provider": "codex", "scope": task_utilization.scope(project, config),
        "source": "untrusted-source-name-must-not-render",
        "measurement": {"task": "parent", "coverage": "self", "aggregation": "session-snapshot",
                        "origin": "native-reported", "session": "native-private-id", "sequence": sequence,
                        "assignment": None, "parent_session": None, "event": "private-evidence"},
        "metrics": metrics, "account": "source-canary-value", "prompt": "/private/raw/hidden-marker",
    }
    row["measurement"].update(overrides)
    put(conn, usage_observations.KIND, row["id"], row)


def _proof(conn, graph, owned, phase, suffix, **updates):
    row = {
        "graph": graph["graph"]["id"], "node": owned["node"], "attempt": owned["attempt"],
        "launch_id": owned["launch_id"], "approval_digest": graph["review"]["approval_digest"],
        "extension": "superpowers", "stage": phase, "tier": "synthetic-attested",
        "evidence_sha256": sha(f"evidence-{suffix}"), "review_sha256": sha(f"review-{suffix}"),
        "description": "<img src=http://fake.invalid/raw-marker>",
    }
    put(conn, monitoring.EXTENSION_KIND, "proof-" + suffix, row | updates)


def test_monitor_known_zero_and_latest_does_not_fill_missing_or_leak_raw(run, planned):
    freeze(run)
    assert report(run)["graphs"][0]["workflow_usage"]["coverage"] == "unavailable"
    with Store(planned).transaction() as conn:
        _seed_usage(planned, conn, 1, 1, {"input_tokens": 10, "cached_input_tokens": 4, "output_tokens": 2,
                                        "total_tokens": 12, "cache_creation_tokens": 1})
        _seed_usage(planned, conn, 2, 2, {"input_tokens": 20, "output_tokens": 6, "total_tokens": 26,
                                        "tool_calls": 0})
        _seed_usage(planned, conn, 3, 2, {"input_tokens": 20, "output_tokens": 6, "total_tokens": 26,
                                        "tool_calls": 0})
        _seed_usage(planned, conn, 4, 3, {"input_tokens": 19, "cached_input_tokens": 2, "output_tokens": 6,
                                        "total_tokens": 25, "tool_calls": 1})
        _seed_usage(planned, conn, 5, 99, {"input_tokens": 50, "output_tokens": 6, "total_tokens": 56},
                    assignment="foreign-specialist")
        _seed_usage(planned, conn, 6, 4, {"input_tokens": 21, "output_tokens": 7, "total_tokens": 28,
                                        "tool_calls": 8})
        _seed_usage(planned, conn, 7, 4, {"input_tokens": 21, "output_tokens": 7, "total_tokens": 28,
                                        "tool_calls": 9})
    before = snapshot(planned)
    result = report(run)
    same = report(run)
    assert result == same and snapshot(planned) == before
    assert metric(result, "total_tokens") == 26
    assert metric(result, "cached_input_tokens") is metric(result, "cache_creation_tokens") is None
    assert metric(result, "uncached_input_tokens") is None
    assert metric(result, "tool_calls") == 0
    rows = result["graphs"][0]["workflow_usage"]
    assert rows["streams"][0]["provider_tools"] == "reported"
    assert rows["excluded"] == 4 and not rows["native_run_verified"] and rows["billable_cost"] is None
    wire = json.dumps(result)
    for forbidden in ("untrusted-source", "native-private-id", "private-evidence", "source-canary", "/private/", "raw"):
        assert forbidden not in wire


def test_old_attempt_counters_and_extension_attestations_isolated(run, planned, fixture_key):
    a, binding, _ = bound(run)
    ack(run, binding)
    send(run, binding, "turn", ids())
    usage(run, binding)
    usage(run, binding, 2, input=4, output=4, total=8)
    with Store(planned).transaction() as conn:
        saved = scheduler.required(conn, scheduler.KIND, "graph")
        for phase in monitoring.PHASES:
            _proof(conn, saved, a, phase, phase)
    scope = stop(run, binding, pid=sha("pid and start scope"), reason="cancelled")
    assert scope["outcome"] == "stopped-without-result"
    run("scheduler", "retry", "graph", "a", data=event(a, "retry"))
    pending = selected(report(run), "a")
    assert pending["current"]["state"] == "pending" and pending["current"]["attempt"] is None
    assert pending["history"][0]["usage"]["total_tokens"] == 8
    assert pending["current"]["usage"]["total_tokens"] is None
    newer, = run("scheduler", "launch", "graph")["launched"]
    receipt(run, newer, "unknown")
    with Store(planned).transaction() as conn:
        saved = scheduler.required(conn, scheduler.KIND, "graph")
        _proof(conn, saved, newer, "selected", "new")
        _proof(conn, saved, newer, "verified", "unsubstantiated", tier="operator-attested")
        _proof(conn, saved, a, "loaded", "wrong", node="b")
    latest = report(run)
    state = selected(latest, "a")
    assert state["current"]["state"] == "unknown" and state["current"]["attempt"] == 2
    assert state["current"]["usage"]["total_tokens"] is None
    assert state["history"][0]["usage"]["total_tokens"] == 8
    assert state["history"][0]["freshness"] == "historical"
    assert state["history"][0]["cancel_reason"] == "cancelled"
    assert state["history"][0]["extensions"][0]["stages"]["verified"] == "synthetic-attested"
    assert state["current"]["extensions"][0]["stages"] == {
        "selected": "synthetic-attested", "loaded": "unknown", "invoked": "unknown", "verified": "insufficient-chain",
    }
    assert state["current"]["extensions"][0]["independent_native_verification"] == "not-observed"
    assert not latest["graphs"][0]["superpowers"]["applies_to_current_workflow"]
    assert latest["graphs"][0]["superpowers"]["loaded"] == "unknown"
    assert latest["graphs"][0]["capacity"]["specialist"] == {"limit": 2, "held": 2, "available": 0}
    assert "raw-marker" not in json.dumps(latest)


def test_historical_verified_graph_after_normal_parent_submission(run):
    freeze(run, {"nodes": [node("lead", "lead")]})
    lead, = run("scheduler", "launch", "graph")["launched"]
    receipt(run, lead, "accepted")
    return_artifact(run, lead)
    verify(run, lead)
    run("scheduler", "finish", "graph")
    assert report(run)["graphs"][0]["freshness"] == "current"
    assert submitted(run)["stage"] == "VERIFY"
    result = report(run)["graphs"][0]
    assert result["freshness"] == "historical" and result["state"] == "verified"
    assert result["parent_stage"] == "VERIFY"
    assert result["nodes"][0]["current"]["freshness"] == "historical"


@pytest.mark.parametrize("boundary, expected", [("dirty", "stale"), ("blocked", "blocked")])
def test_monitor_scope_freshness_is_not_ownership_claim(run, planned, boundary, expected):
    freeze(run)
    run("scheduler", "launch", "graph")
    if boundary == "dirty":
        (planned / "code.py").write_text("not for report")
    else:
        run("workflow", "step", "parent", "block", data={"reason": "sensitive-marker"})
    result = report(run)["graphs"][0]
    assert result["freshness"] == expected and result["state"] == "blocked"
    assert result["capacity"]["specialist"]["held"] == 2
    assert "sensitive-marker" not in json.dumps(result)


def test_cache_subset_relation_is_required_before_derived_uncached_count(run, planned):
    freeze(run)
    with Store(planned).transaction() as conn:
        _seed_usage(planned, conn, 1, 1, {"input_tokens": 10, "cached_input_tokens": 4,
                                        "output_tokens": 2, "total_tokens": 12})
    unknown = report(run)
    assert metric(unknown, "cached_input_tokens") == 4
    assert metric(unknown, "uncached_input_tokens") is None
    with Store(planned).transaction() as conn:
        _seed_usage(planned, conn, 2, 2, {"input_tokens": 20, "cached_input_tokens": 6,
                                        "output_tokens": 3, "total_tokens": 23}, cached_input_subset=True)
    assert metric(report(run), "uncached_input_tokens") == 14
