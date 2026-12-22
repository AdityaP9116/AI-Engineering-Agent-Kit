"""Read-only external controller contract, enabled for synthetic fixtures only."""
from __future__ import annotations

import hmac
import json
import os
import sys
import time
from pathlib import Path

from aek import scheduler
from aek.core import Error, get, identifier, put, required
from aek.workspace import digest

KIND = "native-readonly"
SCOPE_KIND = "native-readonly-scope"
FIXTURE_KEY_ENV = "AEK_PHASE3_FIXTURE_KEY"
PROFILE = {
    "adapter": "synthetic-readonly-v1", "model": "none", "transport": "external-fixture",
    "network": "none", "filesystem": "synthetic-readonly", "tools": [],
    "whole_scope": "synthetic-attestation-only",
}
PROFILE_SHA256 = digest(PROFILE)
NS_PER_SECOND = 1_000_000_000
USAGE_FIELDS = "input cached_input output reasoning total"
COMMON = "graph node attempt worker launch_id profile_sha256 scope_sha256 controller"
EVENT_FIELDS = {
    "unknown": "",
    "ack": "pid_sha256 thread_sha256",
    "turn": "thread_sha256 turn_sha256",
    "usage": f"thread_sha256 turn_sha256 sequence {USAGE_FIELDS}",
    "terminal": "thread_sha256 turn_sha256 outcome artifact artifact_sha256",
    "stop": "pid_sha256 result reason direct_child_reaped evidence_sha256",
}
MAX_USAGE = 8


def profile():
    return PROFILE | {"profile_sha256": PROFILE_SHA256, "native_execution": False, "production_scope_proof": False}


def _boot_sha256():
    if sys.platform != "linux":
        raise Error("Host cannot prove a stable monotonic clock origin")
    try:
        value = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        raise Error("Host cannot prove a stable monotonic clock origin") from None
    if len(value) != 36:
        raise Error("Host cannot prove a stable monotonic clock origin")
    return digest(value)


def physical_ns():
    if not hasattr(time, "CLOCK_BOOTTIME"):
        raise Error("Host cannot enforce physical elapsed time across suspension")
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def _clock():
    return _boot_sha256(), physical_ns()


def fixture_signature(action, unsigned):
    key = os.environ.get(FIXTURE_KEY_ENV)
    if not isinstance(key, str) or not scheduler.HEX.fullmatch(key):
        raise Error("An isolated synthetic controller key is required")
    try:
        wire = json.dumps([action, unsigned], sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    except (TypeError, ValueError):
        raise Error("Malformed controller receipt") from None
    return hmac.digest(bytes.fromhex(key), b"aek:native-readonly-fixture:v1\0" + wire, "sha256").hex()


def _authenticate(action, payload):
    signature = payload.get("signature")
    if not isinstance(signature, str) or not scheduler.HEX.fullmatch(signature):
        raise Error("A valid signed synthetic controller receipt is required")
    unsigned = {name: value for name, value in payload.items() if name != "signature"}
    if not hmac.compare_digest(signature, fixture_signature(action, unsigned)):
        raise Error("Synthetic controller receipt did not authenticate")
    return unsigned


def _record_key(graph, node, number):
    return f"{graph}/{node}/{number}"


def _graph(conn, graph, node):
    record = required(conn, scheduler.KIND, identifier(graph))
    definition, slot = scheduler._at(record, node)
    if not slot["attempts"]:
        raise Error("Stage a durable scheduler launch intent before binding the adapter")
    return record, definition, slot, slot["attempts"][-1]


def _binding(payload, graph, node, definition, slot):
    if (payload["graph"] != graph or payload["node"] != node or payload["profile_sha256"] != PROFILE_SHA256):
        raise Error("Adapter receipt is not bound to this graph, node and fixed read-only profile")
    scheduler._attempt(definition, slot, payload)
    return {
        "graph": graph, "node": node, "launch_id": payload["launch_id"], "attempt": payload["attempt"],
        "worker": payload["worker"], "profile_sha256": PROFILE_SHA256,
        "scope_sha256": scheduler._sha(payload["scope_sha256"]), "controller": identifier(payload["controller"]),
    }


def bind(root, conn, project, graph, node, payload):
    scheduler._shape(payload, COMMON + " deadline_seconds signature")
    data = _authenticate("bind", payload)
    record, definition, slot, attempt = _graph(conn, graph, node)
    scheduler._pin(root, conn, project, record)
    if attempt.get("native_metadata_lease") or attempt.get("native_retry_required"):
        raise Error("A native metadata lease or required retry cannot be rebound to synthetic fixture authority")
    binding = _binding(data, graph, node, definition, slot)
    seconds = scheduler._bounded(data["deadline_seconds"], 1, 120)
    key = _record_key(graph, node, attempt["attempt"])
    previous = get(conn, KIND, key)
    if previous:
        if previous["bind_sha256"] != digest(data):
            raise Error("Existing launch cannot change its scope, profile or deadline")
        return previous | {"duplicate": True}
    if slot["state"] != "intent" or record["state"] != "open":
        raise Error("Only a stored unresolved launch intent can be bound")
    if get(conn, SCOPE_KIND, binding["scope_sha256"]):
        raise Error("Synthetic external scope already belongs to a different claim")
    boot, start = _clock()
    adapter = {
        "binding": binding, "bind_sha256": digest(data), "boot_sha256": boot,
        "started_ns": start, "deadline_ns": start + seconds * NS_PER_SECOND,
        "state": "awaiting-ack", "events": {}, "usage_count": 0, "last_usage": None,
        "direct_child_reaped": None, "scope_state": "unverified", "native_execution": False,
        "production_scope_proof": False,
    }
    attempt["fixture_adapter"] = key
    put(conn, KIND, key, adapter)
    put(conn, SCOPE_KIND, binding["scope_sha256"], {"claim": key, "launch_id": binding["launch_id"]})
    put(conn, scheduler.KIND, graph, record, replace=True)
    return adapter


def _time_state(record):
    boot, current = _clock()
    same_boot = boot == record["boot_sha256"] and current >= record["started_ns"]
    return "active" if same_boot and current < record["deadline_ns"] else "expired" if same_boot else "clock-unverified"


def _ids(data, value, *fields):
    if any(value.get(field) != scheduler._sha(data[field]) for field in fields):
        raise Error("Foreign PID, thread or turn identity")


def _usage(adapter, data):
    sequence = scheduler._bounded(data["sequence"], 1, MAX_USAGE)
    if sequence != adapter["usage_count"] + 1:
        raise Error("Usage sequence must advance exactly once on the bound turn")
    counters = {name: scheduler._bounded(data[name], 0, 10**9) for name in USAGE_FIELDS.split()}
    if (counters["total"] != counters["input"] + counters["output"]
            or counters["cached_input"] > counters["input"] or counters["reasoning"] > counters["output"]):
        raise Error("Inconsistent cumulative usage counters")
    if adapter["last_usage"] and any(
        value < adapter["last_usage"][name] for name, value in counters.items()
    ):
        raise Error("Cumulative usage counters cannot regress")
    adapter["usage_count"], adapter["last_usage"] = sequence, counters


def _stop(definition, node, attempt, adapter, data, time_state):
    result = data["result"]
    reason = data["reason"]
    reaped = data["direct_child_reaped"]
    evidence = scheduler._sha(data["evidence_sha256"])
    if (result not in ("synthetic-empty", "unverified")
            or reason not in ("normal", "cancelled", "deadline", "parent-death", "pre-ack")
            or type(reaped) is not bool):
        raise Error("Malformed fixture shutdown observation")
    if adapter.get("pid_sha256"):
        _ids(data, adapter, "pid_sha256")
    elif data["pid_sha256"] is not None:
        scheduler._sha(data["pid_sha256"])
    if result == "unverified":
        if adapter.get("uncertain_stop"):
            raise Error("Need conclusive external scope evidence after an unverified stop")
        adapter["uncertain_stop"] = True
        adapter["stop_observation"] = {"reason": reason, "evidence_sha256": evidence}
        adapter["direct_child_reaped"] = reaped
        scheduler._move(node, attempt, "unknown")
        return
    if (adapter.get("pid_sha256") or data["pid_sha256"] is not None) and not reaped:
        raise Error("A known fixture child must be reaped in addition to proven synthetic scope emptiness")
    if not adapter.get("pid_sha256") and data["pid_sha256"] is None and reaped:
        raise Error("Cannot attest reaping an unidentified child")
    terminal = adapter.get("terminal", {})
    success = (
        terminal.get("outcome") == "completed" and time_state == "active" and reaped
        and reason == "normal" and not adapter.get("uncertain_stop")
    )
    adapter.update(state="closed", scope_state="synthetic-empty", direct_child_reaped=reaped,
                   stop_observation={"reason": reason, "evidence_sha256": evidence},
                   outcome="synthetic-complete" if success else "stopped-without-result")
    if success:
        attempt["artifact"] = {"id": definition["artifact"], "sha256": terminal["artifact_sha256"]}
    scheduler._move(node, attempt, "returned" if success else "failed")


def event(root, conn, project, graph, node, payload):
    if not isinstance(payload, dict) or payload.get("kind") not in tuple(EVENT_FIELDS):
        raise Error("Select one supported synthetic controller event kind")
    kind = payload["kind"]
    scheduler._shape(payload, COMMON + " kind event_id data signature")
    data = _authenticate("event", payload)
    graph_state, definition, slot, attempt = _graph(conn, graph, node)
    binding = _binding(data, graph, node, definition, slot)
    adapter = required(conn, KIND, _record_key(graph, node, attempt["attempt"]))
    if binding != adapter["binding"]:
        raise Error("Foreign adapter launch, profile, controller or scope ownership")
    scheduler._pin(root, conn, project, graph_state)
    event_id = identifier(data["event_id"])
    signature_digest = digest(data)
    earlier = adapter["events"].get(event_id)
    if earlier:
        if signature_digest != earlier["digest"]:
            raise Error("Controller event ID already exists with different evidence")
        return adapter | {"duplicate": True}
    if adapter["state"] == "closed":
        raise Error("Adapter scope already closed")
    now = _time_state(adapter)
    if kind != "stop" and now != "active":
        raise Error("Physical deadline expired or clock unverified; only conclusive cleanup can reconcile")
    body = data["data"]
    scheduler._shape(body, EVENT_FIELDS[kind])
    if adapter.get("uncertain_stop") and kind != "stop":
        raise Error("Unverified teardown holds ownership until conclusive external stop")
    if kind == "unknown" and adapter["state"] == "awaiting-ack" and slot["state"] == "intent":
        scheduler._move(slot, attempt, "unknown")
    elif kind == "ack" and adapter["state"] == "awaiting-ack":
        adapter.update(state="acknowledged", **{key: scheduler._sha(value) for key, value in body.items()})
        scheduler._move(slot, attempt, "running")
    elif kind == "turn" and adapter["state"] == "acknowledged":
        _ids(body, adapter, "thread_sha256")
        adapter.update(state="turn-active", turn_sha256=scheduler._sha(body["turn_sha256"]))
    elif kind == "usage" and adapter["state"] == "turn-active":
        _ids(body, adapter, "thread_sha256", "turn_sha256")
        _usage(adapter, body)
    elif kind == "terminal" and adapter["state"] == "turn-active":
        _ids(body, adapter, "thread_sha256", "turn_sha256")
        outcome = body["outcome"]
        if outcome == "completed":
            if adapter["last_usage"] is None or body["artifact"] != definition["artifact"]:
                raise Error("Completed terminal needs matching cumulative usage and the declared artifact")
            artifact = scheduler._sha(body["artifact_sha256"])
        elif outcome in ("failed", "cancelled") and body["artifact"] is None and body["artifact_sha256"] is None:
            artifact = None
        else:
            raise Error("Invalid synthetic terminal event")
        adapter.update(state="terminal-observed", terminal={"outcome": outcome, "artifact_sha256": artifact})
    elif kind == "stop":
        _stop(definition, slot, attempt, adapter, body, now)
    else:
        raise Error("Controller event is out of order for this launch")
    adapter["events"][event_id] = {"kind": kind, "digest": signature_digest, "time_state": now}
    put(conn, KIND, attempt["fixture_adapter"], adapter, replace=True)
    put(conn, scheduler.KIND, graph, graph_state, replace=True)
    return adapter


def status(conn, graph, node, number=None):
    _, _, slot, latest = _graph(conn, graph, node)
    attempt = slot["attempts"][scheduler._bounded(number, 1, len(slot["attempts"])) - 1] if number is not None else latest
    record = required(conn, KIND, _record_key(graph, node, attempt["attempt"]))
    return record | {
        "ownership_state": slot["state"] if attempt is latest else attempt["state"],
        "current_attempt": attempt is latest, "physical_deadline_state": _time_state(record),
    }


def reserve(root, conn, project, graph, node, scenario, worker_sha256, isolation_sha256):
    record, definition, slot, attempt = _graph(conn, graph, node)
    scheduler._pin(root, conn, project, record)
    key = attempt.get("fixture_adapter")
    if not key:
        raise Error("Persist the bound adapter manifest before dispatch")
    adapter = required(conn, KIND, key)
    if adapter.get("dispatch") or adapter["events"] or slot["state"] != "intent" or _time_state(adapter) != "active":
        raise Error("A previously claimed or expired intent must not dispatch again")
    adapter["dispatch"] = {
        "scenario": scenario, "state": "reserved-before-spawn", "mode": "fixed-synthetic-stdio",
        "worker_sha256": scheduler._sha(worker_sha256), "isolation_sha256": scheduler._sha(isolation_sha256),
    }
    put(conn, KIND, key, adapter, replace=True)
    return definition, adapter
