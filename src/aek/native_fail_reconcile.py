"""Internal fail-only settlement prototype. No CLI or production proof source.

The journal still owns host capacity until its independently trusted supervisor
retires the original operation. This only reconciles local scheduler ownership
after a fresh authenticated attestation from that supervisor, never success.
"""
from __future__ import annotations

import secrets

from aek import native_dispatch as dispatch
from aek import native_readonly, native_stop_proof, scheduler
from aek.core import Error, Store, put, required
from aek.workspace import digest

TTL_NS = 8 * native_readonly.NS_PER_SECOND


def _original(root, conn, project, key):
    lease = required(conn, dispatch.KIND, scheduler._sha(key))
    b = lease["binding"]
    if (lease["id"] != key or lease["state"] not in {dispatch.SPENT, dispatch.INITIALIZE_SPENT}
            or b["project"] != project or b["checkout_sha256"] != digest(str(root.resolve()))):
        raise Error("No matching unsettled original native lease")
    record, definition, slot, attempt = native_readonly._graph(conn, b["graph"], b["node"])
    scheduler._attempt(definition, slot, b["intent"])
    if (slot["state"] != "unknown" or attempt.get(dispatch.OWNER) != key
            or attempt.get("fixture_adapter") or record["state"] != "open"
            or b["approval_sha256"] != record["review"]["approval_digest"]
            or b["source_sha256"] != digest(record["graph"]["binding"])
            or required(conn, dispatch.SCOPE_KIND, b["manifest"]["scope_sha256"]) != {"lease": key}):
        raise Error("The original lease no longer owns the exact unsettled scheduler slot")
    scheduler._bounded(lease.get("broker_generation"), 1, 2**63 - 1)
    scheduler._bounded(lease.get("dispatch_spent_ns"), lease["reserved_ns"], lease["deadline_ns"] - 1)
    return lease, record, slot, attempt


def _challenge_active(challenge):
    boot, now = native_readonly._clock()
    return boot == challenge["boot_sha256"] and challenge["created_ns"] <= now < challenge["expires_ns"]


def begin_cleanup(root, project, key):
    """Record a single-use challenge before asking the trusted broker for scope evidence."""
    store = Store(root)
    with store.transaction() as conn:
        lease, *_ = _original(root, conn, project, key)
        old = lease.get("cleanup_challenge")
        if old and _challenge_active(old):
            raise Error("A live original-scope cleanup challenge already exists")
        boot, now = native_readonly._clock()
        challenge = {
            "nonce_sha256": secrets.token_hex(32), "boot_sha256": boot, "created_ns": now,
            "expires_ns": now + TTL_NS, "lease_state": lease["state"],
        }
        lease["cleanup_challenge"] = challenge
        put(conn, dispatch.KIND, key, lease, replace=True)
    return challenge["nonce_sha256"]


def _challenge(lease, nonce):
    challenge = lease.get("cleanup_challenge")
    if (not challenge or challenge["nonce_sha256"] != scheduler._sha(nonce)
            or challenge["lease_state"] != lease["state"] or not _challenge_active(challenge)):
        raise Error("Original-scope cleanup challenge is stale or consumed")
    return challenge


def verify_then_mark_failed(root, project, key, nonce, public_key_der, receipt, signature_hex):
    """Authenticate exact original-boot evidence, then CAS the matching local slot to failed.

    No caller-supplied proof object, result, artifact, provider metadata, or
    stale plan can replace the broker signature. This can never verify a node.
    """
    store = Store(root)
    with store.transaction(write=False) as conn:
        snapshot, *_ = _original(root, conn, project, key)
        _challenge(snapshot, nonce)
    proof = native_stop_proof.verify_lookup(snapshot, nonce, public_key_der, receipt, signature_hex)
    if (proof.generation != snapshot["broker_generation"]
            or proof.populated_ns < snapshot["dispatch_spent_ns"]):
        raise Error("Cleanup evidence did not match original broker generation or dispatch")
    with store.transaction() as conn:
        lease, record, slot, attempt = _original(root, conn, project, key)
        challenge = _challenge(lease, nonce)
        boot, now = native_readonly._clock()
        if (boot != challenge["boot_sha256"] or not challenge["created_ns"] <= now < challenge["expires_ns"]
                or (boot == lease["binding"]["boot_sha256"] and proof.empty_ns > now)):
            raise Error("Signed original-scope drain is not yet observable on this clock")
        if lease != snapshot:
            raise Error("Original native lease changed during cleanup verification")
        lease.pop("cleanup_challenge")
        lease.update(state="failed-reconciled", cleanup={
            "tombstone_sha256": proof.tombstone_sha256, "generation": proof.generation,
            "scope_state": proof.scope_state, "outcome": "failed",
        })
        scheduler._move(slot, attempt, "failed")
        put(conn, dispatch.KIND, key, lease, replace=True)
        put(conn, scheduler.KIND, lease["binding"]["graph"], record, replace=True)
    return lease["cleanup"].copy()
