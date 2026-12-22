#!/usr/bin/env python3
"""Opt-in offline metadata only. Never sends account, thread or turn requests."""
import argparse
import hashlib
import json
import os
import selectors
import subprocess
import tempfile
import time
from pathlib import Path

from aek import native_fixture

BINARY = Path("/opt/codex/bin/codex")
BIN_SHA256 = "b8c20a7af7f4608bd02dea61981fa42de10e49101ae19bfa9bff1ed6bc400ec0"
SCHEMAS = {
    "ClientRequest.json", "ServerNotification.json", "v1/InitializeParams.json", "v1/InitializeResponse.json",
    "v2/ThreadTokenUsageUpdatedNotification.json", "v2/TurnCompletedNotification.json",
}


def hashes(pipe, deadline):
    pending = bytearray()
    with selectors.DefaultSelector() as ready:
        ready.register(pipe, selectors.EVENT_READ)
        for _ in range(12):
            while b"\n" not in pending:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not ready.select(remaining):
                    raise RuntimeError("Offline metadata frame deadline")
                raw = os.read(pipe.fileno(), 16384)
                if not raw:
                    raise RuntimeError("Pinned binary closed before metadata evidence")
                pending.extend(raw)
                if len(pending) > 262144:
                    raise RuntimeError("Offline metadata frame limit")
            raw, _, pending = pending.partition(b"\n")
            yield json.loads(raw)


def file_digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def send(child, message):
    child.stdin.write(json.dumps(message, separators=(",", ":")).encode() + b"\n")
    child.stdin.flush()


def probe(mode, out):
    if not BINARY.is_file() or file_digest(BINARY) != BIN_SHA256:
        raise RuntimeError("Pinned App Server executable absent or changed")
    worker, net, pid = native_fixture._prereqs()
    entry = Path(__file__).with_name("pinned_metadata_entry.py").resolve()
    with tempfile.TemporaryDirectory(prefix="aek-pinned-metadata-") as scratch:
        root = Path(scratch)
        sample, decoy = root / "fixture", root / "decoy"
        sample.write_bytes(native_fixture.FIXTURE)
        decoy.write_bytes(b"unmounted disposable decoy")
        prefix = native_fixture._command(sample, decoy, worker, "normal", net, pid)
        command = prefix[:prefix.index("/usr/bin/python3")] + [
            "--ro-bind", str(BINARY), "/codex", "--ro-bind", str(entry), "/entry.py",
        ]
        if mode == "schema":
            command += ["--bind", str(out), "/out"]
        command += ["/usr/bin/python3", "-I", "-S", "/entry.py", mode, str(decoy), net, pid]
        child = subprocess.Popen(command, cwd=root, env={"PATH": "/usr/bin:/bin"}, stdout=subprocess.PIPE,
                                 stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        checks, positive = {}, False
        try:
            frames = hashes(child.stdout, time.monotonic() + 12)
            checks = next(frames).get("boundary")
            if (not isinstance(checks, dict) or set(checks) != native_fixture.BOOLEANS
                    or any(value is not True for value in checks.values())):
                raise RuntimeError("No positive filesystem/network/PID isolation proof; no App Server operation used")
            if mode == "schema":
                if child.wait(timeout=20) != 0:
                    raise RuntimeError("Pinned schema generation failed")
                evidence = {name: file_digest(out / name) for name in sorted(SCHEMAS)}
            else:
                send(child, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                    "clientInfo": {"name": "aek-offline-metadata", "version": "1"},
                }})
                response = next(frames)
                result = response.get("result", {})
                positive = (
                    response.get("id") == 1 and isinstance(result, dict) and
                    {"codexHome", "platformFamily", "platformOs", "userAgent"} <= set(result)
                    and result["codexHome"] == "/tmp/codex" and result["platformOs"] == "linux"
                )
                if not positive:
                    raise RuntimeError("Pinned metadata response did not identify the disposable profile")
                send(child, {"jsonrpc": "2.0", "method": "initialized"})
                evidence = {}
        finally:
            clean, forced = native_fixture._stop_child(child)
            child.stdout.close()
        if not clean or forced:
            raise RuntimeError("Did not prove clean direct child exit; no metadata promotion")
        return {
            "mode": mode, "binary_sha256": BIN_SHA256, "boundary": checks, "metadata_handshake": positive,
            "schema_sha256": evidence, "direct_child_reaped": child.returncode is not None,
            "whole_native_scope": "unverified", "native_terminal_usage": "blocked",
            "account_or_model_or_tool_requested": False, "live_runs": 0,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("metadata", "schema"))
    arguments = parser.parse_args()
    # This diagnostic is operator-only: output path is restricted to a temporary directory below.
    if arguments.mode == "schema":
        with tempfile.TemporaryDirectory(prefix="aek-pinned-schema-") as schemas:
            print(json.dumps(probe("schema", Path(schemas)), sort_keys=True))
    else:
        print(json.dumps(probe("metadata", None), sort_keys=True))
