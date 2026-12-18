"""Terminal evidence snapshots for offline fixtures, not pilot/workflow results."""

import re
from dataclasses import asdict, dataclass

from aek import eval_manifest as manifest
from aek import eval_pilot_fixture_attempts as attempts
from aek import eval_pilots as pilot
from aek.core import Error, Store, get, identifier, put, required
from aek.eval_native_lifecycle import AppServerStop
from aek.eval_offline_admission import (
    Attempt,
    LifecycleObservation,
    ReviewObservation,
    assess_simulated_pilot_fixture,
)
from aek.eval_pilot_git import MAX_COMMIT, MAX_PATCH
from aek.intelligence_source import digest

KIND = "evaluation-pilot-fixture-receipt"


@dataclass(frozen=True)
class Readback:
    receipt: dict
    historical: bool


def _check_current(conn, pilot_id, plan_digest, attempt_id, attempt_seal):
    current = required(conn, attempts.CURRENT, pilot_id)
    attempt = required(conn, attempts.ATTEMPT, attempt_id)
    packet = {key: value for key, value in attempt.items() if key not in {"seal", "state"}}
    if (
        attempt.get("pilot") != pilot_id
        or attempt.get("plan_digest") != plan_digest
        or attempt.get("seal") != attempt_seal
        or manifest.fingerprint(packet) != attempt_seal
        or attempt.get("state") != "pending"
        or current != {"attempt": attempt_id}
        or attempt.get("authority") != "offline-fixture-metadata-only"
        or attempt.get("expected", {}).get("attempt_id") != attempt_id
    ):
        raise Error("Require the exact current pending sealed fixture attempt")
    plan = pilot.plan_for(conn, pilot_id)
    prep = required(conn, pilot.PREP, pilot_id)
    controls = prep["controls"]
    if (
        plan.get("digest") != plan_digest
        or plan.get("preparation") != prep
        or plan.get("state") != "simulated-plan"
        or prep.get("arm") != "a"
        or type(plan.get("model_calls")) is not int
        or plan["model_calls"] != 0
        or (controls["evidence_class"], controls["resource_use"], controls["network_profile"])
        != ("simulated", "none", "offline")
    ):
        raise Error("Require the exact sealed arm-A offline simulated pilot plan")
    return attempt, plan


def _historical(conn, attempt_id, request_digest):
    existing = get(conn, KIND, attempt_id)
    if existing is None:
        return None
    if existing.get("request_digest") != request_digest or existing.get(
        "receipt_digest"
    ) != manifest.fingerprint(
        {key: value for key, value in existing.items() if key != "receipt_digest"}
    ):
        raise Error("Conflicting fixture receipt replay")
    return Readback(existing, historical=True)


def record(
    store: Store,
    pilot_id: str,
    plan_digest: str,
    attempt_id: str,
    attempt_seal: str,
    lifecycle: LifecycleObservation,
    review: ReviewObservation,
    *,
    patch: bytes,
    commit: bytes,
    worktree_sha256: str,
) -> Readback:
    """Commit once or read the same historical observation; never re-advance a pilot.

    The caller must separately select the expected worktree digest. The receipt
    describes the assessor's snapshot, not the filesystem at commit time or
    later. Simulated observations are not attestation.
    """
    pilot_id, attempt_id = identifier(pilot_id), identifier(attempt_id)
    if (
        type(patch) is not bytes
        or not 0 < len(patch) <= MAX_PATCH
        or type(commit) is not bytes
        or not 0 < len(commit) <= MAX_COMMIT
        or type(lifecycle) is not LifecycleObservation
        or type(review) is not ReviewObservation
        or type(lifecycle.attempt) is not Attempt
        or type(review.attempt) is not Attempt
        or type(lifecycle.stop) is not AppServerStop
        or not all(
            isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
            for value in (plan_digest, attempt_seal, worktree_sha256)
        )
    ):
        raise Error("Fixture receipt requires exact typed inputs and digest pins")
    request = {
        "schema": 1,
        "pilot": pilot_id,
        "plan_digest": plan_digest,
        "attempt": attempt_id,
        "attempt_seal": attempt_seal,
        "patch_sha256": digest(patch),
        "commit_sha256": digest(commit),
        "worktree_sha256": worktree_sha256,
    }
    try:
        observations = manifest.raw({"lifecycle": asdict(lifecycle), "review": asdict(review)})
        if len(observations) > 64_000:
            raise Error("Fixture observations exceed their byte ceiling")
    except (TypeError, ValueError, RecursionError):
        raise Error("Fixture observations must be bounded structured inputs") from None
    request["observations_sha256"] = digest(observations)
    request_digest = manifest.fingerprint(request)

    with store.transaction(write=False) as conn:
        prior = _historical(conn, attempt_id, request_digest)
        if prior is not None:
            return prior
        snapshot = _check_current(conn, pilot_id, plan_digest, attempt_id, attempt_seal)

    pins = snapshot[0]["expected"]
    if any(request[key] != pins[key] for key in ("patch_sha256", "commit_sha256")):
        raise Error("Candidate bytes do not match the sealed fixture attempt")
    expected = Attempt(
        **(
            pins
            | {
                "checkout_identity": tuple(pins["checkout_identity"]),
                "write_paths": tuple(pins["write_paths"]),
            }
        )
    )
    # The wrapper independently reloads the sealed plan and inspects the actual
    # checkout in a separate read transaction, before taking a writer lock.
    outcome = assess_simulated_pilot_fixture(
        store,
        pilot_id,
        plan_digest,
        expected,
        lifecycle,
        review,
        patch=patch,
        commit=commit,
    )
    if (
        not outcome.fixture_consistent
        or outcome.worktree_sha256 != worktree_sha256
        or not isinstance(outcome.replayed_commit, str)
        or not re.fullmatch(r"[0-9a-f]{40}", outcome.replayed_commit)
    ):
        raise Error("Fixture assessment failed or its worktree does not match the pinned snapshot")

    row = request | {
        "request_digest": request_digest,
        "replayed_commit": outcome.replayed_commit,
        "evidence": "offline-fixture-snapshot-only",
    }
    with store.transaction() as conn:
        prior = _historical(conn, attempt_id, request_digest)
        if prior is not None:
            return prior
        if _check_current(conn, pilot_id, plan_digest, attempt_id, attempt_seal) != snapshot:
            raise Error("Fixture attempt or pilot plan changed after assessment")
        row["receipt_digest"] = manifest.fingerprint(row)
        put(conn, KIND, attempt_id, row)
        return Readback(row, historical=False)
