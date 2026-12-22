import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Barrier, Thread

import pytest
from test_scheduler import event, freeze, sha
from test_scheduler import planned as base_planned
from test_scheduler import project as base_project
from test_scheduler import run as base_run

from aek import native_dispatch as nd
from aek import native_readonly as nr
from aek import scheduler
from aek.core import Error, Store, get, required, settings

_project_fixture = pytest.fixture(name="project")(base_project.__wrapped__)
_planned_fixture = pytest.fixture(name="planned")(base_planned.__wrapped__)
_run_fixture = pytest.fixture(name="run")(base_run.__wrapped__)


def stage(run, planned, monkeypatch):
    monkeypatch.setattr(nr, "_clock", lambda: (sha("boot"), 400))
    freeze(run)
    intent = run("scheduler", "launch", "graph")["launched"][0]
    manifest = {
        "executable_sha256": nd.EXECUTABLE_SHA256, "profile_sha256": nd.PROFILE_SHA256,
        "scope_sha256": sha("owned-scope"), "broker_sha256": sha("trusted-broker"),
        "deadline_seconds": 10,
    }
    project = settings(planned)["project"]["id"]
    payload = {k: intent[k] for k in ("launch_id", "attempt", "worker")}
    return intent, manifest, project, payload


def reserve(planned, intent, manifest, project, payload):
    with Store(planned).transaction() as conn:
        return nd.reserve(planned, conn, project, "graph", intent["node"], payload, manifest)


def check_state(planned, key, intent, state, slot):
    with Store(planned).transaction(write=False) as conn:
        assert required(conn, nd.KIND, key)["state"] == state
        assert required(conn, scheduler.KIND, "graph")["nodes"][intent["node"]]["state"] == slot


def test_dispatch_and_first_command_each_commit_before_hook(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    check_state(planned, key, intent, nd.PENDING, "intent")
    escaped = []
    def launch(readback, authorize):
        assert readback["state"] == nd.SPENT
        check_state(planned, key, intent, nd.SPENT, "unknown")
        escaped.append(authorize)
        assert authorize()["state"] == nd.INITIALIZE_SPENT
        check_state(planned, key, intent, nd.INITIALIZE_SPENT, "unknown")
        with pytest.raises(Error, match="already consumed"):
            authorize()
        return "fixture handshake"
    assert nd.dispatch_once(planned, project, key, manifest, launch) == "fixture handshake"
    with pytest.raises(Error, match="not active"):
        escaped[0]()
    with pytest.raises(Error, match="already consumed"):
        nd.dispatch_once(planned, project, key, manifest, launch)


@pytest.mark.parametrize("attribute", ["profile_sha256", "executable_sha256", "scope_sha256", "broker_sha256"])
def test_wrong_native_binding_never_calls_hook(run, planned, monkeypatch, attribute):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    with pytest.raises(Error):
        nd.dispatch_once(planned, project, key, manifest | {attribute: sha("different")},
                         lambda *_: pytest.fail("invalid binding dispatched"))
    check_state(planned, key, intent, nd.PENDING, "intent")


@pytest.mark.parametrize("boot,now", [("new-boot", 401), ("boot", 399), ("boot", 10_000_000_400)])
def test_changed_boot_backwards_time_or_expiry_does_not_send(run, planned, monkeypatch, boot, now):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    monkeypatch.setattr(nr, "_clock", lambda: (sha(boot), now))
    with pytest.raises(Error, match="clock or deadline"):
        nd.dispatch_once(planned, project, key, manifest, lambda *_: pytest.fail("expired"))
    check_state(planned, key, intent, nd.PENDING, "intent")


def test_native_gate_refuses_generic_synthetic_and_manual_release(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    monkeypatch.setenv(nr.FIXTURE_KEY_ENV, sha("synthetic-key"))
    unsigned = payload | {
        "graph": "graph", "node": intent["node"], "profile_sha256": nr.PROFILE_SHA256,
        "scope_sha256": sha("synthetic-scope"), "controller": "fixture-controller",
        "deadline_seconds": 10,
    }
    with Store(planned).transaction() as conn, pytest.raises(Error, match="cannot be rebound"):
        nr.bind(planned, conn, project, "graph", intent["node"],
                unsigned | {"signature": nr.fixture_signature("bind", unsigned)})
    for outcome in ("accepted", "stopped"):
        data = event(intent, outcome, outcome=outcome, evidence_sha256=sha(outcome))
        assert "generic evidence cannot settle" in run("scheduler", "receipt", "graph", intent["node"],
                                                        data=data, rc=2)
    run("scheduler", "tick", "graph", data={"from": 0, "to": 20})
    check_state(planned, key, intent, nd.PENDING, "intent")
    assert "generic evidence cannot settle" in run("scheduler", "retry", "graph", intent["node"],
                                                   data=event(intent, "retry"), rc=2)


def test_same_scope_cannot_reserve_sibling_or_rebind(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    reserve(planned, intent, manifest, project, payload)
    with pytest.raises(Error, match="exclusive native lease"):
        reserve(planned, intent, manifest, project, payload)
    graph = run("scheduler", "status", "graph")
    sibling = graph["nodes"]["b"]["attempts"][0]
    payload = {k: sibling[k] for k in payload}
    with pytest.raises(Error, match="scope already reserved"):
        reserve(planned, sibling, manifest, project, payload)


def test_two_competitors_only_one_callback(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    gate = Barrier(2)
    won, rejected = [], []
    def contender():
        gate.wait(timeout=3)
        try:
            def launch(_, authorize):
                authorize()
                won.append(True)
            nd.dispatch_once(planned, project, key, manifest, launch)
        except Error as exc:
            rejected.append(str(exc))
    threads = [Thread(target=contender) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=4)
    assert won == [True] and len(rejected) == 1
    check_state(planned, key, intent, nd.INITIALIZE_SPENT, "unknown")


@pytest.mark.parametrize("send_initialize", [False, True])
def test_process_loss_preserves_half_open_lease_across_fresh_processes(run, planned, monkeypatch,
                                                                      send_initialize):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    marker = planned.parent / (planned.name + "-fixed-dispatch.txt")
    source = """import json,os,sys
from pathlib import Path
from aek import native_dispatch as n, native_readonly as r
from aek.core import Error
root,project,key,raw,marker,b,mode=sys.argv[1:]
r._clock=lambda:(b,401)
def hook(_, init):
    if mode=='before-command':
        init()
    with Path(marker).open('a') as f:
        f.write('called\\n')
    os._exit(17)
try:
    n.dispatch_once(Path(root),project,key,json.loads(raw),hook)
except Error:
    sys.exit(19)
"""
    env = os.environ | {"PYTHONPATH": str(Path(nd.__file__).resolve().parents[1])}
    args = [sys.executable, "-c", source, str(planned), project, key, json.dumps(manifest),
            str(marker), sha("boot"), "before-command" if send_initialize else "before-ack"]
    assert subprocess.run(args, env=env, timeout=12, check=False).returncode == 17
    assert subprocess.run(args, env=env, timeout=12, check=False).returncode == 19
    assert marker.read_text() == "called\n"
    check_state(planned, key, intent, nd.INITIALIZE_SPENT if send_initialize else nd.SPENT, "unknown")


def test_rollback_does_not_publish_reservation_or_scope(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    with pytest.raises(RuntimeError, match="fault before commit"), Store(planned).transaction() as conn:
        key = nd.reserve(planned, conn, project, "graph", intent["node"], payload, manifest)["id"]
        raise RuntimeError("fault before commit")
    with Store(planned).transaction(write=False) as conn:
        assert get(conn, nd.KIND, key) is None
        assert get(conn, nd.SCOPE_KIND, manifest["scope_sha256"]) is None
    assert reserve(planned, intent, manifest, project, payload)["id"] == key


def test_changed_binding_before_command_never_sends_and_keeps_capacity(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    def mutate_then_send(_, gate):
        (planned / "code.py").write_text("changed = True\n")
        gate()
        pytest.fail("send after source drift")
    with pytest.raises(Error, match="ownership remains held"):
        nd.dispatch_once(planned, project, key, manifest, mutate_then_send)
    check_state(planned, key, intent, nd.SPENT, "unknown")
    (planned / "code.py").write_bytes(b"value = 1\n")
    with pytest.raises(Error, match="already consumed"):
        nd.dispatch_once(planned, project, key, manifest, lambda *_: pytest.fail("redelivered"))


def test_failed_fresh_readback_never_dispatches(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    original = nd._load
    def refuse_readback(root, conn, project, key, expected_manifest, expected):
        if expected == nd.SPENT:
            raise Error("fault in fresh readback")
        return original(root, conn, project, key, expected_manifest, expected)
    monkeypatch.setattr(nd, "_load", refuse_readback)
    with pytest.raises(Error, match="fault in fresh readback"):
        nd.dispatch_once(planned, project, key, manifest, lambda *_: pytest.fail("no readback"))
    check_state(planned, key, intent, nd.SPENT, "unknown")


def test_return_without_initialize_cannot_report_success(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    with pytest.raises(Error, match="ownership remains held"):
        nd.dispatch_once(planned, project, key, manifest, lambda *_: "not a handshake")
    check_state(planned, key, intent, nd.SPENT, "unknown")


def test_broker_exception_preserves_quarantine_and_does_not_echo_raw_message(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    def raise_opaque(*_):
        raise RuntimeError("opaque-broker-output-do-not-echo")
    with pytest.raises(Error, match="ownership remains held") as caught:
        nd.dispatch_once(planned, project, key, manifest, raise_opaque)
    assert "opaque-broker-output" not in str(caught.value)
    check_state(planned, key, intent, nd.SPENT, "unknown")


def test_initialize_gate_rejects_foreign_thread(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    key = reserve(planned, intent, manifest, project, payload)["id"]
    denied = []
    def hook(_, authorize):
        def contender():
            try:
                authorize()
            except Error:
                denied.append(True)
        t = Thread(target=contender)
        t.start()
        t.join(timeout=3)
        assert denied == [True]
        authorize()
    nd.dispatch_once(planned, project, key, manifest, hook)
    check_state(planned, key, intent, nd.INITIALIZE_SPENT, "unknown")
