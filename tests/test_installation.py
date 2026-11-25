import json
import os
import subprocess
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from aek import core, installation
from aek.cli import main
from aek.core import PROFILES, Error, Store, required, settings, trusted_command


@pytest.mark.parametrize("profile", list(PROFILES))
def test_repeatable_native_adapters(tmp_path, profile):
    assert all(state == "create" for state in installation.init(
        tmp_path, profile=profile, notion_mcp=True, dry_run=True,
    )["files"].values())
    assert not list(tmp_path.iterdir())
    installation.init(tmp_path, profile=profile, notion_mcp=True)
    assert installation.validate(tmp_path)["valid"]
    assert set(installation.init(tmp_path)["files"].values()) == {"unchanged"}
    codex = tomllib.loads((tmp_path / ".codex/config.toml").read_text(encoding="utf-8"))
    claude = json.loads((tmp_path / ".mcp.json").read_text(encoding="utf-8"))
    assert codex["mcp_servers"]["notion"]["url"] == claude["mcpServers"]["notion"]["url"]
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8").startswith("@AGENTS.md")
    shared = installation.SHARED + PROFILES[profile]
    for skill in shared:
        paths = [tmp_path / provider / "skills" / f"aek-{skill}" / "SKILL.md"
                 for provider in (".agents", ".claude")]
        assert paths[0].read_bytes() == paths[1].read_bytes()
        assert f"name: aek-{skill}" in paths[0].read_text(encoding="utf-8")


def test_conflict_preflight_and_provider_selection(tmp_path):
    policy = tmp_path / "AGENTS.md"
    policy.write_text("Existing policy", encoding="utf-8")
    with pytest.raises(Error, match=r"Existing files differ: AGENTS.md.*--show-file PATH"):
        installation.init(tmp_path)
    assert list(tmp_path.iterdir()) == [policy]
    assert policy.read_text(encoding="utf-8") == "Existing policy"
    policy.unlink()
    installation.init(tmp_path, providers=["codex"])
    assert not (tmp_path / ".claude").exists()
    with pytest.raises(Error, match="Existing settings differ"):
        installation.init(tmp_path, profile="robotics")


def test_invalid_project_toml_reports_location_without_echoing_contents(tmp_path, capsys):
    installation.init(tmp_path)
    configuration = tmp_path / core.CONFIG
    raw = b"private-fixture-value = ["
    configuration.write_bytes(raw)
    assert main(["--root", str(tmp_path), "validate"]) == 2
    error = capsys.readouterr().err
    assert "Invalid TOML in .aek/project.toml" in error
    assert "private-fixture-value" not in error
    assert configuration.read_bytes() == raw


def test_interrupted_install_recovers(tmp_path, monkeypatch):
    operation = "rename" if os.name == "nt" else "link"
    publish = getattr(os, operation)
    calls = 0

    def interrupt(source, destination):
        nonlocal calls
        calls += 1
        if calls == 4:
            raise OSError("simulated interruption")
        return publish(source, destination)

    with monkeypatch.context() as patch:
        patch.setattr(os, operation, interrupt)
        with pytest.raises(OSError, match="simulated interruption"):
            installation.init(tmp_path)
    assert len(list(tmp_path.rglob(".aek-install-*"))) == 0
    installation.init(tmp_path)
    assert installation.validate(tmp_path)["valid"]


def test_unsafe_destinations(tmp_path):
    for path in ("../outside", ".aek/../../escape", "C:/outside", "folder/../x", "x//y"):
        with pytest.raises(Error, match="safe"):
            installation.apply_files(tmp_path, {path: "bad"}, False)
    assert not list(tmp_path.iterdir())


def test_external_symlink_is_rejected(tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    root = tmp_path / "project"
    root.mkdir()
    try:
        (root / ".aek").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Host denies symlink creation to this process")
    with pytest.raises(Error, match="symlinks"):
        installation.init(root)
    assert not list(outside.iterdir())


def test_reparse_point_is_rejected(tmp_path, monkeypatch):
    marker = tmp_path / "junction"
    marker.mkdir()
    real_lstat = Path.lstat

    def fake_lstat(path):
        if path == marker:
            return SimpleNamespace(st_mode=0, st_file_attributes=0x400)
        return real_lstat(path)

    monkeypatch.setattr(Path, "lstat", fake_lstat)
    with pytest.raises(Error, match="reparse points"):
        installation.apply_files(tmp_path, {"junction/output.md": "unsafe"}, False)


def test_command_resolution_rejects_project_executable(tmp_path, monkeypatch):
    executable = tmp_path / "openspec.exe"
    executable.write_bytes(b"untrusted fixture")
    monkeypatch.setattr(core.shutil, "which", lambda _: str(executable))
    assert trusted_command("openspec", tmp_path) is None


def test_manual_integration_preserves_existing_configuration(tmp_path):
    preview = installation.init(tmp_path, show_file="AGENTS.md")
    assert not list(tmp_path.iterdir())
    policy = tmp_path / "AGENTS.md"
    policy.write_text("# Original project notes\n\n" + preview["content"], encoding="utf-8")
    (tmp_path / ".codex").mkdir()
    codex = tmp_path / ".codex/config.toml"
    codex.write_text(
        'example = "untouched"\n\n[mcp_servers.notion]\nurl = "https://mcp.notion.com/mcp"\n',
        encoding="utf-8",
    )
    installation.init(tmp_path, notion_mcp=True)
    assert installation.validate(tmp_path)["valid"]
    assert policy.read_text(encoding="utf-8").startswith("# Original")
    assert codex.read_text(encoding="utf-8").startswith("example")


def test_config_validation(project):
    root, _ = project
    config = root / ".aek/project.toml"
    original = config.read_text(encoding="utf-8")
    assert settings(root)["project"]["mode"] == "balanced"
    config.write_text(original.replace("schema = 1", "schema = true"), encoding="utf-8")
    with pytest.raises(Error, match="Unsupported"):
        settings(root)
    config.write_text(original + "\n[context]\nfocused = 1\n", encoding="utf-8")
    with pytest.raises(Error, match="Context token targets"):
        settings(root)


def test_git_metadata_and_registry(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "--initial-branch=main", str(root)], check=True)
    subprocess.run(
        ["git", "-C", str(root), "remote", "add", "origin", "git@github.com:fixture/project.git"],
        check=True,
    )
    registry = tmp_path / "private-registry"
    registry.mkdir()
    assert main(["--root", str(root), "new-project", "--registry-directory", str(registry)]) == 0
    assert installation.git_info(root)["branch"] == "main"
    with Store(registry).transaction(write=False) as conn:
        assert required(conn, "project", "repo")["github_url"] == "https://github.com/fixture/project"
    ignored = subprocess.run(
        ["git", "-C", str(root), "check-ignore", ".aek/local/state.sqlite3"], check=False,
    )
    assert ignored.returncode == 0
    rogue = root / "subfolder"
    rogue.mkdir()
    with pytest.raises(Error, match="checkout root"):
        installation.init(rogue)
