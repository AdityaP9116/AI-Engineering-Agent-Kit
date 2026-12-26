"""Model-free evidence assessment; never a dispatch authorization."""

import os
import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from aek.core import Error
from aek.eval_native_lifecycle import AppServerStop, lifecycle_failures
from aek.eval_pilot_git import local_path, reconstruct, source_path
from aek.eval_pilot_worktree import identity, inspect
from aek.intelligence_source import digest


@dataclass(frozen=True)
class Attempt:
    aek_revision: str
    runtime_sha256: str
    attempt_id: str
    process_scope_id: str
    checkout_identity: tuple[int, int]
    protected_fingerprint: str
    starter: str
    write_paths: tuple[str, ...]
    implementer: str
    reviewer: str
    patch_sha256: str
    commit_sha256: str


@dataclass(frozen=True)
class LifecycleObservation:
    attempt: Attempt
    terminal: str
    stop: AppServerStop
    scope_empty: bool


@dataclass(frozen=True)
class ReviewObservation:
    attempt: Attempt
    actor: str
    passed: bool


@dataclass(frozen=True)
class Assessment:
    fixture_consistent: bool
    reason: str
    replayed_commit: str | None = None
    worktree_sha256: str | None = None

    @property
    def dispatch_authorized(self) -> bool:
        return False


def assess_fixture(
    expected: Attempt,
    lifecycle: LifecycleObservation | None,
    review: ReviewObservation | None,
    *,
    stopped_checkout: Path,
    trusted_starter_repo: Path,
    patch: bytes,
    commit: bytes,
) -> Assessment:
    """Compare one operator-pinned attempt to stopped and independent-review observations.

    This is a local consistency check, not identity authentication, host
    attestation, a grader, or a reason to launch a process. The stopped
    checkout must be a detached pilot checkout with no scaffold overlays. Callers must pass
    the independently pinned expectation, not one derived from these receipts.
    """
    return _assess_fixture(
        expected,
        lifecycle,
        review,
        stopped_checkout=stopped_checkout,
        trusted_starter_repo=trusted_starter_repo,
        patch=patch,
        commit=commit,
    )


def assess_simulated_pilot_fixture(
    store,
    pilot_id: str,
    plan_digest: str,
    expected: Attempt,
    lifecycle: LifecycleObservation | None,
    review: ReviewObservation | None,
    *,
    patch: bytes,
    commit: bytes,
) -> Assessment:
    """Use only sealed arm-A simulated-pilot scaffold pins; no state changes.

    The caller selects a previously approved digest independently of reports.
    Both checkout paths and the scaffold pins come from the sealed plan, not
    observations. Only the legacy no-overlay and this exact one-file format
    are supported. This never authenticates or advances an attempt.
    """
    from aek import eval_pilot_spec, eval_pilots
    from aek.core import identifier, required

    try:
        with store.transaction(write=False) as conn:
            pilot_id = identifier(pilot_id)
            plan = eval_pilots.plan_for(conn, pilot_id)
            prep = required(conn, eval_pilots.PREP, pilot_id)
            controls = prep["controls"]
            if (
                plan["id"] != pilot_id
                or prep["id"] != pilot_id
                or plan["digest"] != plan_digest
                or plan["preparation"] != prep
                or plan["state"] != "simulated-plan"
                or type(plan["model_calls"]) is not int
                or plan["model_calls"] != 0
                or prep["arm"] != "a"
                or (
                    controls["evidence_class"],
                    controls["resource_use"],
                    controls["network_profile"],
                )
                != ("simulated", "none", "offline")
            ):
                raise Error("Require the exact sealed arm-A offline simulated pilot plan")

            name = "PILOT-TASK.md"
            pins = prep["worktree_baseline"]
            modes = pins["scaffold_modes"]
            if (
                set(prep["files"]) != {name}
                or set(modes) != {name}
                or prep["files"][name]
                != digest(eval_pilot_spec.prompt(prep["task"], controls["study"]).encode())
            ):
                raise Error("The sealed pilot must have exactly the original arm-A scaffold")
            mode = modes[name]
            if not (mode is None if os.name == "nt" else type(mode) is int and 0 <= mode <= 0o7777):
                raise Error("Malformed sealed scaffold mode")
            if (
                expected.starter != prep["task"]["revision"]
                or expected.write_paths != tuple(prep["task"]["scope"])
                or expected.checkout_identity != tuple(pins["identity"])
                or expected.protected_fingerprint != pins["git_protected"]
            ):
                raise Error("Expectation does not bind to the sealed preparation")
            return _assess_fixture(
                expected,
                lifecycle,
                review,
                stopped_checkout=prep["workspace"],
                trusted_starter_repo=prep["source_cache"],
                patch=patch,
                commit=commit,
                scaffold=(prep["files"][name], mode),
            )
    except (OSError, KeyError, TypeError, ValueError):
        return Assessment(False, "sealed simulated pilot or scaffold pins do not match")


def _assess_fixture(
    expected,
    lifecycle,
    review,
    *,
    stopped_checkout,
    trusted_starter_repo,
    patch,
    commit,
    scaffold=None,
):
    if (
        not re.fullmatch(r"[0-9a-f]{40}", expected.aek_revision)
        or not expected.attempt_id.strip()
        or not expected.process_scope_id.strip()
        or any(
            not re.fullmatch(r"[0-9a-f]{64}", value)
            for value in (
                expected.runtime_sha256,
                expected.protected_fingerprint,
                expected.patch_sha256,
                expected.commit_sha256,
            )
        )
    ):
        return Assessment(False, "incomplete or malformed pins")
    if lifecycle is None or review is None:
        return Assessment(False, "missing lifecycle or review observation")
    if lifecycle.attempt != expected or review.attempt != expected:
        return Assessment(False, "observations do not bind to the expected attempt")
    if (
        not expected.implementer.strip()
        or not expected.reviewer.strip()
        or expected.implementer.strip().casefold() == expected.reviewer.strip().casefold()
        or review.actor != expected.reviewer
        or review.passed is not True
    ):
        return Assessment(False, "no distinct passing review")
    if (
        lifecycle.terminal != "completed"
        or lifecycle.scope_empty is not True
        or lifecycle.stop.phase not in {"already-exited", "eof"}
        or type(lifecycle.stop.exit_code) is not int
    ):
        return Assessment(False, "attempt did not complete with clean, observed teardown")
    if digest(patch) != expected.patch_sha256 or digest(commit) != expected.commit_sha256:
        return Assessment(False, "candidate bytes differ from the pinned patch or commit")
    try:
        stopped_checkout = local_path(stopped_checkout)
        pinned_source = source_path(trusted_starter_repo, stopped_checkout)
        if tuple(identity(stopped_checkout)) != expected.checkout_identity:
            return Assessment(False, "stopped checkout identity differs")
        failures = lifecycle_failures(
            stopped_checkout, expected.protected_fingerprint, lifecycle.stop, scope_empty=True
        )
        if failures:
            return Assessment(False, "; ".join(failures))
        task = {"revision": expected.starter, "scope": expected.write_paths}
        with TemporaryDirectory(prefix="aek-offline-assessment-") as folder:
            replay_checkout = Path(folder)
            result = reconstruct(replay_checkout, pinned_source, task, patch, commit)
            inspection = inspect(
                replay_checkout,
                {
                    "workspace": stopped_checkout,
                    "worktree_baseline": {
                        "identity": list(expected.checkout_identity),
                        "git_protected": expected.protected_fingerprint,
                        "scaffold_modes": {}
                        if scaffold is None
                        else {"PILOT-TASK.md": scaffold[1]},
                    },
                    "task": task,
                    "arm": "offline-no-overlays",
                    "files": {} if scaffold is None else {"PILOT-TASK.md": scaffold[0]},
                },
                result,
                commit,
            )
    except (Error, OSError, UnicodeError, ValueError):
        return Assessment(
            False, "protected checkout, exact-patch replay, or stopped-worktree inspection failed"
        )
    return Assessment(
        True,
        "fixture observations agree; no host authority",
        result["final_commit"],
        inspection["worktree_sha256"],
    )
