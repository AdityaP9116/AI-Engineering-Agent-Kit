"""Internal model-free retry gate after matching local and broker tombstones.

No public entry point or deployment authenticator is provided. Unlike cleanup,
retry insists on the current exact graph/source/approval and normal retry budget.
"""
from __future__ import annotations

from aek import native_dispatch, native_readonly, scheduler
from aek.core import Error, Store, put, required
from aek.native_broker_journal import Journal
from aek.workspace import digest


def _current_failed(root, conn, project, key):
    lease = required(conn, native_dispatch.KIND, scheduler._sha(key))
    b = lease["binding"]
    if (lease["id"] != key or lease["state"] != "failed-reconciled"
            or b["project"] != project or b["checkout_sha256"] != digest(str(root.resolve()))):
        raise Error("Retry needs an exact reconciled local native lease")
    record, definition, slot, attempt = native_readonly._graph(conn, b["graph"], b["node"])
    scheduler._pin(root, conn, project, record)
    scheduler._attempt(definition, slot, b["intent"])
    if (slot["state"] != "failed" or attempt.get(native_dispatch.OWNER) != key
            or len(slot["attempts"]) > definition["retries"] or lease.get("retry_admitted")
            or record["state"] != "open" or attempt.get("artifact")
            or record["review"]["approval_digest"] != b["approval_sha256"]
            or digest(record["graph"]["binding"]) != b["source_sha256"]
            or lease["cleanup"]["outcome"] != "failed"
            or lease["cleanup"]["scope_state"] != "original-retained-scope-empty"
            or lease["cleanup"]["generation"] != lease["broker_generation"]):
        raise Error("Retry is outside exact failed ownership or remaining retry budget")
    return lease, record, slot


def allow_next(root, project, key, broker):
    """Authorize only the next normal scheduler intent, never dispatch or reuse the old lease."""
    if not isinstance(broker, Journal):
        raise Error("A qualified supervisor journal reader is required")
    store = Store(root)
    with store.transaction(write=False) as conn:
        before, *_ = _current_failed(root, conn, project, key)
    broker.assert_retired(before, before["broker_generation"], before["cleanup"]["tombstone_sha256"])
    with store.transaction() as conn:
        lease, record, slot = _current_failed(root, conn, project, key)
        if lease != before:
            raise Error("Original failed lease changed during retry admission")
        broker.assert_retired(lease, lease["broker_generation"], lease["cleanup"]["tombstone_sha256"])
        lease["retry_admitted"] = True
        slot["native_retry_required"] = True
        slot["state"] = "pending"
        put(conn, native_dispatch.KIND, key, lease, replace=True)
        put(conn, scheduler.KIND, lease["binding"]["graph"], record, replace=True)
    return {"next_attempt_only": True, "node": lease["binding"]["node"]}
