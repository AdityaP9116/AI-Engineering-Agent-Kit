"""Internal lease gate for a future initialize-only native broker.

This module never starts a process, authenticates a host, or settles a scheduler
slot. A trusted supervisor integration must provide the fixed broker and
independent stop classification before this can be enabled outside tests.
"""
from __future__ import annotations

from threading import get_ident

from aek import native_readonly, scheduler
from aek.core import Error, Store, get, put, required
from aek.workspace import digest

KIND = "native-metadata-lease"
SCOPE_KIND = "native-metadata-scope-reservation"
EXECUTABLE_SHA256 = "847939c01c628eaad8a8754ac9eb365c03c55a24d5264a6f2deba8fc67c909b4"
PROFILE_SHA256 = digest({
    "version": "0.114.0", "protocol": ["initialize", "initialized"],
    "transport": "inherited-stdio", "network": "none", "credentials": "absent",
    "mode": "metadata-only", "scope": "retained-exclusive-cgroup-v2",
})
MANIFEST_FIELDS = "executable_sha256 profile_sha256 scope_sha256 broker_sha256 deadline_seconds"
OWNER = "native_metadata_lease"
PENDING = "reserved"
SPENT = "dispatch-spent"
INITIALIZE_SPENT = "initialize-spent"


def _context(root, conn, project, graph, node):
    record, _, slot, attempt = native_readonly._graph(conn, graph, node)
    scheduler._pin(root, conn, project, record)
    if record["state"] != "open":
        raise Error("Native metadata needs an open scheduler graph")
    return record, slot, attempt


def _manifest(value):
    scheduler._shape(value, MANIFEST_FIELDS)
    clean = {name: scheduler._sha(value[name])
             for name in MANIFEST_FIELDS.split() if name != "deadline_seconds"}
    if (clean["executable_sha256"] != EXECUTABLE_SHA256
            or clean["profile_sha256"] != PROFILE_SHA256):
        raise Error("Native metadata executable or isolation profile is not pinned")
    return clean | {"deadline_seconds": scheduler._bounded(value["deadline_seconds"], 1, 30)}


def reserve(root, conn, project, graph, node, intent, manifest):
    """Persist ownership within the caller's write transaction; no dispatch."""
    scheduler._shape(intent, "attempt launch_id worker")
    record, slot, attempt = _context(root, conn, project, graph, node)
    definition, _ = scheduler._at(record, node)
    scheduler._attempt(definition, slot, intent)
    manifest = _manifest(manifest)
    if (slot["state"] != "intent" or attempt.get("deadline_elapsed")
            or attempt.get("fixture_adapter") or attempt.get(OWNER)):
        raise Error("Scheduler intent is not available for an exclusive native lease")
    if get(conn, SCOPE_KIND, manifest["scope_sha256"]):
        raise Error("Native scope already reserved")
    boot, now = native_readonly._clock()
    binding = {
        "graph": graph, "node": node, "project": project,
        "checkout_sha256": digest(str(root.resolve())), "intent": dict(intent),
        "approval_sha256": record["review"]["approval_digest"],
        "source_sha256": digest(record["graph"]["binding"]),
        "manifest": manifest, "boot_sha256": boot,
    }
    key = digest([KIND, binding])
    lease = {
        "id": key, "binding": binding, "state": PENDING, "reserved_ns": now,
        "deadline_ns": now + manifest["deadline_seconds"] * native_readonly.NS_PER_SECOND,
        "evidence_tier": "metadata-reservation-only",
    }
    attempt[OWNER] = key
    put(conn, KIND, key, lease)
    put(conn, SCOPE_KIND, manifest["scope_sha256"], {"lease": key})
    put(conn, scheduler.KIND, graph, record, replace=True)
    return lease


def _load(root, conn, project, key, manifest, expected):
    lease = required(conn, KIND, scheduler._sha(key))
    b = lease["binding"]
    if (lease.get("cleanup_challenge") or lease["state"] != expected or b["project"] != project
            or b["checkout_sha256"] != digest(str(root.resolve())) or b["manifest"] != manifest):
        raise Error("Exact native metadata lease is unavailable or already consumed")
    record, slot, attempt = _context(root, conn, project, b["graph"], b["node"])
    definition, _ = scheduler._at(record, b["node"])
    scheduler._attempt(definition, slot, b["intent"])
    if (attempt.get(OWNER) != key or attempt.get("fixture_adapter")
            or attempt.get("deadline_elapsed")
            or slot["state"] != ("intent" if expected == PENDING else "unknown")
            or record["review"]["approval_digest"] != b["approval_sha256"]
            or digest(record["graph"]["binding"]) != b["source_sha256"]
            or required(conn, SCOPE_KIND, manifest["scope_sha256"]) != {"lease": key}):
        raise Error("Native metadata lease no longer owns this exact scheduler intent")
    boot, now = native_readonly._clock()
    if boot != b["boot_sha256"] or not lease["reserved_ns"] <= now < lease["deadline_ns"]:
        raise Error("Native metadata lease clock or deadline cannot be verified")
    return lease, record, slot, attempt


def _consume(store, root, project, key, manifest, expected, next_state):
    with store.transaction() as conn:
        lease, record, slot, attempt = _load(root, conn, project, key, manifest, expected)
        if expected == PENDING:
            # From this commit onward, launch may have happened. Reopening the
            # Store or missing acknowledgement is never permission to send again.
            scheduler._move(slot, attempt, "unknown")
            put(conn, scheduler.KIND, lease["binding"]["graph"], record, replace=True)
        lease["state"] = next_state
        if expected == PENDING:
            # Do not record an old-clock dispatch witness if the lease changed
            # validity during the transaction, before external action.
            boot, now = native_readonly._clock()
            if (boot != lease["binding"]["boot_sha256"]
                    or not lease["reserved_ns"] <= now < lease["deadline_ns"]):
                raise Error("Dispatch spend missed its original physical gate")
            lease["dispatch_spent_ns"] = now
        put(conn, KIND, key, lease, replace=True)
    with store.transaction(write=False) as conn:
        observed, *_ = _load(root, conn, project, key, manifest, next_state)
        if observed != lease:
            raise Error("Committed native metadata readback changed")
    return observed


def dispatch_once(root, project, key, manifest, launch_metadata_pipe):
    """Consume a committed lease once and call the trusted, internal launch hook.

    The hook receives a second one-use gate. It must call it from this same
    dispatch before sending initialize, after independent scope admission.
    No caller, receipt, or CLI is allowed to compensate or release the slot.
    """
    store = Store(root)
    pinned = _manifest(manifest)
    lease = _consume(store, root, project, key, pinned, PENDING, SPENT)

    caller = get_ident()
    active = True
    initialized = False

    def before_initialize():
        nonlocal initialized
        if not active or get_ident() != caller:
            raise Error("Initialize gate is not active in this dispatch")
        decision = _consume(store, root, project, key, pinned, SPENT, INITIALIZE_SPENT)
        initialized = True
        return decision

    try:
        result = launch_metadata_pipe(lease, before_initialize)
        if not initialized:
            raise Error("The internal initialize gate was not consumed")
        return result
    except Exception:  # noqa: BLE001 - untrusted broker message must not cross this boundary
        raise Error("Native metadata launch or transport uncertain; ownership remains held") from None
    finally:
        active = False
