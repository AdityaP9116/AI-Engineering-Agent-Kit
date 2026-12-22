"""Offline adapter for a deliberately closed Codex 0.114.0 JSONL transcript subset."""

from __future__ import annotations

import hashlib
import json
import os
import re
import select
from dataclasses import dataclass

from aek import native_readonly, scheduler
from aek.core import Error, Store, get, identifier
from aek.workspace import digest

VERSION = "0.114.0"
MAX_FRAME = 65536
MAX_BYTES = 1048576
MAX_FRAMES = 256
MAX_ITEMS = 64
MAX_VALUE = 10**12
REPLAY_NS = 3_000_000_000
WIRE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
METRICS = {
    "inputTokens": "input_tokens", "cachedInputTokens": "cached_input_tokens", "outputTokens": "output_tokens",
    "reasoningOutputTokens": "reasoning_tokens", "totalTokens": "total_tokens",
}


@dataclass(frozen=True)
class Binding:
    graph: str
    node: str
    attempt: int
    launch_id: str
    request_id: int
    thread_id: str
    turn_id: str

    def __post_init__(self):
        identifier(self.graph)
        identifier(self.node)
        scheduler._bounded(self.attempt, 1, 3)
        scheduler._sha(self.launch_id)
        scheduler._bounded(self.request_id, 0, 2**53 - 1)
        _wire_id(self.thread_id)
        _wire_id(self.turn_id)


def _wire_id(value):
    if not isinstance(value, str) or not WIRE_ID.fullmatch(value):
        raise Error("Invalid bounded wire identity")
    return value


def _fields(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() <= set(required).union(optional):
        raise Error("Unsupported Codex 0.114.0 wire fields")
    return obj


def _text(value, *, nullable=False):
    if value is None and nullable:
        return value
    if not isinstance(value, str):
        raise Error("Invalid text field in Codex 0.114.0 wire subset")
    try:
        return value.encode("utf-8")
    except UnicodeError:
        raise Error("Invalid text encoding in Codex 0.114.0 frame") from None


def _unique(pairs):
    row = {}
    for name, value in pairs:
        if name in row:
            raise ValueError("duplicate key")
        row[name] = value
    return row


def _reject_constant(_):
    raise ValueError("nonstandard constant")


def _deadline(clock, end):
    if clock() >= end:
        raise Error("Codex 0.114.0 replay deadline elapsed")


def _stdin_chunks(fd, end, clock):
    while True:
        _deadline(clock, end)
        seconds = (end - clock()) / 1_000_000_000
        if seconds <= 0 or not select.select([fd], [], [], seconds)[0]:
            raise Error("Codex 0.114.0 replay deadline elapsed")
        block = os.read(fd, 8192)
        if not block:
            return
        yield block


def _frames(chunks, end, clock):
    pending = bytearray()
    size = count = 0
    for block in chunks:
        _deadline(clock, end)
        if not isinstance(block, bytes):
            raise Error("Wire replay requires byte chunks")
        size += len(block)
        if size > MAX_BYTES:
            raise Error("Codex 0.114.0 stream byte limit exceeded")
        pending.extend(block)
        while (cut := pending.find(b"\n")) >= 0:
            _deadline(clock, end)
            if cut > MAX_FRAME:
                raise Error("Codex 0.114.0 frame byte limit exceeded")
            raw = bytes(pending[:cut])
            del pending[:cut + 1]
            count += 1
            if count > MAX_FRAMES:
                raise Error("Codex 0.114.0 frame count exceeded")
            try:
                payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_reject_constant)
            except (ValueError, RecursionError):
                raise Error("Malformed UTF-8 JSONL or duplicate wire field") from None
            if not isinstance(payload, dict):
                raise Error("JSON-RPC batches and non-object frames are outside this profile")
            if "jsonrpc" in payload and payload.pop("jsonrpc") != "2.0":
                raise Error("Unsupported JSON-RPC envelope version")
            yield payload
        if len(pending) > MAX_FRAME:
            raise Error("Codex 0.114.0 frame byte limit exceeded")
    _deadline(clock, end)
    if pending:
        raise Error("Unterminated Codex 0.114.0 JSONL frame")


def _match(value, expected, label):
    if type(value) is not type(expected) or value != expected:
        raise Error(f"Foreign or stale {label} in Codex 0.114.0 replay")


def _inputs(parts):
    if not isinstance(parts, list) or len(parts) > 16:
        raise Error("Only the bounded text input profile is supported")
    for part in parts:
        _fields(part, ("type", "text"), ("text_elements",))
        if part["type"] != "text" or part.get("text_elements", []) != []:
            raise Error("Only the bounded text input profile is supported")
        _text(part["text"])


def _request(row, binding):
    _fields(row, ("id", "method", "params"))
    _match(row["id"], binding.request_id, "request ID")
    if row["method"] != "turn/start":
        raise Error("Replay must begin with the correlated turn/start request")
    body = _fields(row["params"], ("threadId", "input"), ("approvalPolicy", "sandboxPolicy"))
    _match(body["threadId"], binding.thread_id, "thread ID")
    _inputs(body["input"])
    policy = body.get("sandboxPolicy")
    if "approvalPolicy" in body and body["approvalPolicy"] != "never":
        raise Error("Only a non-escalating request declaration is supported")
    if "sandboxPolicy" in body:
        _fields(policy, ("type",), ("networkAccess",))
        if policy["type"] != "readOnly" or policy.get("networkAccess", False) is not False:
            raise Error("Only a read-only no-network request declaration is supported")


def _turn(obj, binding, *, terminal):
    _fields(obj, ("id", "items", "status"), ("error",))
    _match(obj["id"], binding.turn_id, "turn ID")
    status = obj["status"]
    if status not in (("completed", "interrupted", "failed") if terminal else ("inProgress",)):
        raise Error("Invalid start or terminal turn status")
    if obj["items"] != []:
        raise Error("Codex 0.114.0 start and terminal must not carry inline items")
    failure = obj.get("error")
    if failure is not None:
        if status != "failed":
            raise Error("Error fields are allowed only on a failed turn")
        _fields(failure, ("message",), ("additionalDetails", "codexErrorInfo"))
        _text(failure["message"])
        _text(failure.get("additionalDetails"), nullable=True)
        code = failure.get("codexErrorInfo")
        # Structured transport errors are deliberately outside this first profile.
        if code is not None and code not in (
            "contextWindowExceeded", "usageLimitExceeded", "serverOverloaded", "internalServerError",
            "unauthorized", "badRequest", "threadRollbackFailed", "sandboxError", "other",
        ):
            raise Error("Unsupported error code in the bounded replay profile")
    return status


def _breakdown(row):
    _fields(row, METRICS)
    values = {name: scheduler._bounded(row[name], 0, MAX_VALUE) for name in METRICS}
    if (values["inputTokens"] + values["outputTokens"] != values["totalTokens"]
            or values["cachedInputTokens"] > values["inputTokens"]
            or values["reasoningOutputTokens"] > values["outputTokens"]):
        raise Error("Inconsistent Codex 0.114.0 usage counters")
    return values


def _usage(body, previous):
    usage = _fields(body, ("total", "last"), ("modelContextWindow",))
    total, last = _breakdown(usage["total"]), _breakdown(usage["last"])
    if any(last[name] > total[name] for name in total):
        raise Error("Last usage exceeds its cumulative snapshot")
    current = {name: total[key] for key, name in METRICS.items()}
    if previous and any(current[name] < previous[name] for name in current):
        raise Error("Cumulative Codex 0.114.0 counters regressed")
    value = usage.get("modelContextWindow")
    current["context_window_tokens"] = None if value is None else scheduler._bounded(value, 0, MAX_VALUE)
    current["cache_creation_tokens"] = None
    return current


def _actions(value):
    if not isinstance(value, list) or len(value) > 32:
        raise Error("Invalid bounded command action array")
    for row in value:
        if not isinstance(row, dict):
            raise Error("Invalid command action")
        kind = row.get("type")
        if kind == "read":
            _fields(row, ("type", "command", "name", "path"))
            _text(row["name"])
            _text(row["path"])
        elif kind in ("listFiles", "search", "unknown"):
            extra = {"listFiles": ("path",), "search": ("path", "query"), "unknown": ()}[kind]
            _fields(row, ("type", "command"), extra)
            for name in extra:
                _text(row.get(name), nullable=True)
        else:
            raise Error("Unsupported command action")
        _text(row["command"])


def _item(obj, *, complete):
    if not isinstance(obj, dict):
        raise Error("Invalid Codex 0.114.0 streamed item")
    key = _wire_id(obj.get("id"))
    kind = obj.get("type")
    text = fixed = None
    if kind == "agentMessage":
        _fields(obj, ("type", "id", "text"), ("phase",))
        if obj.get("phase") not in (None, "commentary", "final_answer"):
            raise Error("Invalid agent message phase")
        text = _text(obj["text"])
    elif kind == "userMessage":
        _fields(obj, ("type", "id", "content"))
        _inputs(obj["content"])
        fixed = digest(obj["content"])
    elif kind == "reasoning":
        _fields(obj, ("type", "id"), ("content", "summary"))
        for name in ("content", "summary"):
            parts = obj.get(name, [])
            if not isinstance(parts, list) or len(parts) > 64:
                raise Error("Invalid bounded reasoning item")
            for part in parts:
                _text(part)
    elif kind == "commandExecution":
        _fields(obj, ("type", "id", "command", "cwd", "status", "commandActions"),
                ("processId", "aggregatedOutput", "exitCode", "durationMs"))
        _text(obj["command"])
        _text(obj["cwd"])
        _text(obj.get("aggregatedOutput"), nullable=True)
        _text(obj.get("processId"), nullable=True)
        _actions(obj["commandActions"])
        fixed = digest([obj["command"], obj["cwd"], obj["commandActions"]])
        if obj["status"] not in (("completed", "failed", "declined") if complete else ("inProgress",)):
            raise Error("Command lifecycle does not match the streamed item event")
        if obj.get("durationMs") is not None:
            scheduler._bounded(obj["durationMs"], 0, MAX_VALUE)
        if obj.get("exitCode") is not None:
            scheduler._bounded(obj["exitCode"], -(2**31), 2**31 - 1)
    else:
        raise Error("Unsupported streamed item type in the pinned profile")
    return key, kind, text, fixed


def replay(chunks, binding, *, deadline_ns, clock):
    """Consume injected bytes only; return a projection after complete conformance."""
    requested = acknowledged = started = False
    terminal = latest = None
    latest_count = 0
    opened = {}
    completed = set()
    counts = {"agentMessage": 0, "userMessage": 0, "reasoning": 0, "commandExecution": 0}
    for row in _frames(chunks, deadline_ns, clock):
        if not requested:
            _request(row, binding)
            requested = True
            continue
        if "id" in row:
            _fields(row, ("id", "result"))
            _match(row["id"], binding.request_id, "response ID")
            if acknowledged:
                raise Error("Duplicate correlated start reply")
            _turn(_fields(row["result"], ("turn",))["turn"], binding, terminal=False)
            acknowledged = True
            continue
        _fields(row, ("method", "params"))
        method = row["method"]
        if method in ("turn/started", "turn/completed"):
            params = _fields(row["params"], ("threadId", "turn"))
            _match(params["threadId"], binding.thread_id, "thread ID")
            if method == "turn/started":
                if started:
                    raise Error("Duplicate turn/started notification")
                _turn(params["turn"], binding, terminal=False)
                started = True
            else:
                if not acknowledged or not started or terminal is not None or opened:
                    raise Error("Terminal needs one prior start and all streamed items matched")
                terminal = _turn(params["turn"], binding, terminal=True)
            continue
        if not (acknowledged and started):
            raise Error("Streamed evidence needs the start notification and its matching reply")
        details = {
            "thread/tokenUsage/updated": ("tokenUsage",), "item/started": ("item",), "item/completed": ("item",),
            "item/agentMessage/delta": ("itemId", "delta"),
        }
        if not isinstance(method, str) or method not in details:
            raise Error("Unexpected Codex 0.114.0 notification for the bounded profile")
        params = _fields(row["params"], ("threadId", "turnId", *details[method]))
        _match(params["threadId"], binding.thread_id, "thread ID")
        _match(params["turnId"], binding.turn_id, "turn ID")
        if method == "thread/tokenUsage/updated":
            latest = _usage(params["tokenUsage"], latest)
            latest_count += 1
            continue
        if terminal is not None:
            raise Error("Streamed items cannot follow a terminal notification")
        if method == "item/agentMessage/delta":
            state = opened.get(_wire_id(params["itemId"]))
            if not state or state["kind"] != "agentMessage":
                raise Error("Message delta is not bound to an open agent item")
            state["body"].update(_text(params["delta"]))
            state["delta"] = True
            continue
        finish = method == "item/completed"
        key, kind, text, stable = _item(params["item"], complete=finish)
        if finish:
            state = opened.pop(key, None)
            if not state or state["kind"] != kind or state["fixed"] != stable:
                raise Error("Completed item lacks matching immutable stream identity")
            if state["delta"] and state["body"].digest() != hashlib.sha256(text).digest():
                raise Error("Completed message conflicts with its deltas")
            completed.add(key)
            counts[kind] += 1
        else:
            if key in opened or key in completed or len(opened) + len(completed) >= MAX_ITEMS:
                raise Error("Duplicate or excessive streamed item identity")
            opened[key] = {"kind": kind, "fixed": stable, "body": hashlib.sha256(text or b""), "delta": False}
    if not (requested and acknowledged and started and terminal is not None) or opened:
        raise Error("Replay lacks complete correlated request, start, item or terminal evidence")
    _deadline(clock, deadline_ns)
    return {
        "codex_version": VERSION, "evidence_source": "injected-model-free-wire",
        "wire_identity_source": "caller-supplied-fixture-expectations",
        "recorded_worker_session_verified": False,
        "lease_binding_sha256": digest([binding.graph, binding.node, binding.attempt, binding.launch_id]),
        "wire_binding_sha256": digest([binding.launch_id, binding.request_id, binding.thread_id, binding.turn_id]),
        "terminal": terminal, "streamed_item_pairs_observed": len(completed),
        "streamed_command_pairs_observed": counts["commandExecution"], "coverage": "transcript-only-partial",
        "usage_snapshots_observed": latest_count, "latest_cumulative_usage": latest,
        "native_tool_calls": None, "native_runtime_qualified": False, "provider_usage_verified": False,
        "production_scope_qualified": False, "production_launch_enabled": False,
    }


def _claim(root, project, binding):
    with Store(root).transaction(write=False) as conn:
        conn.execute("PRAGMA query_only=ON")
        graph, definition, slot, attempt = native_readonly._graph(conn, binding.graph, binding.node)
        scheduler._pin(root, conn, project, graph)
        scheduler._attempt(definition, slot, {
            "attempt": binding.attempt, "launch_id": binding.launch_id, "worker": definition["worker"],
        })
        claim = get(conn, native_readonly.KIND, attempt["fixture_adapter"]) if attempt.get("fixture_adapter") else None
        expected = {"graph": binding.graph, "node": binding.node, "attempt": binding.attempt,
                    "launch_id": binding.launch_id, "worker": definition["worker"],
                    "profile_sha256": native_readonly.PROFILE_SHA256}
        if (not claim or any(claim.get("binding", {}).get(key) != value for key, value in expected.items())
                or slot["state"] != "intent" or claim.get("state") != "awaiting-ack"
                or claim.get("events") or claim.get("dispatch")
                or claim.get("boot_sha256") != native_readonly._boot_sha256()
                or native_readonly._time_state(claim) != "active"):
            raise Error("Replay requires a current, untouched pre-ACK synthetic ledger claim")
        return claim


def cli_replay(root, cfg, args, fd):
    binding = Binding(args.graph, args.node, args.attempt, args.launch_id, args.request_id, args.thread_id, args.turn_id)
    project = cfg["project"]["id"]
    claim = _claim(root, project, binding)
    clock = native_readonly.physical_ns
    end = min(claim["deadline_ns"], clock() + REPLAY_NS)
    result = replay(_stdin_chunks(fd, end, clock), binding, deadline_ns=end, clock=clock)
    if _claim(root, project, binding) != claim:
        raise Error("Synthetic ledger claim changed during replay")
    _deadline(clock, end)
    return result
