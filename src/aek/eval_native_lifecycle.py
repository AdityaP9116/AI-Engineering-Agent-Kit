"""Bounded teardown and protected metadata checks for disposable native rehearsals."""

from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from aek.core import Error
from aek.eval_pilot_worktree import _metadata


@dataclass(frozen=True)
class AppServerStop:
    phase: Literal["already-exited", "eof", "terminate", "kill", "unreaped"]
    exit_code: int | None


def stop_app_server(
    child: subprocess.Popen,
    *,
    eof_seconds: float = 6,
    terminate_seconds: float = 6,
    kill_seconds: float = 2,
) -> AppServerStop:
    """Stop the owned stdio child after callers have drained requests and flushed writes.

    The caller keeps draining stdout and stderr and verifies its private process
    scope separately. A child reaped here does not establish that helpers exited.
    """
    for seconds in (eof_seconds, terminate_seconds, kill_seconds):
        if not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("Shutdown waits must be finite and positive")
    if child.stdin is None:
        raise ValueError("App server requires an owned stdin pipe")

    prior_exit = child.poll()
    try:
        child.stdin.close()
    except BrokenPipeError:
        pass
    if prior_exit is not None:
        return AppServerStop("already-exited", prior_exit)

    try:
        return AppServerStop("eof", child.wait(timeout=eof_seconds))
    except subprocess.TimeoutExpired:
        child.terminate()
    try:
        return AppServerStop("terminate", child.wait(timeout=terminate_seconds))
    except subprocess.TimeoutExpired:
        child.kill()
    try:
        return AppServerStop("kill", child.wait(timeout=kill_seconds))
    except subprocess.TimeoutExpired:
        return AppServerStop("unreaped", None)


def protected_fingerprint(checkout: Path) -> str:
    """Use the same protected metadata digest as stopped-worktree inspection."""
    return _metadata(checkout)[0]


def lifecycle_failures(
    checkout: Path,
    expected: str,
    stop: AppServerStop,
    *,
    scope_empty: bool,
) -> tuple[str, ...]:
    """Assess a stopped rehearsal while retaining the checkout as evidence."""
    failures = []
    if stop.phase in ("kill", "unreaped") or stop.exit_code != 0:
        failures.append("app-server did not shut down cleanly")
    if not scope_empty:
        failures.append("native process scope not verified empty")
        return tuple(failures)
    try:
        observed = protected_fingerprint(checkout)
    except (Error, OSError):
        failures.append("protected Git metadata could not be verified")
        return tuple(failures)
    if observed != expected:
        failures.append("protected Git metadata changed")
    return tuple(failures)
