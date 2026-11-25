from __future__ import annotations

import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest

from aek import eval_native_scope as native
from aek.eval_native_lifecycle import AppServerStop, lifecycle_failures, protected_fingerprint

linux_only = pytest.mark.skipif(sys.platform != "linux", reason="cgroup v2 runs on Linux")


@pytest.mark.parametrize("path", ["", "/", "/unit.scope", ".", "../scope", "a/../b", "a//b"])
def test_rejects_nondedicated_paths(path):
    with (
        pytest.raises(ValueError, match="dedicated cgroup"),
        native.observe_linux_process_scope(path),
    ):
        pytest.fail("a nondedicated path was bound")


def test_unsupported_platform_never_reports_empty(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    with native.observe_linux_process_scope("private.slice/fixture.scope") as scope:
        assert scope.observe() == "unverified"


@pytest.fixture
def fake_scope(tmp_path, monkeypatch):
    root = tmp_path / "cgroups"
    directory = root / "private.slice" / "fixture.scope"
    directory.mkdir(parents=True)
    events = directory / "cgroup.events"
    events.write_bytes(b"populated 1\nfrozen 0\n")
    monkeypatch.setattr(native, "_CGROUP_ROOT", root)
    return directory, events


@linux_only
def test_hierarchical_state_and_closed_observation(fake_scope):
    directory, events = fake_scope
    (directory / "cgroup.procs").write_bytes(b"")
    with native.observe_linux_process_scope("private.slice/fixture.scope") as scope:
        assert scope.observe() == "populated"
        events.write_bytes(b"populated 0\nfrozen 0\n")
        assert scope.observe() == "empty"
    assert scope.observe() == "unverified"


@linux_only
@pytest.mark.parametrize(
    "raw",
    [
        b"", b"frozen 0\n", b"populated 0", b"populated 2\n", b"populated 0\npopulated 1\n",
        b"populated 0 extra\n", b"populated 0\n" + b"x" * 4096,
    ],
)
def test_unusable_events_cannot_pass_existing_gate(fake_scope, raw, tmp_path):
    _, events = fake_scope
    with native.observe_linux_process_scope("private.slice/fixture.scope") as scope:
        events.write_bytes(raw)
        assert scope.observe() == "unverified"
        assert lifecycle_failures(
            tmp_path, "unused", AppServerStop("eof", 0), scope_empty=scope.observe() == "empty"
        ) == ("native process scope not verified empty",)


@linux_only
def test_never_binds_never_populated_or_absent_scope(fake_scope):
    _, events = fake_scope
    events.write_bytes(b"populated 0\n")
    with native.observe_linux_process_scope("private.slice/fixture.scope") as scope:
        assert scope.observe() == "unverified"
        events.write_bytes(b"populated 1\n")
        assert scope.observe() == "unverified"
    with native.observe_linux_process_scope("missing.scope") as scope:
        assert scope.observe() == "unverified"


@linux_only
def test_scope_replacement_and_symlinked_parent_are_rejected(fake_scope):
    directory, events = fake_scope
    with native.observe_linux_process_scope("private.slice/fixture.scope") as scope:
        retired = directory.rename(directory.with_name("retired.scope"))
        assert scope.observe() == "unverified"
        directory.mkdir()
        events.write_bytes(b"populated 0\n")
        assert scope.observe() == "unverified"
        assert (retired / "cgroup.events").read_bytes() == b"populated 1\nfrozen 0\n"
        assert events.read_bytes() == b"populated 0\n"
    alias = directory.parent.with_name("alias.slice")
    alias.symlink_to(directory.parent, target_is_directory=True)
    with native.observe_linux_process_scope("alias.slice/retired.scope") as scope:
        assert scope.observe() == "unverified"


@linux_only
def test_missing_linked_and_nonregular_events_are_rejected(fake_scope):
    directory, events = fake_scope
    private = directory / "sentinel"
    private.write_bytes(b"populated 0\n")
    with native.observe_linux_process_scope("private.slice/fixture.scope") as scope:
        events.unlink()
        assert scope.observe() == "unverified"
        events.symlink_to(private)
        assert scope.observe() == "unverified"
        events.unlink()
        events.mkdir()
        assert scope.observe() == "unverified"
        events.rmdir()
        os.mkfifo(events)
        assert scope.observe() == "unverified"
    assert private.read_bytes() == b"populated 0\n"


@linux_only
def test_empty_scope_preserves_git_metadata_and_hard_stop_failure(fake_scope, tmp_path):
    _, events = fake_scope
    metadata = tmp_path / ".git"
    metadata.mkdir()
    hooks = metadata / "hooks"
    hooks.mkdir()
    info = metadata / "info"
    info.touch()
    external = tmp_path / "separate-directory"
    external.mkdir()
    alias = metadata / ".agents"
    expected = protected_fingerprint(tmp_path)
    with native.observe_linux_process_scope("private.slice/fixture.scope") as scope:
        residue = metadata / ".aws"
        residue.touch()
        stopped = AppServerStop("kill", -9)
        assert lifecycle_failures(
            tmp_path, expected, stopped, scope_empty=scope.observe() == "empty"
        ) == ("app-server did not shut down cleanly", "native process scope not verified empty")
        events.write_bytes(b"populated 0\n")
        assert lifecycle_failures(
            tmp_path, expected, stopped, scope_empty=scope.observe() == "empty"
        ) == ("app-server did not shut down cleanly", "protected Git metadata changed")
        alias.symlink_to(external, target_is_directory=True)
        assert lifecycle_failures(
            tmp_path, expected, stopped, scope_empty=scope.observe() == "empty"
        ) == ("app-server did not shut down cleanly", "protected Git metadata could not be verified")
    assert list(hooks.iterdir()) == []
    assert info.read_bytes() == residue.read_bytes() == b""
    assert alias.readlink() == external and external.is_dir()


# A nested launcher starts a detached worker. The service's main process stays
# alive so systemd cannot stop the unit before the launcher-exit observation.
_LAUNCHER = """
import pathlib, subprocess, sys, time
worker = subprocess.Popen(
    [sys.executable, "-I", "-c", "import time; time.sleep(30)"],
    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    start_new_session=True,
)
print(worker.pid, flush=True)
while not pathlib.Path(sys.argv[1]).exists():
    time.sleep(0.01)
"""
_KEEPER = """
import pathlib, subprocess, sys, time
directory = pathlib.Path(sys.argv[1])
launcher = subprocess.Popen(
    [sys.executable, "-I", "-c", sys.argv[2], str(directory / "finish")],
    stdout=subprocess.PIPE, text=True,
)
worker = int(launcher.stdout.readline())
pending = directory / "pending"
pending.write_text(f"{launcher.pid} {worker}")
pending.rename(directory / "ready")
launcher.wait()
time.sleep(30)
"""


def _systemd(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=10).stdout.strip()


def _exits(pidfd, milliseconds):
    poller = select.poll()
    poller.register(pidfd, select.POLLIN)
    return bool(poller.poll(milliseconds))


@linux_only
@pytest.mark.skipif(
    os.environ.get("AEK_TEST_USER_CGROUP") != "1", reason="opt-in Ubuntu user systemd probe",
)
@pytest.mark.parametrize("interrupt", ["eof", "term", "kill", "kill-repeat"])
def test_native_user_scope_surviving_descendant(tmp_path, interrupt):
    import json

    stem = f"aekp113{uuid4().hex}"
    service, slice_unit = f"{stem}.service", f"{stem}.slice"
    ready = tmp_path / "ready"
    _systemd("systemctl", "--user", "start", slice_unit)
    pids = []
    try:
        start = time.monotonic()
        _systemd(
            "systemd-run", "--user", "--quiet", f"--unit={service}", f"--slice={slice_unit}",
            "--property=KillMode=control-group", "--property=NoNewPrivileges=yes",
            "--property=RuntimeMaxSec=35", "--property=TimeoutStopSec=2",
            "--property=TasksMax=16", "--property=MemoryMax=128M",
            "--property=RestrictAddressFamilies=AF_UNIX",
            sys.executable, "-I", "-c", _KEEPER, str(tmp_path), _LAUNCHER,
        )
        while not ready.is_file():
            assert time.monotonic() - start < 5, "synthetic launcher did not become ready"
            time.sleep(0.01)
        ready_time = time.monotonic()
        control_group = _systemd(
            "systemctl", "--user", "show", "--property=ControlGroup", "--value", slice_unit,
        )
        assert control_group.startswith("/") and control_group.endswith(f"/{slice_unit}")
        for pid in map(int, ready.read_text().split()):
            pids.append(os.pidfd_open(pid))
            assert Path(f"/proc/{pid}/cgroup").read_text().strip() == f"0::{control_group}/{service}"
        launcher, worker = pids
        with native.observe_linux_process_scope(control_group[1:]) as scope:
            assert scope.observe() == "populated"
            observation_start = time.perf_counter()
            for _ in range(100):
                assert scope.observe() == "populated"
            observation_us = (time.perf_counter() - observation_start) * 10_000
            execution_start = time.monotonic()
            if interrupt == "eof":
                (tmp_path / "finish").touch()
            else:
                sig = signal.SIGTERM if interrupt == "term" else signal.SIGKILL
                signal.pidfd_send_signal(launcher, sig)
            assert _exits(launcher, 2_000)
            assert not _exits(worker, 0)
            assert scope.observe() == "populated"
            launcher_exit = time.monotonic()
            _systemd("systemctl", "--user", "stop", service)
            assert _exits(worker, 2_000)
            assert scope.observe() == "empty"
            stopped = time.monotonic()
            with native.observe_linux_process_scope(control_group[1:]) as recovery:
                assert recovery.observe() == "unverified"
            print(json.dumps({
                "case": interrupt, "startup_ms": round((ready_time - start) * 1000, 2),
                "launcher_exit_ms": round((launcher_exit - execution_start) * 1000, 2),
                "scope_stop_ms": round((stopped - launcher_exit) * 1000, 2),
                "observation_us": round(observation_us, 2),
            }))
    finally:
        for pidfd in pids:
            os.close(pidfd)
        _systemd("systemctl", "--user", "stop", slice_unit)
