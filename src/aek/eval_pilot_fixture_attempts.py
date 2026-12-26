"""Store metadata for simulated pilot attempts; no dispatch or result authority."""

import json
import re
from dataclasses import asdict

from aek import eval_manifest as manifest
from aek import eval_pilots as pilot
from aek.core import Error, Store, get, identifier, put, required
from aek.eval_offline_admission import Attempt

ATTEMPT = "evaluation-pilot-fixture-attempt"
CURRENT = "evaluation-pilot-fixture-current"


def _pins(expected: Attempt, prep: dict) -> dict:
    if type(expected) is not Attempt:
        raise Error("Supply a separately pinned fixture expectation")
    identifier(expected.attempt_id)
    identifier(expected.process_scope_id)
    if not all(
        isinstance(value, str) and re.fullmatch(rf"[0-9a-f]{{{width}}}", value)
        for value, width in (
            (expected.aek_revision, 40),
            (expected.starter, 40),
            (expected.runtime_sha256, 64),
            (expected.protected_fingerprint, 64),
            (expected.patch_sha256, 64),
            (expected.commit_sha256, 64),
        )
    ):
        raise Error("Invalid fixture revision or digest pins")
    baseline = prep["worktree_baseline"]
    if (
        expected.starter != prep["task"]["revision"]
        or expected.write_paths != tuple(prep["task"]["scope"])
        or expected.checkout_identity != tuple(baseline["identity"])
        or expected.protected_fingerprint != baseline["git_protected"]
    ):
        raise Error("Fixture expectation does not match the sealed preparation")
    if not all(
        isinstance(actor, str) and 0 < len(actor.strip()) <= 120
        for actor in (expected.implementer, expected.reviewer)
    ):
        raise Error("Supply bounded fixture actor labels")
    if expected.implementer.strip().casefold() == expected.reviewer.strip().casefold():
        raise Error("Use distinct fixture actor labels")
    # Normalize tuples before returning any data also read back from SQLite.
    return json.loads(manifest.raw(asdict(expected)))


def propose(
    store: Store,
    pilot_id: str,
    plan_digest: str,
    expected: Attempt,
    *,
    predecessor: str | None = None,
    approve: str | None = None,
) -> dict:
    """Preview or seal an offline expectation on the current arm-A simulated plan.

    Replace only the explicitly named generation. Pins are operator supplied;
    a matching seal is not attestation that a process, reviewer, or result exists.
    """
    pilot_id = identifier(pilot_id)
    if predecessor is not None:
        identifier(predecessor)
    with store.transaction(write=approve is not None) as conn:
        plan = pilot.plan_for(conn, pilot_id)
        prep = required(conn, pilot.PREP, pilot_id)
        controls = prep["controls"]
        if (
            plan["digest"] != plan_digest
            or plan["preparation"] != prep
            or plan["state"] != "simulated-plan"
            or prep["arm"] != "a"
            or type(plan["model_calls"]) is not int
            or plan["model_calls"] != 0
            or (controls["evidence_class"], controls["resource_use"], controls["network_profile"])
            != ("simulated", "none", "offline")
        ):
            raise Error("Require the exact sealed arm-A offline simulated pilot plan")
        pins = _pins(expected, prep)
        attempt_id = pins["attempt_id"]
        if get(conn, ATTEMPT, attempt_id) is not None:
            raise Error("Fixture attempt ID was already used")
        current = get(conn, CURRENT, pilot_id)
        if (current["attempt"] if current else None) != predecessor:
            raise Error("Fixture predecessor is no longer current")
        previous = required(conn, ATTEMPT, predecessor) if current else None
        if previous is not None and (
            previous["pilot"] != pilot_id
            or previous["plan_digest"] != plan_digest
            or previous["state"] not in {"pending", "cancelled"}
        ):
            raise Error("Current fixture attempt cannot be replaced")
        packet = {
            "schema": 1,
            "pilot": pilot_id,
            "plan_digest": plan_digest,
            "predecessor": predecessor,
            "expected": pins,
            "authority": "offline-fixture-metadata-only",
        }
        # Bind the predecessor state as well as identity so cancel invalidates
        # an in-flight preview of replacement; a fresh explicit preview may follow.
        packet["predecessor_state"] = previous["state"] if previous else None
        seal = manifest.fingerprint(packet)
        row = packet | {"seal": seal, "state": "pending" if approve is not None else "preview"}
        if approve is None:
            return row
        if approve != seal:
            raise Error("Approve the exact current fixture expectation")
        if previous is not None and previous["state"] == "pending":
            put(conn, ATTEMPT, predecessor, previous | {"state": "superseded"}, replace=True)
        put(conn, ATTEMPT, attempt_id, row)
        put(conn, CURRENT, pilot_id, {"attempt": attempt_id}, replace=current is not None)
        return row


def cancel(store: Store, pilot_id: str, attempt_id: str, seal: str) -> dict:
    """Cancel only the named current pending offline generation."""
    pilot_id, attempt_id = identifier(pilot_id), identifier(attempt_id)
    with store.transaction() as conn:
        current = required(conn, CURRENT, pilot_id)
        row = required(conn, ATTEMPT, attempt_id)
        if (
            current["attempt"] != attempt_id
            or row["pilot"] != pilot_id
            or row["seal"] != seal
            or row["state"] != "pending"
        ):
            raise Error("Only the current pending sealed fixture attempt can be cancelled")
        return put(conn, ATTEMPT, attempt_id, row | {"state": "cancelled"}, replace=True)
