"""Cover reviewed append adoption through the same command parser as the CLI."""

import hashlib
import json
import os

import pytest

from aek import installation
from aek.cli import main
from aek.core import CONFIG


def command(root, capsys, *args, result=0):
    assert main(["--root", str(root), *args]) == result
    cap = capsys.readouterr()
    if result == 2:
        return cap.err
    assert cap.err == ""
    return json.loads(cap.out)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def preview(root, capsys, *options):
    return command(root, capsys, "init", "--no-central", "--adopt-agents", "--dry-run", *options)


def apply(root, capsys, digest, *options, result=0):
    return command(
        root, capsys, "init", "--no-central", "--adopt-agents", "--approve-init", digest,
        *options, result=result,
    )


@pytest.mark.parametrize("raw,newline", [
    (b"# Project policy\n\nKeep local privacy.\n", b"\n"),
    (b"\xef\xbb\xbf# Project policy\r\n\r\nKeep local privacy.", b"\r\n"),
    ("# Project policy\n\nRetain café instructions.".encode(), b"\n"),
])
def test_cli_adopts_existing_agents_without_changing_a_byte_of_local_policy(
    tmp_path, capsys, raw, newline,
):
    policy = tmp_path / "AGENTS.md"
    policy.write_bytes(raw)
    if os.name == "posix":
        policy.chmod(0o640)
    conflict = command(tmp_path, capsys, "init", "--no-central", "--dry-run", result=1)
    assert conflict["files"]["AGENTS.md"] == "conflict"
    denied = command(tmp_path, capsys, "init", "--no-central", result=2)
    assert "--show-file PATH" in denied and "--adopt-agents --dry-run" in denied
    assert list(tmp_path.iterdir()) == [policy]
    assert policy.read_bytes() == raw

    template = command(tmp_path, capsys, "init", "--no-central", "--show-file", "AGENTS.md")["content"]
    template = template.encode().replace(b"\n", newline)
    proposal = preview(tmp_path, capsys, "--provider", "codex")
    divider = newline if raw.endswith(newline) else newline * 2
    combined = raw + divider + template
    assert proposal["files"]["AGENTS.md"] == "append"
    assert proposal["agents_adoption"] == {
        "before_sha256": sha(raw), "after_sha256": sha(combined),
    }
    assert policy.read_bytes() == raw
    assert not (tmp_path / CONFIG).exists()
    assert command(tmp_path, capsys, "init", "--no-central", "--adopt-agents", result=2).endswith(
        "Appending to AGENTS.md requires the reviewed --approve-init digest\n"
    )

    receipt = apply(tmp_path, capsys, proposal["digest"], "--provider", "codex")
    assert receipt["files"]["AGENTS.md"] == "appended"
    assert receipt["agents_adoption"] == proposal["agents_adoption"]
    assert policy.read_bytes() == combined
    if os.name == "posix":
        assert policy.stat().st_mode & 0o777 == 0o640
    assert command(tmp_path, capsys, "validate")["valid"]
    inventory = command(tmp_path, capsys, "upgrade", "inventory")
    entry = next(item for item in inventory["files"] if item["path"] == "AGENTS.md")
    assert entry["state"] == "user-owned" and entry["managed"] is None

    rerun = preview(tmp_path, capsys, "--provider", "codex")
    assert rerun["files"]["AGENTS.md"] == "unchanged"
    assert rerun["agents_adoption"] is None
    assert apply(tmp_path, capsys, rerun["digest"], "--provider", "codex")["files"]["AGENTS.md"] == "unchanged"
    assert policy.read_bytes() == combined
    assert "Review a fresh preview" in apply(
        tmp_path, capsys, proposal["digest"], "--provider", "codex", result=2,
    )

    # A guarded manual undo restores only this file; existing project settings stay exact.
    assert sha(policy.read_bytes()) == receipt["agents_adoption"]["after_sha256"]
    settings = (tmp_path / CONFIG).read_bytes()
    policy.write_bytes(raw)
    assert sha(policy.read_bytes()) == receipt["agents_adoption"]["before_sha256"]
    assert (tmp_path / CONFIG).read_bytes() == settings
    assert command(tmp_path, capsys, "init", "--no-central", "--dry-run", result=1)[
        "files"
    ]["AGENTS.md"] == "conflict"


def test_stale_bytes_or_other_conflicts_block_writes(tmp_path, capsys):
    policy = tmp_path / "AGENTS.md"
    policy.write_bytes(b"# Local policy\r\n")
    approved = preview(tmp_path, capsys)["digest"]
    changed = b"# Local policy\n"
    policy.write_bytes(changed)
    assert "Review a fresh preview" in apply(tmp_path, capsys, approved, result=2)
    assert policy.read_bytes() == changed
    assert list(tmp_path.iterdir()) == [policy]

    claude = tmp_path / "CLAUDE.md"
    claude.write_bytes(b"# Unrelated custom adapter")
    blocked = command(
        tmp_path, capsys, "init", "--no-central", "--adopt-agents", "--dry-run", result=1,
    )
    assert blocked["files"]["AGENTS.md"] == "append"
    assert blocked["files"]["CLAUDE.md"] == "conflict"
    assert "Existing files differ: CLAUDE.md" in apply(tmp_path, capsys, blocked["digest"], result=2)
    assert policy.read_bytes() == changed
    assert claude.read_bytes() == b"# Unrelated custom adapter"
    assert set(tmp_path.iterdir()) == {policy, claude}


def test_change_after_approval_aborts_before_publishing_adapters(tmp_path, capsys, monkeypatch):
    policy = tmp_path / "AGENTS.md"
    policy.write_bytes(b"# First instruction")
    approved = preview(tmp_path, capsys)["digest"]
    publish = installation.publish_bytes
    edited = b"# Another local instruction"

    def simulate_writer(path, content, **kwargs):
        assert path == policy
        policy.write_bytes(edited)
        return publish(path, content, **kwargs)

    monkeypatch.setattr(installation, "publish_bytes", simulate_writer)
    assert "AGENTS.md changed since preview" in apply(tmp_path, capsys, approved, result=2)
    assert policy.read_bytes() == edited
    assert list(tmp_path.iterdir()) == [policy]


def test_adoption_rejects_non_utf8_and_does_not_disclose_policy(tmp_path, capsys):
    policy = tmp_path / "AGENTS.md"
    raw = b"# private example \xff\n"
    policy.write_bytes(raw)
    error = command(tmp_path, capsys, "init", "--no-central", "--adopt-agents", "--dry-run", result=2)
    assert "not UTF-8" in error
    assert "private example" not in error
    assert policy.read_bytes() == raw
    assert list(tmp_path.iterdir()) == [policy]
