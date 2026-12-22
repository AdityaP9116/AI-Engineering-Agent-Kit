"""Launch the fixed synthetic stdio fixture; never accept executable or tool paths."""
from __future__ import annotations

import hashlib
import json
import os
import selectors
import signal
import subprocess
import tempfile
from pathlib import Path

from aek import native_readonly
from aek.core import Error, Store
from aek.workspace import digest

SCENARIOS = ("normal", "cancel", "deadline", "parent-death", "pre-ack")
FIXTURE = b"AEK synthetic read-only fixture"
WORKER_SHA256 = "b17c31dc66ae9dfdd49711eb2fef1390e25166820e4a64482f5ad99f577b75bc"
FRAME_LIMIT = 4096
ISOLATION_SHA256 = digest({
    "net": "private-no-uplink", "pid": "private-bwrap", "filesystem": "read-only-usr-fixture-private-tmp",
    "tools": "none", "stdout_frame_limit": FRAME_LIMIT,
})
BOOLEANS = {
    "fixture_readable", "fixture_readonly", "decoy_hidden", "private_home_absent", "network_denied",
    "pid_namespace_private",
}


def _prereqs():
    worker = Path(__file__).with_name("native_fixture_worker.py")
    for part in ("/usr/bin/unshare", "/usr/bin/bwrap", "/usr/bin/python3"):
        if not Path(part).is_file():
            raise Error("Fixed isolated fixture runtime is unavailable; no permissive fallback")
    if hashlib.sha256(worker.read_bytes()).hexdigest() != WORKER_SHA256:
        raise Error("Fixed fixture executable bytes changed")
    try:
        return worker, os.readlink("/proc/self/ns/net"), os.readlink("/proc/self/ns/pid")
    except OSError:
        raise Error("Kernel namespace evidence is unavailable; no fixture launch") from None


def _command(path, decoy, worker, scenario, net, pid):
    return [
        "/usr/bin/unshare", "--user", "--map-root-user", "--net", "--fork", "--kill-child=SIGKILL",
        "/usr/bin/bwrap", "--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts",
        "--die-with-parent", "--new-session", "--clearenv", "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--chdir", "/tmp",
        "--ro-bind", str(worker), "/worker.py", "--ro-bind", str(path), "/fixture.txt",
        "/usr/bin/python3", "-I", "-S", "/worker.py", scenario, str(decoy), net, pid,
    ]


def _unique_object(pairs):
    row = {}
    for key, value in pairs:
        if key in row:
            raise ValueError("Duplicate JSON key")
        row[key] = value
    return row


def _frames(pipe, deadline):
    pending = bytearray()
    with selectors.DefaultSelector() as waiting:
        waiting.register(pipe, selectors.EVENT_READ)
        for _ in range(12):
            while b"\n" not in pending:
                remaining = (deadline - native_readonly.physical_ns()) / native_readonly.NS_PER_SECOND
                if remaining <= 0:
                    raise TimeoutError
                if not waiting.select(min(remaining, 0.2)):
                    continue
                chunk = os.read(pipe.fileno(), FRAME_LIMIT)
                if not chunk:
                    if pending:
                        raise Error("Unterminated synthetic stdio frame")
                    return
                pending.extend(chunk)
                if len(pending) > FRAME_LIMIT:
                    raise Error("Oversized synthetic stdio frame")
            raw, _, rest = pending.partition(b"\n")
            pending = bytearray(rest)
            try:
                frame = json.loads(raw, object_pairs_hook=_unique_object)
            except (ValueError, UnicodeError):
                raise Error("Malformed synthetic stdio frame") from None
            if (not isinstance(frame, dict) or set(frame) != {"jsonrpc", "method", "params"}
                    or frame["jsonrpc"] != "2.0" or not isinstance(frame["params"], dict)):
                raise Error("Unexpected synthetic JSON-RPC envelope")
            yield frame["method"], frame["params"]
        raise Error("Synthetic stdio frame budget reached")


def _receipt(store, root, project, binding, kind, data):
    key = "auto-" + kind + (f"-{data['sequence']}" if kind == "usage" else "")
    fields = binding | {"kind": kind, "event_id": key, "data": data}
    fields["signature"] = native_readonly.fixture_signature("event", fields)
    with store.transaction() as conn:
        return native_readonly.event(root, conn, project, binding["graph"], binding["node"], fields)


def _observe(method, params, binding, pid_sha, sequence):
    thread, turn = "fixture-thread", "fixture-turn"
    t = digest([binding["launch_id"], thread])
    u = digest([binding["launch_id"], turn])
    identities = {"thread_sha256": t, "turn_sha256": u}
    if method == "fixture/ack" and params == {"threadId": thread}:
        return "ack", {"pid_sha256": pid_sha, "thread_sha256": t}
    if method == "fixture/turn" and params == {"threadId": thread, "turnId": turn}:
        return "turn", identities
    if (method == "thread/tokenUsage/updated" and set(params) == {"threadId", "turnId", "counts"}
            and params["threadId"] == thread and params["turnId"] == turn
            and isinstance(params["counts"], dict)
            and set(params["counts"]) == set(native_readonly.USAGE_FIELDS.split())):
        return "usage", identities | {"sequence": sequence} | params["counts"]
    if method == "turn/completed" and params == {"threadId": thread, "turnId": turn, "status": "completed"}:
        return "terminal", identities | {
            "outcome": "completed", "artifact": "fixture-output", "artifact_sha256": hashlib.sha256(FIXTURE).hexdigest(),
        }
    raise Error("Unexpected method or foreign identity in fixed synthetic worker output")


def _stop_child(child):
    if child.stdin:
        try:
            child.stdin.close()
        except BrokenPipeError:
            pass
    try:
        return child.wait(timeout=2) == 0, False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            return False, False
        return False, True


def _readback(store, root, project, binding, expected):
    # A fresh DB connection observes the committed reservation before spawn and
    # again before the first protocol command can be delivered to the child.
    with store.transaction(write=False) as conn:
        graph, node = binding["graph"], binding["node"]
        ledger, _, slot, attempt = native_readonly._graph(conn, graph, node)
        native_readonly.scheduler._pin(root, conn, project, ledger)
        stored = native_readonly.required(conn, native_readonly.KIND, attempt["fixture_adapter"])
        if (slot["state"] != "intent" or stored["binding"] != binding or stored["dispatch"] != expected
                or native_readonly._time_state(stored) != "active"):
            raise Error("Committed exact dispatch reservation is not available")


def _spawn(command, directory):
    return subprocess.Popen(
        command, cwd=directory, env={"PATH": "/usr/bin:/bin"}, stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True,
    )


def rehearse(root, cfg, graph, node, scenario):
    if scenario not in SCENARIOS:
        raise Error("Select an enumerated synthetic fixture scenario")
    worker, net, pid = _prereqs()
    project = cfg["project"]["id"]
    store = Store(root)
    with store.transaction() as conn:
        definition, adapter = native_readonly.reserve(
            root, conn, project, graph, node, scenario, WORKER_SHA256, ISOLATION_SHA256,
        )
        if (definition["artifact"] != "fixture-output"
                or definition["expected_sha256"] != hashlib.sha256(FIXTURE).hexdigest()):
            raise Error("Automatic rehearsal requires the fixed synthetic fixture artifact")
        native_readonly.fixture_signature("preflight", {})
    binding = adapter["binding"]
    _readback(store, root, project, binding, adapter["dispatch"])
    boundary = None
    terminal = False
    error = None
    reason = "normal"
    with tempfile.TemporaryDirectory(prefix="aek-fixed-native-fixture-") as scratch:
        directory = Path(scratch)
        fixture, decoy = directory / "fixture", directory / "decoy"
        fixture.write_bytes(FIXTURE)
        decoy.write_bytes(b"Out-of-scope synthetic decoy")
        command = _command(fixture, decoy, worker, scenario, net, pid)
        try:
            child = _spawn(command, directory)
        except OSError:
            # A spawn failure is never permission to retry this exact owned intent.
            raise Error("Isolated fixture launch failed; ownership remains reserved") from None
        try:
            fields = Path(f"/proc/{child.pid}/stat").read_text(encoding="ascii").rsplit(")", 1)[1].split()
            pid_sha = digest([child.pid, int(fields[19]), binding["scope_sha256"], adapter["boot_sha256"]])
        except (OSError, UnicodeError, IndexError, ValueError):
            _stop_child(child)
            child.stdout.close()
            raise Error("Could not bind the supervisor PID and start identity; ownership remains reserved") from None
        try:
            stream = _frames(child.stdout, adapter["deadline_ns"])
            method, observed = next(stream, (None, {}))
            if (method != "fixture/boundary" or set(observed) != BOOLEANS
                    or any(value is not True for value in observed.values())):
                raise Error("Isolation initialization did not prove all fixed boundaries; no fixture command sent")
            boundary = observed
            _readback(store, root, project, binding, adapter["dispatch"])
            child.stdin.write(b'{"method":"fixture/begin"}\n')
            child.stdin.flush()
            next_usage = 1
            for method, params in stream:
                kind, data = _observe(method, params, binding, pid_sha, next_usage)
                if kind == "usage":
                    next_usage += 1
                _receipt(store, root, project, binding, kind, data)
                if scenario == "cancel" and kind == "ack":
                    reason = "cancelled"
                    break
                if kind == "terminal":
                    terminal = True
                    break
        except TimeoutError:
            reason = "deadline"
        except (Error, OSError) as exc:
            error = str(exc) if isinstance(exc, Error) else "Fixed fixture pipe closed unexpectedly"
            reason = "cancelled"
        finally:
            clean, forced = _stop_child(child)
            child.stdout.close()
        scope = "synthetic-empty" if boundary and clean and not forced else "unverified"
        reaped = child.returncode is not None
        receipt = _receipt(store, root, project, binding, "stop", {
            "pid_sha256": pid_sha, "result": scope, "reason": reason, "direct_child_reaped": reaped,
            "evidence_sha256": digest([binding["scope_sha256"], boundary, clean, forced, reason]),
        })
    if error:
        raise Error(error)
    return {
        "adapter": "fixed-synthetic-stdio", "outcome": receipt.get("outcome", "unverified-ownership-held"),
        "direct_child_reaped": reaped, "scope_state": receipt["scope_state"], "boundary": boundary,
        "synthetic_terminal_observed": terminal, "real_native_execution": False, "production_scope_proof": False,
    }
