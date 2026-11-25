"""Read-only cgroup v2 evidence for a trusted Linux rehearsal supervisor."""

from __future__ import annotations

import os
import stat
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

_CGROUP_ROOT = Path("/sys/fs/cgroup")
_EVENT_LIMIT = 4096
ScopeState = Literal["populated", "empty", "unverified"]


def _open_scope(parts: tuple[str, ...]) -> int:
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    directory = os.open(_CGROUP_ROOT, flags)
    try:
        for part in parts:
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
        return directory
    except OSError:
        os.close(directory)
        raise


def _same_scope(parts: tuple[str, ...], directory: int) -> bool:
    current = _open_scope(parts)
    try:
        return os.path.samestat(os.fstat(directory), os.fstat(current))
    finally:
        os.close(current)


def _read_events(directory: int) -> ScopeState:
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    fd = os.open("cgroup.events", flags, dir_fd=directory)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return "unverified"
        with os.fdopen(fd, "rb", closefd=False) as events:
            raw = events.read(_EVENT_LIMIT + 1)
    finally:
        os.close(fd)
    if len(raw) > _EVENT_LIMIT or not raw.endswith(b"\n"):
        return "unverified"
    values = [
        fields[1:]
        for line in raw.splitlines()
        if (fields := line.split()) and fields[0] == b"populated"
    ]
    if values == [[b"1"]]:
        return "populated"
    if values == [[b"0"]]:
        return "empty"
    return "unverified"


class _LinuxProcessScope:
    """An observation of one previously populated, supervisor-owned cgroup.

    The caller supplies the private cgroup from trusted service metadata and
    stops new admission before observing teardown. This class neither signals
    processes nor treats a missing or retired cgroup as empty.
    """

    def __init__(self, parts: tuple[str, ...], directory: int | None) -> None:
        self._parts = parts
        self._directory = directory

    def observe(self) -> ScopeState:
        directory = self._directory
        if directory is None:
            return "unverified"
        try:
            state = _read_events(directory)
            return state if _same_scope(self._parts, directory) else "unverified"
        except OSError:
            return "unverified"


@contextmanager
def observe_linux_process_scope(relative_path: str) -> Iterator[_LinuxProcessScope]:
    """Bind the exact cgroup while the rehearsal is still populated."""
    parts = tuple(relative_path.split("/"))
    if any(part in {"", ".", ".."} or "\x00" in part for part in parts):
        raise ValueError("Expected a relative path to a dedicated cgroup")
    scope = _LinuxProcessScope(parts, None)
    try:
        if sys.platform == "linux":
            try:
                scope._directory = _open_scope(parts)
                if scope.observe() != "populated":
                    os.close(scope._directory)
                    scope._directory = None
            except OSError:
                pass
        yield scope
    finally:
        if scope._directory is not None:
            os.close(scope._directory)
            scope._directory = None
