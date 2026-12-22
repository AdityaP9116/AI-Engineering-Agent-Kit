"""Verify a fresh, fail-only lookup from an independent metadata supervisor.

This validator cannot apply a stop, release a slot, or qualify a host. The
supervisor identity, external journal, retained scope, and capability to get
a fresh signed lookup must be qualified before this is used by AEK.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from aek import scheduler
from aek.core import Error
from aek.workspace import digest

DOMAIN = b"aek:codex-native-metadata-cleanup-lookup:v1\0"
KEY_PREFIX = bytes.fromhex("302a300506032b6570032100")
SIGNATURE = re.compile(r"[0-9a-f]{128}")
FIELDS = (
    "challenge_sha256 kind lease_id launch_id attempt broker_sha256 "
    "scope_sha256 boot_sha256 generation populated_ns admissions_closed_ns empty_ns "
    "known_workers_exited"
)
OPENSSL = Path("/usr/bin/openssl")
MAX_TIMESTAMP_NS = 2**63 - 1


@dataclass(frozen=True)
class FailureOnlyProof:
    """Authenticated result from the specified challenge; never a successful completion."""

    tombstone_sha256: str
    generation: int
    populated_ns: int
    empty_ns: int
    outcome: str = "failed"
    scope_state: str = "original-retained-scope-empty"


def _assert_host_verifier():
    stat = OPENSSL.stat()
    if os.name != "posix" or not OPENSSL.is_file() or stat.st_uid != 0 or stat.st_mode & 0o022:
        raise Error("Trusted host ED25519 verifier unavailable")


def _verify(key, signature, message):
    try:
        _assert_host_verifier()
        with tempfile.TemporaryDirectory(prefix="aek-broker-proof-") as raw:
            path = Path(raw)
            for name, part in (("subject.der", key), ("signature", signature), ("message", message)):
                (path / name).write_bytes(part)
            proc = subprocess.run(
                [str(OPENSSL), "pkeyutl", "-verify", "-pubin", "-keyform", "DER",
                 "-inkey", "subject.der", "-rawin", "-in", "message", "-sigfile", "signature"],
                cwd=path, env={"PATH": "/usr/bin:/bin", "LANG": "C", "OPENSSL_CONF": "/dev/null"},
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=2, check=False,
            )
    except (OSError, subprocess.SubprocessError):
        raise Error("Trusted host ED25519 verifier unavailable") from None
    if proc.returncode:
        raise Error("Native broker cleanup lookup signature did not verify")


def verify_lookup(lease, challenge_sha256, public_key_der, receipt, signature_hex):
    """Validate prior original-boot proof from a broker that signed this fresh lookup.

    The caller must supply its own fresh, nonreused challenge. This validates
    against the original lease, not the current scheduler clock, graph plan or
    machine boot. A future transaction must still verify original slot ownership.
    """
    if type(receipt) is not dict:
        raise Error("Native broker cleanup evidence must be a flat object")
    receipt = receipt.copy()
    scheduler._shape(receipt, FIELDS)
    if any(type(value) not in (str, int, bool) for value in receipt.values()):
        raise Error("Native broker cleanup evidence must contain only plain scalar values")
    scheduler._sha(challenge_sha256)
    if receipt["challenge_sha256"] != challenge_sha256:
        raise Error("Native broker lookup did not answer the current challenge")
    if receipt["kind"] != "original-retained-scope-empty" or receipt["known_workers_exited"] is not True:
        raise Error("Native broker must prove original retained scope emptiness and worker exit")
    binding = lease["binding"]
    manifest = binding["manifest"]
    if (type(public_key_der) is not bytes or len(public_key_der) != len(KEY_PREFIX) + 32
            or not public_key_der.startswith(KEY_PREFIX)
            or hashlib.sha256(public_key_der).hexdigest() != manifest["broker_sha256"]
            or not isinstance(signature_hex, str) or not SIGNATURE.fullmatch(signature_hex)):
        raise Error("Native broker verification key or signature is not bound to the original lease")
    intent = binding["intent"]
    identity = {
        "lease_id": lease["id"], "launch_id": intent["launch_id"],
        "attempt": intent["attempt"], "broker_sha256": manifest["broker_sha256"],
        "scope_sha256": manifest["scope_sha256"], "boot_sha256": binding["boot_sha256"],
    }
    scheduler._bounded(receipt["attempt"], 1, scheduler.MAX_RETRIES + 1)
    if any(receipt[name] != val for name, val in identity.items()):
        raise Error("Native broker cleanup is foreign to the original lease")
    generation = scheduler._bounded(receipt["generation"], 1, MAX_TIMESTAMP_NS)
    populated, closed, empty = (
        scheduler._bounded(receipt[field], 0, MAX_TIMESTAMP_NS)
        for field in ("populated_ns", "admissions_closed_ns", "empty_ns")
    )
    if not lease["reserved_ns"] <= populated <= closed < empty:
        raise Error("Native broker cleanup lacks ordered original-scope evidence")
    message = DOMAIN + json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode("ascii")
    _verify(public_key_der, bytes.fromhex(signature_hex), message)
    # Challenge is not part of the underlying immutable tombstone identity.
    return FailureOnlyProof(digest({k: v for k, v in receipt.items() if k != "challenge_sha256"}),
                            generation, populated, empty)
