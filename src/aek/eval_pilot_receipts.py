"""Trusted final-worktree evidence for manual pilot result review."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from aek import eval_manifest as manifest
from aek import eval_pilot_git as git
from aek import eval_pilot_worktree as worktree
from aek import eval_results
from aek.core import Error, now
from aek.environment_registry import _timestamp
from aek.intelligence_source import digest

ARTIFACT = "final-worktree.json"
MAX_AGE = timedelta(days=1)


def _identity(plan, candidate):
    prep = plan["preparation"]
    return {
        "inspector_version": worktree.VERSION, "trial": plan["id"], "approval": plan["digest"],
        "starter": prep["task"]["revision"], "candidate": candidate, "workspace": prep["workspace"],
        "output_exceptions": {"in_checkout": [], "external_build_scratch": prep.get("build_scratch"),
                              "trial_local_state": worktree.runtime_state(prep)},
    }


def inspect(root, prep, blobs):
    source = git.source_path(prep["source_cache"], root)
    with TemporaryDirectory(prefix="aek-pilot-inspect-") as scratch:
        expected = Path(scratch)
        candidate = git.reconstruct(expected, source, prep["task"],
                                    blobs["candidate.patch"], blobs["commit.txt"])
        try:
            observed = worktree.inspect(expected, prep, candidate, blobs["commit.txt"])
        except Error as exc:
            return candidate, {"status": "failed", "reason": str(exc), "observations": None}
        except (OSError, ValueError):
            return candidate, {"status": "failed", "observations": None,
                               "reason": "Original trial checkout could not be inspected reliably"}
        return candidate, {"status": "passed", "reason": None, "observations": observed}


def capture(root, conn, plan, blobs, stopped_at):
    stop = _timestamp(stopped_at)
    current = datetime.now(UTC)
    if not _timestamp(plan["approved_at"]) <= stop <= current:
        raise Error("Attest the trial stopped after approval and before final inspection")
    if current - stop > MAX_AGE:
        raise Error("Capture final inspection within 24 hours of the trial stopping")
    candidate, outcome = inspect(root, plan["preparation"], blobs)
    receipt = _identity(plan, candidate) | outcome | {
        "stopped_at": stopped_at, "inspected_at": now(), "stop_evidence": "operator-attested",
    }
    content = json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
    sha = eval_results.store_artifact(conn, f"pilot-inspection/{plan['id']}", content)
    return receipt | {"sha256": sha}


def check(plan, data, candidate, content, *, fresh):
    expected = _identity(plan, candidate)
    try:
        receipt = json.loads(content)
    except (ValueError, UnicodeError):
        raise Error("Recorded final-worktree inspection is invalid") from None
    manifest.fields(receipt, set(expected) | {
        "status", "observations", "reason", "stopped_at", "inspected_at", "stop_evidence",
    }, "Final-worktree inspection")
    if candidate is None or any(receipt[name] != value for name, value in expected.items()):
        raise Error("Final-worktree inspection belongs to a different trial, approval or candidate")
    started = data["started_at"]
    stop, inspected = (_timestamp(receipt[name]) for name in ("stopped_at", "inspected_at"))
    if (receipt["stop_evidence"] != "operator-attested" or started is None
            or not _timestamp(plan["approved_at"]) <= _timestamp(started) <= stop <= inspected <= datetime.now(UTC)
            or inspected - stop > MAX_AGE):
        raise Error("Final-worktree inspection is inconsistent with the recorded trial timing")
    if receipt["status"] == "passed":
        if receipt["reason"] is not None or not isinstance(receipt["observations"], dict):
            raise Error("Final-worktree inspection is missing its observations")
    elif receipt["status"] != "failed" or not receipt["reason"] or receipt["observations"] is not None:
        raise Error("Final-worktree inspection has an invalid outcome")
    if data["state"] == "verified":
        if receipt["status"] != "passed":
            raise Error("Final-worktree inspection failed. Record the trial and failure without verification")
        if fresh and datetime.now(UTC) - stop > MAX_AGE:
            raise Error("Final-worktree inspection is stale. Record the trial without verification")
    return receipt | {"sha256": digest(content)}


def load(conn, key, sha):
    return eval_results.read_artifact(conn, f"pilot-inspection/{key}", sha)
