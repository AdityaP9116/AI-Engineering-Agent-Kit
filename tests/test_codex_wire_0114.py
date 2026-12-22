"""Model-free byte replay at the version-pinned public CLI boundary."""

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_modular_workflow import project
from test_native_readonly import ack, bound, fixture_key, stop
from test_scheduler import event, planned, run

from aek import codex_wire_0114 as wire
from aek.core import Error

__all__ = ("fixture_key", "planned", "project", "run")

GRAPH = "graph"
NODE = "a"
THREAD = "private-fixture-thread"
TURN = "private-fixture-turn"
REQUEST = 19
MARKER = "PRIVATE-WIRE-PAYLOAD-CANARY 🐨"
PINS = Path(__file__).with_name("fixtures") / "codex-wire-0114"


def display(**changes):
    return {"id": TURN, "items": [], "status": "inProgress", "error": None} | changes


def notification(method, **params):
    return {"method": method, "params": {"threadId": THREAD} | params}


def request():
    return {"jsonrpc": "2.0", "id": REQUEST, "method": "turn/start", "params": {
        "threadId": THREAD, "input": [{"type": "text", "text": MARKER}],
        "approvalPolicy": "never", "sandboxPolicy": {"type": "readOnly", "networkAccess": False},
    }}


def start():
    return notification("turn/started", turn=display())


def reply():
    return {"id": REQUEST, "result": {"turn": display()}}


def finish(**changes):
    return notification("turn/completed", turn=display(status="completed") | changes)


def sample_usage(count=100, turn=TURN):
    previous = {"inputTokens": 8, "cachedInputTokens": 0, "outputTokens": 2,
                "reasoningOutputTokens": 0, "totalTokens": 10}
    totals = previous | {"inputTokens": count - 20, "outputTokens": 20, "totalTokens": count}
    return notification("thread/tokenUsage/updated", turnId=turn, tokenUsage={
        "last": previous, "total": totals, "modelContextWindow": None,
    })


def items():
    agent = {"id": "agent-item", "type": "agentMessage", "text": ""}
    command = {"id": "command-item", "type": "commandExecution", "command": "cat fixture.txt",
               "commandActions": [{"type": "read", "command": "cat fixture.txt", "name": "fixture.txt",
                                    "path": "/synthetic/private/path"}],
               "cwd": "/synthetic/private", "status": "inProgress", "processId": None}
    return [
        notification("item/started", turnId=TURN, item=agent),
        notification("item/agentMessage/delta", turnId=TURN, itemId="agent-item", delta=MARKER),
        notification("item/completed", turnId=TURN, item=agent | {"text": MARKER, "phase": "final_answer"}),
        notification("item/started", turnId=TURN, item=command),
        notification("item/completed", turnId=TURN, item=command | {
            "status": "completed", "exitCode": 0, "durationMs": 2, "aggregatedOutput": MARKER,
        }),
    ]


def packet(*rows):
    return b"".join(json.dumps(row, ensure_ascii=False).encode() + b"\n" for row in rows)


def decode(*rows):
    binding = wire.Binding(GRAPH, NODE, 1, "a" * 64, REQUEST, THREAD, TURN)
    raw = packet(*rows)
    return wire.replay([raw[offset:offset+13] for offset in range(0, len(raw), 13)],
                       binding, deadline_ns=2, clock=lambda: 1)


def sha_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(root, owner, *, thread=THREAD, turn=TURN, request_id=REQUEST):
    return [sys.executable, "-m", "aek", "--root", str(root), "native-readonly", "replay-0114",
            GRAPH, NODE, "--attempt", str(owner["attempt"]), "--launch-id", owner["launch_id"],
            "--request-id", str(request_id), "--thread-id", thread, "--turn-id", turn]


def fresh(root, owner, content, *, expected=0, **kw):
    completed = subprocess.run(command(root, owner, **kw), input=content, capture_output=True, timeout=8, check=False)
    assert completed.returncode == expected, completed.stderr.decode()
    return json.loads(completed.stdout) if not expected else completed.stderr.decode()


def test_exact_git_schema_blobs_and_supported_examples():
    pinned = json.loads((PINS / "PINS.json").read_text())
    assert len(pinned) == 11
    for name, pin in pinned.items():
        payload = (PINS / name).read_bytes()
        obj = f"blob {len(payload)}\0".encode() + payload
        assert len(payload) == pin["size"]
        assert hashlib.sha1(obj, usedforsecurity=False).hexdigest() == pin["sha"]
    engine = pytest.importorskip("jsonschema")
    def schema_validate(file, value):
        schema = json.loads((PINS / file).read_text())
        engine.Draft7Validator(schema).validate(value)
    schema_validate("JSONRPCRequest.json", request())
    schema_validate("v2/TurnStartParams.json", request()["params"])
    schema_validate("JSONRPCResponse.json", reply())
    schema_validate("v2/TurnStartResponse.json", reply()["result"])
    schema_validate("JSONRPCNotification.json", start())
    schema_validate("v2/TurnStartedNotification.json", start()["params"])
    schema_validate("v2/TurnCompletedNotification.json", finish()["params"])
    schema_validate("v2/ThreadTokenUsageUpdatedNotification.json", sample_usage()["params"])
    expected = ["ItemStartedNotification", "AgentMessageDeltaNotification", "ItemCompletedNotification",
                "ItemStartedNotification", "ItemCompletedNotification"]
    for file, item in zip(expected, items(), strict=True):
        schema_validate(f"v2/{file}.json", item["params"])


def test_wire_projection_separate_cumulative_usage_and_partial_tool_evidence():
    result = decode(request(), start(), reply(), *items(), sample_usage(), finish(), sample_usage(200))
    assert result["terminal"] == "completed"
    assert result["usage_snapshots_observed"] == 2
    assert result["latest_cumulative_usage"]["total_tokens"] == 200
    assert result["latest_cumulative_usage"]["cached_input_tokens"] == 0
    assert result["latest_cumulative_usage"]["cache_creation_tokens"] is None
    assert result["streamed_item_pairs_observed"] == 2
    assert result["streamed_command_pairs_observed"] == 1
    assert result["native_tool_calls"] is None
    assert result["coverage"] == "transcript-only-partial"
    assert not result["native_runtime_qualified"] and not result["provider_usage_verified"]
    serialized = json.dumps(result, ensure_ascii=False)
    assert all(text not in serialized for text in (MARKER, THREAD, TURN, "agent-item", "cat fixture", "/synthetic"))


def test_empty_terminal_is_not_usage_or_tool_proof():
    result = decode(request(), reply(), start(), finish())
    assert result["latest_cumulative_usage"] is None
    assert result["usage_snapshots_observed"] == 0
    assert result["streamed_item_pairs_observed"] == 0
    assert result["streamed_command_pairs_observed"] == 0
    assert result["native_tool_calls"] is None


@pytest.mark.parametrize(("case", "match"), [
    ("response", "response ID"),
    ("thread", "thread ID"),
    ("turn", "turn ID"),
    ("stale-usage", "turn ID"),
    ("regress", "regressed"),
    ("bad-counter", "Inconsistent"),
    ("impossible-last", "Last usage"),
    ("cache-new-version", "wire fields"),
    ("duplicate-start", "Duplicate turn/started"),
    ("duplicate-terminal", "Terminal needs"),
    ("response-after-terminal", "Terminal needs"),
    ("dangling-item", "Terminal needs"),
    ("inline-item", "inline"),
    ("foreign-delta", "open agent item"),
    ("conflict-text", "conflicts with its deltas"),
    ("conflict-command", "immutable stream identity"),
    ("foreign-tool", "wire fields"),
    ("escalating", "read-only no-network"),
])
def test_reject_wrong_or_unprovable_wire(case, match):
    pre = [request(), reply(), start()]
    middle = []
    end = [finish()]
    if case == "response":
        pre[1]["id"] += 1
    elif case == "thread":
        pre[2]["params"]["threadId"] = "wrong-thread"
    elif case == "turn":
        end[0]["params"]["turn"]["id"] = "wrong-turn"
    elif case == "stale-usage":
        middle = [sample_usage(turn="old-turn")]
    elif case == "regress":
        middle = [sample_usage(200), sample_usage(100)]
    elif case == "bad-counter":
        middle = [sample_usage()]
        middle[0]["params"]["tokenUsage"]["total"]["cachedInputTokens"] = 100
    elif case == "impossible-last":
        middle = [sample_usage()]
        middle[0]["params"]["tokenUsage"]["last"] |= {"inputTokens": 200, "totalTokens": 202}
    elif case == "cache-new-version":
        middle = [sample_usage()]
        middle[0]["params"]["tokenUsage"]["total"]["cacheWriteInputTokens"] = 0
    elif case == "duplicate-start":
        middle = [start()]
    elif case == "duplicate-terminal":
        end.append(finish())
    elif case == "response-after-terminal":
        pre.pop(1)
        end.append(reply())
    elif case == "dangling-item":
        middle = items()[:1]
    elif case == "inline-item":
        middle = items()
        end = [finish(items=[items()[2]["params"]["item"]])]
    elif case == "foreign-delta":
        middle = items()[:2]
        middle[1]["params"]["itemId"] = "wrong-item"
    elif case == "conflict-text":
        middle = items()[:3]
        middle[2]["params"]["item"]["text"] = "different private body"
    elif case == "conflict-command":
        middle = items()[3:]
        middle[1]["params"]["item"]["cwd"] = "/different"
    elif case == "foreign-tool":
        middle = [{"id": 33, "method": "item/tool/call", "params": {}}]
    elif case == "escalating":
        pre[0]["params"]["sandboxPolicy"]["type"] = "dangerFullAccess"
    with pytest.raises(Error, match=match):
        decode(*pre, *middle, *end)


@pytest.mark.parametrize(("body", "match"), [
    (b"", "lacks complete"),
    (b"{}", "Unterminated"),
    (b'{"id":19,"id":18}\n', "duplicate"),
    (b'{"id":NaN}\n', "Malformed"),
    (b'{"id":"\xff"}\n', "Malformed"),
    (b"[]\n", "non-object"),
    (b"x" * (wire.MAX_FRAME + 1), "frame byte limit"),
    (b"x" * (wire.MAX_BYTES + 1), "stream byte limit"),
    (packet(request(), reply(), start(), *[sample_usage()] * wire.MAX_FRAMES, finish()), "frame count"),
])
def test_bounds_and_malformed_bytes(body, match):
    binding = wire.Binding(GRAPH, NODE, 1, "a" * 64, REQUEST, THREAD, TURN)
    with pytest.raises(Error, match=match):
        wire.replay([body], binding, deadline_ns=2, clock=lambda: 1)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux physical-clock fixture ledger")
def test_public_cli_fresh_processes_are_read_only_and_stale_attempt_cannot_replay(run, planned, fixture_key):
    owner, claimed, _ = bound(run)
    state = planned / ".aek/local/state.sqlite3"
    before = sha_file(state)
    trace = packet(request(), reply(), start(), *items(), sample_usage(), finish())
    first = fresh(planned, owner, trace)
    assert first == fresh(planned, owner, trace)
    assert sha_file(state) == before
    bad = fresh(planned, owner, trace, expected=2, request_id=20)
    assert "request ID" in bad and MARKER not in bad
    assert sha_file(state) == before
    stop(run, claimed, reason="pre-ack")
    run("scheduler", "retry", GRAPH, NODE, data=event(owner, "retry-wire"))
    newer, = run("scheduler", "launch", GRAPH)["launched"]
    assert newer["attempt"] == 2
    before = sha_file(state)
    assert "Stale or foreign" in fresh(planned, owner, trace, expected=2)
    assert sha_file(state) == before


@pytest.mark.skipif(sys.platform != "linux", reason="Linux process/physical-clock fixture ledger")
def test_public_cli_holds_stalled_input_to_a_real_deadline(run, planned, fixture_key):
    owner, _, _ = bound(run, seconds=15)
    state = planned / ".aek/local/state.sqlite3"
    before = sha_file(state)
    proc = subprocess.Popen(command(planned, owner), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        proc.stdin.write(packet(request(), reply(), start()))
        proc.stdin.flush()
        began = time.monotonic()
        assert proc.wait(timeout=7) == 2
        assert time.monotonic() - began >= 2
        stdout, stderr = proc.communicate()
        assert stdout == b"" and b"deadline elapsed" in stderr
        assert sha_file(state) == before
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=2)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux physical-clock fixture ledger")
def test_public_cli_cannot_rebind_a_recorded_worker_ack(run, planned, fixture_key):
    owner, claim, _ = bound(run)
    ack(run, claim)
    state = planned / ".aek/local/state.sqlite3"
    before = sha_file(state)
    injected = packet(request(), reply(), start(), finish())
    assert "untouched pre-ACK" in fresh(planned, owner, injected, expected=2)
    assert sha_file(state) == before
