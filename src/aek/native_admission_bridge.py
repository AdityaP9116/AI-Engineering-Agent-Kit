"""Model-free composition of the project lease and external broker journal.

No launch backend or CLI is wired. A deployment still needs a qualified broker
on separate durable storage with epoch/rollback protection and a retained-scope
observer. The supplied internal hooks are not provider requests.
"""
from __future__ import annotations

from aek import native_dispatch, scheduler
from aek.core import Error, Store, put


def dispatch_metadata(root, project, lease_id, manifest, broker, slot, open_metadata_transport):
    """Spend both journals before the mock/qualified metadata transport can act.

    The two commits are deliberately not treated as an atomic transaction:
    partial commitment leaves ownership held, never grants another side effect.
    """
    pinned = native_dispatch._manifest(manifest)
    store = Store(root)
    with store.transaction(write=False) as conn:
        original, graph, *_ = native_dispatch._load(
            root, conn, project, lease_id, pinned, native_dispatch.PENDING,
        )
        definition, _ = scheduler._at(graph, original["binding"]["node"])
        allowed = ("lead",) if definition["role"] == "lead" else ("specialist-a", "specialist-b")
        if slot not in allowed:
            raise Error("Supervisor slot does not match the exact scheduler role")
    try:
        generation = broker.reserve(original, slot)
    except Exception:  # noqa: BLE001 - never expose an external broker diagnostic here
        raise Error("Supervisor reservation is not available; no transport admitted") from None

    scheduler._bounded(generation, 1, 2**63 - 1)
    with store.transaction() as conn:
        reserved, *_ = native_dispatch._load(
            root, conn, project, lease_id, pinned, native_dispatch.PENDING,
        )
        if reserved.get("broker_generation", generation) != generation:
            raise Error("Supervisor generation changed for this exact native lease")
        if "broker_generation" not in reserved:
            reserved["broker_generation"] = generation
            put(conn, native_dispatch.KIND, lease_id, reserved, replace=True)

    def launch(exact, project_initialize):
        # The Store already durably spent dispatch. A rolled-back Store can't
        # bypass the broker transition at this second independent boundary.
        if exact["binding"] != original["binding"] or exact["id"] != original["id"]:
            raise Error("Supervisor reservation differs from the exact project lease")
        broker.spend(original, generation, "launch")

        both_ready = False

        def authorize_initialize():
            nonlocal both_ready
            project_initialize()
            broker.spend(original, generation, "initialize")
            both_ready = True

        result = open_metadata_transport(generation, authorize_initialize)
        if not both_ready:
            raise Error("Both initialize admissions must commit")
        return result

    return native_dispatch.dispatch_once(root, project, lease_id, pinned, launch)
