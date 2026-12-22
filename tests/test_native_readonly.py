import hashlib
import json
import os
import subprocess
import sys
import time

import pytest
from test_scheduler import event, freeze, graph, node, planned, project_fixture, run, sha

from aek import native_fixture, native_readonly

project = project_fixture
__all__ = ("planned", "run")
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="Linux monotonic boot scope contract")
isolated_process = pytest.mark.skipif(
    os.environ.get("AEK_SYNTHETIC_PROCESS_GATE") != "1", reason="opt-in private bwrap process qualification"
)


@pytest.fixture
def fixture_key(monkeypatch):
    monkeypatch.setenv(native_readonly.FIXTURE_KEY_ENV, "34" * 32)


def sign(operation, data):
    return data | {"signature": native_readonly.fixture_signature(operation, data)}


def bound(run, *, seconds=30, automatic=False):
    definition = graph()
    if automatic:
        definition = {"nodes": [node("lead", "lead") | {
            "artifact": "fixture-output", "expected_sha256": hashlib.sha256(native_fixture.FIXTURE).hexdigest(),
        }]}
    freeze(run, definition)
    launched = run("scheduler", "launch", "graph")["launched"]
    selected = launched[0]
    binding = {
        **{key: selected[key] for key in ("node", "worker", "attempt", "launch_id")},
        "graph": "graph", "profile_sha256": native_readonly.PROFILE_SHA256,
        "scope_sha256": sha("private synthetic scope"), "controller": "fixture-controller",
    }
    receipt = sign("bind", binding | {"deadline_seconds": seconds})
    state = run("native-readonly", "bind", "graph", selected["node"], data=receipt)
    assert state["state"] == "awaiting-ack"
    return selected, binding, state


def send(run, binding, kind, data, event_id=None, rc=0):
    envelope = binding | {"kind": kind, "event_id": event_id or kind, "data": data}
    return run("native-readonly", "event", "graph", binding["node"], data=sign("event", envelope), rc=rc)


def ids():
    return {"thread_sha256": sha("thread"), "turn_sha256": sha("turn")}


def ack(run, binding):
    return send(run, binding, "ack", {"pid_sha256": sha("pid and start scope"), "thread_sha256": ids()["thread_sha256"]})


def usage(run, binding, sequence=1, **overrides):
    data = {"sequence": sequence, "input": 3, "cached_input": 1, "output": 2, "reasoning": 1, "total": 5}
    return send(run, binding, "usage", ids() | data | overrides, event_id=f"usage-{sequence}")


def stop(run, binding, *, empty=True, pid=None, reason="normal", event_id="stop", rc=0):
    return send(run, binding, "stop", {
        "result": "synthetic-empty" if empty else "unverified", "reason": reason,
        "pid_sha256": pid, "direct_child_reaped": pid is not None, "evidence_sha256": sha("stop proof"),
    }, event_id=event_id, rc=rc)


def test_block_early_payload_and_keep_preack_uncertainty(run, fixture_key):
    selected, binding, before = bound(run)
    owner = {"worker": selected["worker"], "attempt": selected["attempt"], "launch_id": selected["launch_id"]}
    assert before["native_execution"] is False
    assert "Fixture adapter owns" in run("scheduler", "receipt", "graph", "a", rc=2,
                                         data=owner | {"event_id": "bypass", "outcome": "stopped",
                                                       "evidence_sha256": sha("phony stop")})
    assert "Fixture adapter owns" in run("scheduler", "complete", "graph", "a", rc=2,
        data=owner | {"event_id": "bypass-complete", "artifact": "output-a", "artifact_sha256": sha("output-a")})
    assert "Conclusive signed fixture evidence" in run("scheduler", "verify", "graph", "a", rc=2,
        data=owner | {"event_id": "bypass-verify", "verifier": "fixture-reviewer", "result": "passed",
                      "artifact_sha256": sha("output-a"), "evidence_sha256": sha("fake verifier")})
    assert "out of order" in send(run, binding, "usage", ids() | {
        "sequence": 1, "input": 3, "cached_input": 1, "output": 2, "reasoning": 1, "total": 5,
    }, rc=2)
    assert "exactly these fields" in send(run, binding, "unknown", {"prompt": "not retained"}, rc=2)
    assert "Foreign" in send(run, binding | {"scope_sha256": sha("foreign scope")}, "unknown", {}, rc=2)
    send(run, binding, "unknown", {})
    assert send(run, binding, "unknown", {})["duplicate"]
    assert "out of order" in send(run, binding, "unknown", {}, event_id="different-unknown", rc=2)
    assert run("native-readonly", "status", "graph", "a")["ownership_state"] == "unknown"
    assert run("scheduler", "launch", "graph")["launched"] == []
    outcome = stop(run, binding, reason="pre-ack")
    assert outcome["outcome"] == "stopped-without-result"
    assert run("scheduler", "status", "graph")["nodes"]["a"]["state"] == "failed"


def test_exact_order_usage_and_independent_verify_after_timely_stop(run, fixture_key):
    selected, binding, _ = bound(run)
    ack(run, binding)
    send(run, binding, "turn", ids())
    assert "Foreign" in send(run, binding, "usage", ids() | {"turn_sha256": sha("wrong")} | {
        "sequence": 1, "input": 3, "cached_input": 1, "output": 2, "reasoning": 1, "total": 5,
    }, rc=2)
    first = usage(run, binding)
    assert usage(run, binding)["duplicate"]
    assert first["last_usage"]["total"] == 5
    assert "cannot regress" in send(run, binding, "usage", ids() | {
        "sequence": 2, "input": 2, "cached_input": 0, "output": 2, "reasoning": 1, "total": 4,
    }, event_id="regressed", rc=2)
    second = usage(run, binding, 2, input=4, output=4, total=8)
    assert second["last_usage"]["total"] == 8
    terminal = ids() | {"outcome": "completed", "artifact": "output-a", "artifact_sha256": sha("output-a")}
    send(run, binding, "terminal", terminal)
    assert run("scheduler", "status", "graph")["nodes"]["a"]["state"] == "running"
    assert "out of order" in send(run, binding, "usage", ids() | {
        "sequence": 3, "input": 4, "cached_input": 1, "output": 4, "reasoning": 1, "total": 8,
    }, event_id="post-terminal", rc=2)
    stopped = stop(run, binding, pid=sha("pid and start scope"))
    assert stopped["outcome"] == "synthetic-complete"
    assert stopped["scope_state"] == "synthetic-empty" and not stopped["production_scope_proof"]
    state = run("scheduler", "status", "graph")
    assert state["nodes"]["a"]["state"] == "returned"
    check = event(selected, "independent-grade", verifier="fixture-reviewer", result="passed",
                  artifact_sha256=sha("output-a"), evidence_sha256=sha("independent artifact proof"))
    assert run("scheduler", "verify", "graph", "a", data=check)["nodes"]["a"]["state"] == "verified"


def test_host_expiry_does_not_credit_late_usage_and_stop_reconciles(run, fixture_key, monkeypatch):
    boot = sha("synthetic boot")
    local = 5 * native_readonly.NS_PER_SECOND
    monkeypatch.setattr(native_readonly, "_clock", lambda: (boot, local))
    selected, binding, saved = bound(run, seconds=1)
    ack(run, binding)
    send(run, binding, "turn", ids())
    # The graph's fake tick cannot replace or prematurely expire this host-clock attempt.
    run("scheduler", "tick", "graph", data={"from": 0, "to": 10})
    assert run("native-readonly", "status", "graph", "a")["ownership_state"] == "running"
    local = saved["deadline_ns"]
    assert "Physical deadline" in send(run, binding, "usage", ids() | {
        "sequence": 1, "input": 3, "cached_input": 1, "output": 2, "reasoning": 1, "total": 5,
    }, rc=2)
    uncertain = stop(run, binding, empty=False, pid=sha("pid and start scope"), reason="deadline")
    assert uncertain["direct_child_reaped"] and uncertain["scope_state"] == "unverified"
    assert run("native-readonly", "status", "graph", "a")["ownership_state"] == "unknown"
    assert "Fixture adapter owns" in run(
        "scheduler", "receipt", "graph", "a", rc=2,
        data=event(selected, "bypass-after-reap", outcome="stopped", evidence_sha256=sha("direct child reaped")),
    )
    assert "definitively failed" in run("scheduler", "retry", "graph", "a", data=event(selected, "early"), rc=2)
    assert "Foreign PID" in stop(run, binding, pid=sha("foreign"), reason="deadline", event_id="foreign", rc=2)
    safely_stopped = stop(run, binding, pid=sha("pid and start scope"), reason="deadline", event_id="proof")
    assert safely_stopped["outcome"] == "stopped-without-result"
    assert run("scheduler", "retry", "graph", "a", data=event(selected, "later"))["nodes"]["a"]["state"] == "pending"


@isolated_process
@pytest.mark.parametrize("scenario", ["normal", "cancel", "deadline", "pre-ack"])
def test_fixed_automatic_stdio_uses_real_host_deadline_and_only_synthetic_scope(run, fixture_key, scenario):
    bound(run, seconds=1 if scenario in {"deadline", "pre-ack"} else 10, automatic=True)
    start = time.monotonic()
    result = run("native-readonly", "rehearse", "graph", "lead", "--scenario", scenario)
    elapsed = time.monotonic() - start
    assert all(result["boundary"].values())
    assert result["direct_child_reaped"] and result["scope_state"] == "synthetic-empty"
    assert not result["real_native_execution"] and not result["production_scope_proof"]
    if scenario in {"deadline", "pre-ack"}:
        assert elapsed >= 0.6
    assert result["outcome"] == ("synthetic-complete" if scenario == "normal" else "stopped-without-result")
    saved = run("native-readonly", "status", "graph", "lead")
    if scenario == "normal":
        assert saved["usage_count"] == 2 and saved["last_usage"]["total"] == 8
    assert saved["dispatch"]["worker_sha256"] == native_fixture.WORKER_SHA256
    assert saved["dispatch"]["isolation_sha256"] == native_fixture.ISOLATION_SHA256
    assert "must not dispatch again" in run("native-readonly", "rehearse", "graph", "lead", "--scenario", scenario, rc=2)


@isolated_process
def test_fixture_parent_loss_remains_unreconciled_without_external_scope(run, planned, fixture_key):
    _, binding, _ = bound(run, seconds=15, automatic=True)
    process = subprocess.Popen([
        sys.executable, "-m", "aek", "--root", str(planned), "native-readonly", "rehearse",
        "graph", "lead", "--scenario", "parent-death",
    ], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        limit = time.monotonic() + 5
        while time.monotonic() < limit:
            state = run("native-readonly", "status", "graph", "lead")
            if state["state"] == "acknowledged":
                break
            if process.poll() is not None:
                pytest.fail(process.communicate()[1].decode())
            time.sleep(0.05)
        else:
            pytest.fail("Fixed synthetic subprocess never acknowledged")
        from pathlib import Path

        children = subprocess.check_output(
            ["/usr/bin/ps", "--ppid", str(process.pid), "-o", "pid="], text=True, timeout=3
        ).split()
        assert len(children) == 1
        direct = Path("/proc") / children[0] / "stat"
        process.kill()
        process.communicate(timeout=5)
        cutoff = time.monotonic() + 3
        while direct.exists() and time.monotonic() < cutoff:
            try:
                child_state = direct.read_text().rsplit(")", 1)[-1].split()[0]
            except FileNotFoundError:
                break
            if child_state == "Z":
                break
            time.sleep(0.02)
        else:
            assert not direct.exists(), "known fixture supervisor is still alive"
        assert run("native-readonly", "status", "graph", "lead")["scope_state"] == "unverified"
        assert run("scheduler", "launch", "graph")["launched"] == []
        assert "must not dispatch again" in run(
            "native-readonly", "rehearse", "graph", "lead", "--scenario", "normal", rc=2
        )
        assert stop(run, binding, empty=False, pid=state["pid_sha256"], reason="parent-death")["scope_state"] == "unverified"
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=5)


def test_signed_payload_does_not_persist_raw_signature(run, fixture_key):
    _, binding, _ = bound(run)
    data = binding | {"kind": "unknown", "event_id": "unknown", "data": {}}
    packet = sign("event", data)
    bad = packet | {"signature": "00" * 32}
    assert "did not authenticate" in run("native-readonly", "event", "graph", "a", data=bad, rc=2)
    state = run("native-readonly", "event", "graph", "a", data=packet)
    assert packet["signature"] not in json.dumps(state)
    assert "signature" not in json.dumps(state)


def test_committed_readback_refuses_dispatch_if_state_changed(run, fixture_key, monkeypatch):
    from aek.core import put, required

    bound(run, automatic=True)
    observations = []
    real_readback = native_fixture._readback
    # This models a race before subprocess setup, so the unit test does not
    # require a host-installed isolation binary. Physical tests still do.
    monkeypatch.setattr(native_fixture, "_prereqs", lambda: (None, "unused-net", "unused-pid"))

    def change_after_commit(store, root, project, binding, dispatch):
        with store.transaction() as conn:
            row = required(conn, native_readonly.KIND, "graph/lead/1")
            assert row["binding"] == binding
            assert row["dispatch"] == dispatch
            row["dispatch"] = row["dispatch"] | {"scenario": "cancel"}
            put(conn, native_readonly.KIND, "graph/lead/1", row, replace=True)
        observations.append("separate connection sees and changes persisted intent")
        return real_readback(store, root, project, binding, dispatch)

    def unexpected(*args, **kwargs):
        pytest.fail("Subprocess before successful committed readback")

    monkeypatch.setattr(native_fixture, "_readback", change_after_commit)
    monkeypatch.setattr(native_fixture, "_command", unexpected)
    monkeypatch.setattr(native_fixture, "_spawn", unexpected)
    assert "Committed exact dispatch reservation is not available" in run(
        "native-readonly", "rehearse", "graph", "lead", "--scenario", "normal", rc=2
    )
    assert observations == ["separate connection sees and changes persisted intent"]
    state = run("native-readonly", "status", "graph", "lead")
    assert state["state"] == "awaiting-ack" and state["dispatch"]["state"] == "reserved-before-spawn"
    assert state["dispatch"]["scenario"] == "cancel"


@isolated_process
def test_isolation_initialization_failure_never_sends_fixture_begin(run, fixture_key, monkeypatch):
    bound(run, automatic=True)
    monkeypatch.setattr(native_fixture, "_command", lambda *args: ["/usr/bin/false"])
    assert "no fixture command sent" in run(
        "native-readonly", "rehearse", "graph", "lead", "--scenario", "normal", rc=2
    )
    state = run("native-readonly", "status", "graph", "lead")
    assert state["ownership_state"] == "unknown"
    assert state["scope_state"] == "unverified"
    assert state["usage_count"] == 0 and set(state["events"]) == {"auto-stop"}


def test_external_scope_cannot_be_shared_by_two_launches(run, fixture_key):
    selected, binding, saved = bound(run)
    other = run("scheduler", "status", "graph")["nodes"]["b"]["attempts"][0]
    request = binding | {key: other[key] for key in ("node", "worker", "launch_id", "attempt")}
    assert selected["launch_id"] != request["launch_id"]
    assert "different claim" in run("native-readonly", "bind", "graph", "b", rc=2,
        data=sign("bind", request | {"deadline_seconds": 30}))
    assert run("native-readonly", "status", "graph", "a")["binding"] == saved["binding"]


def test_timely_terminal_does_not_credit_teardown_at_deadline(run, fixture_key, monkeypatch):
    boot = sha("stable clock incarnation")
    local = 5 * native_readonly.NS_PER_SECOND
    monkeypatch.setattr(native_readonly, "_clock", lambda: (boot, local))
    _, binding, saved = bound(run, seconds=1)
    ack(run, binding)
    send(run, binding, "turn", ids())
    usage(run, binding)
    send(run, binding, "terminal", ids() | {
        "outcome": "completed", "artifact": "output-a", "artifact_sha256": sha("output-a"),
    })
    local = saved["deadline_ns"]
    late = stop(run, binding, pid=sha("pid and start scope"))
    assert late["state"] == "closed" and late["scope_state"] == "synthetic-empty"
    assert late["outcome"] == "stopped-without-result"
    attempt = run("scheduler", "status", "graph")["nodes"]["a"]["attempts"][-1]
    assert attempt["state"] == "failed" and "artifact" not in attempt
