from __future__ import annotations

import subprocess
from unittest.mock import Mock, call

import pytest

from aek import eval_native_lifecycle as native


@pytest.mark.parametrize(
    ("prior_exit", "waits", "expected_phase", "exit_code", "signals"),
    [
        (0, [], "already-exited", 0, []),
        (None, [0], "eof", 0, []),
        (None, [None, 0], "terminate", 0, ["terminate"]),
        (None, [None, None, -9], "kill", -9, ["terminate", "kill"]),
        (None, [None, None, None], "unreaped", None, ["terminate", "kill"]),
    ],
)
def test_owned_app_server_shutdown(prior_exit, waits, expected_phase, exit_code, signals):
    child = Mock(spec=subprocess.Popen)
    child.stdin = Mock()
    child.poll.return_value = prior_exit
    child.wait.side_effect = [
        subprocess.TimeoutExpired("fixture", 1) if value is None else value for value in waits
    ]

    stop = native.stop_app_server(child, eof_seconds=2, terminate_seconds=3, kill_seconds=1)

    assert stop == native.AppServerStop(expected_phase, exit_code)
    child.stdin.close.assert_called_once_with()
    timeouts = [2, 3, 1][:len(waits)]
    assert child.wait.call_args_list == [call(timeout=seconds) for seconds in timeouts]
    assert [entry[0] for entry in child.method_calls if entry[0] in {"terminate", "kill"}] == signals


def test_shutdown_handles_a_closed_child_pipe():
    child = Mock(spec=subprocess.Popen)
    child.stdin = Mock()
    child.poll.return_value = None
    child.stdin.close.side_effect = BrokenPipeError
    child.wait.return_value = 0
    assert native.stop_app_server(child) == native.AppServerStop("eof", 0)


@pytest.mark.parametrize("seconds", [float("nan"), float("inf"), 0, -1])
def test_invalid_deadline_leaves_child_alone(seconds):
    child = Mock(spec=subprocess.Popen)
    with pytest.raises(ValueError, match="finite and positive"):
        native.stop_app_server(child, terminate_seconds=seconds)
    assert child.mock_calls == []


def test_lifecycle_preserves_legitimate_metadata_and_failed_fixture(tmp_path):
    metadata = tmp_path / ".git"
    metadata.mkdir()
    legitimate = metadata / "hooks"
    legitimate.mkdir()
    expected = native.protected_fingerprint(tmp_path)
    clean_stop = native.AppServerStop("eof", 0)
    assert native.lifecycle_failures(tmp_path, expected, clean_stop, scope_empty=True) == ()

    placeholder = metadata / "info"
    placeholder.touch()
    assert native.lifecycle_failures(tmp_path, expected, clean_stop, scope_empty=True) == (
        "protected Git metadata changed",
    )
    assert legitimate.is_dir() and placeholder.is_file()


def test_unverified_processes_prevent_inspection(tmp_path, monkeypatch):
    def running_checkout(_):
        pytest.fail("Metadata must only be read after verified process teardown")

    monkeypatch.setattr(native, "protected_fingerprint", running_checkout)
    assert native.lifecycle_failures(
        tmp_path, "", native.AppServerStop("unreaped", None), scope_empty=False
    ) == ("app-server did not shut down cleanly", "native process scope not verified empty")


def test_forced_exit_cannot_pass_with_clean_metadata(tmp_path):
    (tmp_path / ".git").mkdir()
    expected = native.protected_fingerprint(tmp_path)
    assert native.lifecycle_failures(
        tmp_path, expected, native.AppServerStop("kill", 0), scope_empty=True
    ) == ("app-server did not shut down cleanly",)


def test_missing_metadata_is_a_failed_lifecycle_check(tmp_path):
    assert native.lifecycle_failures(
        tmp_path, "", native.AppServerStop("eof", 0), scope_empty=True
    ) == ("protected Git metadata could not be verified",)
