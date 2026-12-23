import json
import os
import re
import subprocess
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from aek import core, installation, orchestration, skill_registry, workflow_modules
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
    expected = {f"aek-{name}" for name in (*installation.DEFAULT, *installation.PROFILE_DEFAULTS.get(profile, ()),
                                           *PROFILES[profile])}
    assert {path.name for path in (tmp_path / ".claude/skills").iterdir()} == expected
    for skill in sorted(name.removeprefix("aek-") for name in expected):
        paths = [tmp_path / provider / "skills" / f"aek-{skill}" / "SKILL.md"
                 for provider in (".agents", ".claude")]
        assert paths[0].read_bytes() == paths[1].read_bytes()
        assert f"name: aek-{skill}" in paths[0].read_text(encoding="utf-8")


def test_optional_skills_are_read_on_demand_or_installed_by_choice(tmp_path, capsys):
    def cli(*args, status=0):
        assert main(["--root", str(tmp_path), *args]) == status
        output = capsys.readouterr()
        return json.loads(output.out) if status == 0 else output.err

    cli("init", "--no-central")
    path = tmp_path / ".claude/skills/aek-model-routing/SKILL.md"
    assert not path.exists()
    for name in ("aek-model-routing", "model-routing"):
        shown = cli("skills", "read", name)
        assert shown["installed"] is False
        assert shown["text"] == installation.asset("skills/model-routing/SKILL.md")
    assert cli("skills", "read", "aek-project-context")["installed"] is True
    assert "No bundled skill" in cli("skills", "read", "missing", status=2)
    (tmp_path / ".claude/skills/aek-project-context/SKILL.md").rename(tmp_path / "moved.md")
    assert cli("skills", "read", "aek-project-context")["installed"] is False
    (tmp_path / "moved.md").rename(tmp_path / ".claude/skills/aek-project-context/SKILL.md")
    scopes = {row["id"]: row["installation_scope"] for row in skill_registry.canonical()}
    assert scopes["aek-project-context"] == "generated project" and scopes["aek-model-routing"] == "on demand"
    assert scopes["aek-literature-review"] == "generated project for ml-research"

    config = tmp_path / core.CONFIG
    original = config.read_text(encoding="utf-8")
    for value in ('["unknown"]', '["model-routing", "aek-model-routing"]', '"model-routing"', "[1]"):
        config.write_text(f"{original}skills = {value}\n", encoding="utf-8")
        cli("validate", status=2)
    config.write_text(f'{original}skills = ["model-routing"]\n', encoding="utf-8")
    assert cli("init", "--no-central")["files"][".claude/skills/aek-model-routing/SKILL.md"] == "created"
    assert path.is_file() and cli("validate")["valid"] and cli("skills", "read", "model-routing")["installed"]

    # Leaving the list again keeps the file: AEK never removes a skill on its own.
    config.write_text(original, encoding="utf-8")
    assert cli("validate")["valid"] and path.is_file()
    rows = {row["path"]: row["state"] for row in cli("upgrade")["inventory"]}
    assert rows[".claude/skills/aek-model-routing/SKILL.md"] == "obsolete"


def test_setup_accepts_optional_skills(tmp_path):
    installation.init(tmp_path, skills=["aek-learning-mode"], providers=["claude"])
    assert settings(tmp_path)["project"]["skills"] == ["learning-mode"]
    assert (tmp_path / ".claude/skills/aek-learning-mode/SKILL.md").is_file()
    with pytest.raises(Error, match="Existing settings differ"):
        installation.init(tmp_path, skills=["usage-audit"])


def test_every_skill_the_workflow_names_can_be_read():
    named = {row["skill"] for row in workflow_modules.catalog()["modules"].values()}
    named |= {f"aek-{name}" for name in orchestration.ROLES.values()}
    for path in installation.ASSETS.joinpath("skills").iterdir():
        text = path.joinpath("SKILL.md").read_text(encoding="utf-8")
        named |= set(re.findall(r"aek skills read (aek-[a-z-]+)", text))
        if path.name in installation.DEFAULT:
            direct = set(re.findall(r"(?<!read )aek-([a-z-]+)", text)) - {path.name}
            assert direct <= set(installation.DEFAULT), path.name
    assert installation.skill_names(sorted(named))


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
