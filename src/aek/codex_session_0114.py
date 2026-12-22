"""Offline Codex 0.114.0 initialize/thread identity correlation.

Interprets a bounded, directed synthetic trace, not native transport, policy
enforcement, credits, thread capability, or outcome authority. No I/O, process
launch, workflow mutation, prompt, turn, or artifact action is available here.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from aek import codex_wire_0114 as wire
from aek import scheduler
from aek.core import Error
from aek.workspace import digest

TOK = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,99}")
VERSION_FENCE = re.compile(r"/0[.]114[.]0(?:[ /;()]|$)")
THREAD_BASE = ("cliVersion", "createdAt", "cwd", "ephemeral", "id", "modelProvider",
               "preview", "source", "status", "turns", "updatedAt", "path")
THREAD_OPTIONAL = ("agentNickname", "agentRole", "gitInfo", "name")


@dataclass(frozen=True)
class Expectation:
    launch_sha256: str
    channel_sha256: str
    init_id: int
    thread_request_id: int
    cwd: str
    provider_label: str
    model_label: str

    def __post_init__(self):
        for value in (self.launch_sha256, self.channel_sha256):
            scheduler._sha(value)
        for value in (self.init_id, self.thread_request_id):
            scheduler._bounded(value, 0, 2**53 - 1)
        if self.init_id == self.thread_request_id:
            raise Error("Offline session needs distinct client request IDs")
        if (type(self.cwd) is not str or not 1 < len(self.cwd) <= 512
                or not self.cwd.startswith("/") or self.cwd.startswith("//")
                or str(PurePosixPath(self.cwd)) != self.cwd
                or ".." in PurePosixPath(self.cwd).parts or any(ord(c) < 32 for c in self.cwd)):
            raise Error("Expected a bounded canonical absolute fixture path")
        if any(type(x) is not str or not TOK.fullmatch(x) for x in (self.provider_label, self.model_label)):
            raise Error("Expected bounded fixture provider and model labels")


def _frame(raw):
    if (type(raw) is not bytes or not 1 <= len(raw) <= wire.MAX_FRAME
            or not raw.endswith(b"\n") or raw.count(b"\n") != 1):
        raise Error("Expected exactly one bounded directed JSONL frame")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=wire._unique,
                           parse_constant=wire._reject_constant)
    except (ValueError, RecursionError):
        raise Error("Malformed or duplicate offline session field") from None
    if type(value) is not dict:
        raise Error("Expected a session envelope object")
    if "jsonrpc" in value and value.pop("jsonrpc") != "2.0":
        raise Error("Unsupported offline session envelope version")
    return value


def _thread(raw, expect):
    row = wire._fields(raw, THREAD_BASE, THREAD_OPTIONAL)
    if (row["ephemeral"] is not True or row["path"] is not None or row["turns"] != []
            or row["cwd"] != expect.cwd or row["modelProvider"] != expect.provider_label
            or row["cliVersion"] != wire.VERSION or row["preview"] != ""
            or row["source"] != "unknown"
            or any(row.get(field) is not None for field in THREAD_OPTIONAL)):
        raise Error("Thread was not a new empty ephemeral fixture in the expected session")
    created = scheduler._bounded(row["createdAt"], 0, 2**53 - 1)
    scheduler._bounded(row["updatedAt"], created, 2**53 - 1)
    # This deliberately narrow profile excludes active or waiting session bundles.
    if row["status"] not in ({"type": "idle"}, {"type": "notLoaded"}):
        raise Error("Unexpected initial fixture thread status")
    return wire._wire_id(row["id"])


def correlate(trace, expect):
    """Accept exactly six source-labeled synthetic frames; award no runtime evidence."""
    if type(trace) not in (list, tuple) or len(trace) != 6:
        raise Error("Expected exactly one complete offline session exchange and no trailing message")
    order = ("tx", "rx", "tx", "tx", "rx", "rx")
    msgs = []
    for stamped, src in zip(trace, order, strict=True):
        if type(stamped) not in (list, tuple) or len(stamped) != 2 or stamped[0] != src:
            raise Error("Offline session frame has the wrong transport direction")
        msgs.append(_frame(stamped[1]))
    init, initialized_reply, ack, start, a, b = msgs
    start_id = expect.thread_request_id
    if (wire._fields(init, ("method","id","params"))["method"] != "initialize"
            or wire._fields(ack, ("method",))["method"] != "initialized"):
        raise Error("Invalid offline session initialize sequence")
    wire._match(init["id"], expect.init_id, "initialize request")
    client = wire._fields(wire._fields(init["params"], ("clientInfo",))["clientInfo"],
                          ("name","version"))
    if client["name"] != "aek_fixed_probe" or client["version"] != "0.1.0":
        raise Error("Unexpected offline session client identifier")
    wire._fields(initialized_reply, ("id","result"))
    wire._match(initialized_reply["id"], expect.init_id, "initialize reply")
    version = wire._fields(initialized_reply["result"], ("userAgent",))["userAgent"]
    if type(version) is not str or len(version)>512 or not VERSION_FENCE.search(version):
        raise Error("Offline initialize reply did not declare the pinned Codex version")
    if wire._fields(start, ("method","id","params"))["method"] != "thread/start":
        raise Error("Only a declarative thread start is supported in the offline session fixture")
    wire._match(start["id"], start_id, "thread request")
    expected_params = {"cwd": expect.cwd, "approvalPolicy": "never", "sandbox": "read-only",
                       "ephemeral": True, "modelProvider": expect.provider_label, "model": expect.model_label}
    if start["params"] != expected_params or start["params"].get("ephemeral") is not True:
        raise Error("Unexpected offline thread-start request parameters")
    reply, note = (a, b) if "id" in a else (b, a)
    wire._fields(reply, ("id","result"))
    wire._match(reply["id"], start_id, "thread reply")
    result = wire._fields(reply["result"], ("approvalPolicy","cwd","model","modelProvider","sandbox","thread"),
                          ("reasoningEffort","serviceTier"))
    if (result["approvalPolicy"] != "never" or result["cwd"] != expect.cwd
            or result["model"] != expect.model_label or result["modelProvider"] != expect.provider_label
            or result.get("serviceTier") is not None or result.get("reasoningEffort") is not None):
        raise Error("Offline returned thread policy or declared labels do not match")
    sandbox = result["sandbox"]
    expected_access = {"type": "restricted", "includePlatformDefaults": False, "readableRoots": [expect.cwd]}
    wire._fields(sandbox, ("type","access","networkAccess"))
    if (sandbox["type"] != "readOnly" or sandbox["networkAccess"] is not False
            or sandbox["access"] != expected_access or sandbox["access"]["includePlatformDefaults"] is not False):
        raise Error("Offline response did not declare the closed read-only profile")
    observed = _thread(result["thread"], expect)
    wire._fields(note, ("method","params"))
    if note["method"] != "thread/started":
        raise Error("Expected exactly one independent thread-start notification")
    notified = wire._fields(note["params"], ("thread",))["thread"]
    confirmation = _thread(notified, expect)
    wire._match(confirmation, observed, "server-returned thread")
    if any(notified[field] != result["thread"][field] for field in THREAD_BASE):
        raise Error("Reply and notification fixture metadata do not agree")
    return {
        "source": "synthetic-directed-session-replay", "codex_version": wire.VERSION,
        "session_sha256": digest(["aek-wire-session-v1", expect.launch_sha256, expect.channel_sha256, observed]),
        "native_execution": False, "policy_enforcement": "not-proved",
        "included_route": "not-proved", "turn_or_artifact": False,
    }
