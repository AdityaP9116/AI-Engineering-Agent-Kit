"""Offline management and recovery against isolated homes and checkouts."""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from aek import installation, project_registry, project_upgrade, user_config, workflow
from aek.cli import main
from aek.core import Store, get, put, settings


def cli(root, capsys, *args, error=None):
    code = main(["--root", str(root), *args])
    report = capsys.readouterr()
    if error:
        assert code != 0 and error in report.err
        return report.err
    assert code == 0, report.err or report.out
    return json.loads(report.out)


def apply(root, capsys, *args):
    preview = cli(root, capsys, *args)
    return cli(root, capsys, *args, "--approve", preview["digest"])


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "central"
    monkeypatch.setenv("AEK_HOME", str(path))
    return path


def checkout(path, *, remote=None, project="example"):
    path.mkdir()
    if remote:
        git(path, "init", "-q")
        git(path, "remote", "add", "origin", remote)
    installation.init(path, key=project)
    return path


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)


def test_defaults_are_opt_in_management_and_snapshotted(home, tmp_path, capsys):
    previous = checkout(tmp_path / "existing")
    config = previous / ".aek/project.toml"
    before = config.read_bytes()
    assert not cli(previous, capsys, "config", "show")["configured"]
    assert cli(previous, capsys, "projects", "list") == [] and not home.exists()
    args = ("config", "set", "--profile", "ai-kernels", "--provider", "codex", "--mode", "economy",
            "--focused", "900")
    assert not cli(previous, capsys, *args)["applied"] and not home.exists()
    assert apply(previous, capsys, *args)["applied"]
    assert config.read_bytes() == before
    explanation = cli(previous, capsys, "config", "explain")["effective"]
    assert explanation["mode"] == {"value": "balanced", "source": "project"}
    comparison = cli(previous, capsys, "config", "explain", "--compare-user-defaults")
    assert comparison["effective"]["mode"] == {"value": "balanced", "source": "project"}
    assert comparison["overridden_user_defaults"]["mode"] == "economy"
    assert explanation["providers"]["value"] == ["codex", "claude"]
    assert explanation["focused"]["source"] == "mode-default"
    assert explanation["notion_mcp"] == {"value": False, "source": "project"}

    fresh = tmp_path / "fresh"
    fresh.mkdir()
    config = cli(fresh, capsys, "config", "explain")["effective"]
    assert config["profile"] == {"value": "ai-kernels", "source": "user"}
    assert cli(fresh, capsys, "config", "explain", "--mode", "balanced")["effective"]["mode"]["source"] == "cli"
    preview = cli(fresh, capsys, "init", "--dry-run")
    cli(fresh, capsys, "init", "--approve-init", preview["digest"])
    assert settings(fresh)["context"] == {"focused": 900}
    assert settings(fresh)["project"]["profile"] == "ai-kernels"
    assert not (fresh / "CLAUDE.md").exists()
    assert (fresh / ".agents/skills/aek-benchmark-kernel/SKILL.md").is_file()

    ml = tmp_path / "research"
    ml.mkdir()
    cli(ml, capsys, "init", "--profile", "ml-research", "--provider", "claude", "--no-central")
    assert settings(ml)["project"]["mode"] == "balanced"
    assert (ml / ".claude/skills/aek-ml-experiment/SKILL.md").is_file()
    assert not (ml / ".agents").exists()


def test_consolidated_status_only_reports_verified_checkout_summaries(home, tmp_path, capsys):
    root = checkout(tmp_path / "registered", project="registered")
    other = checkout(tmp_path / "other", project="other")
    apply(root, capsys, "projects", "register", str(root))
    apply(other, capsys, "projects", "register", str(other))
    with Store(root).transaction() as conn:
        workflow.create(conn, "blocked", "Determine current scope", ["pass"], {})
        workflow.advance(conn, root, "blocked", "block", {"reason": "Need reviewed scope"})
        for index in range(12):
            workflow.create(conn, f"task-{index}", f"Review fixture {index}", ["pass"], {})
    with Store(other).transaction() as conn:
        workflow.create(conn, "unrelated", "Unrelated fixture", ["pass"], {})
    result = cli(root, capsys, "projects", "status", "registered", "--tasks")
    work = result["work"]
    assert work["project"] == result["observed"]["project_id"] == "registered"
    assert len(work["tasks"]) == 12 and work["omitted_tasks"] == 1
    assert "unrelated" not in json.dumps(work)
    assert "history" not in json.dumps(work["tasks"])
    assert all(item["readiness"]["qualification"] == "not-qualified" for item in work["integrations"])
    listed = cli(other, capsys, "projects", "status", "other", "--tasks")
    assert [row["id"] for row in listed["work"]["tasks"]] == ["unrelated"]
    project_file = root / ".aek/project.toml"
    current = project_file.read_bytes()
    project_file.write_bytes(current.replace(b'"registered"', b'"changed"'))
    mismatch = cli(root, capsys, "projects", "status", "registered", "--tasks")
    assert mismatch["observed"]["state"] == "identity-mismatch" and "work" not in mismatch


@pytest.mark.parametrize("profile", ["ai-kernels", "ml-research", "robotics", "general"])
def test_recommended_template_uses_the_existing_preview(home, tmp_path, capsys, profile):
    from aek import workflow_modules

    root = tmp_path / profile
    root.mkdir()
    catalog = cli(root, capsys, "profile", "list")
    template = catalog["templates"][profile]
    assert set(template["modules"]) <= workflow_modules.MODULES.keys()
    assert set(template["recipes"]) <= workflow_modules.RECIPES.keys()
    args = ("init", "--profile", profile, "--register", "--no-notion-mcp")
    preview = cli(root, capsys, *args, "--dry-run")
    assert preview["project"]["profile"] == profile and not (root / ".aek").exists()
    cli(root, capsys, *args, "--approve-init", preview["digest"])
    assert cli(root, capsys, "projects", "status", preview["project"]["id"], "--tasks")["work"]["tasks"] == []
    assert (root / ".agents/skills/aek-engineering-workflow/SKILL.md").is_file()


def test_portable_preferences_and_stale_approval(home, tmp_path, capsys):
    first = cli(tmp_path, capsys, "config", "set", "--mode", "economy")
    apply(tmp_path, capsys, "config", "set", "--mode", "deep-research")
    cli(tmp_path, capsys, "config", "set", "--mode", "economy", "--approve", first["digest"], error="current preview")
    portable = tmp_path / "transfer.json"
    portable.write_text(json.dumps(cli(tmp_path, capsys, "config", "export")), encoding="utf-8")
    apply(tmp_path, capsys, "config", "set", "--clear", "mode")
    assert apply(tmp_path, capsys, "config", "set", "--from", str(portable))["after"] == {"mode": "deep-research"}
    fake = "secret-" + "fixture-string"
    portable.write_text(json.dumps({"schema": 1, "defaults": {"token": fake}}), encoding="utf-8")
    assert fake not in cli(tmp_path, capsys, "config", "set", "--from", str(portable), error="Unknown user preferences")
    (home / "config.toml").write_text("schema = 99\n[defaults]\n", encoding="utf-8")
    cli(tmp_path, capsys, "config", "show", error="Unsupported user configuration")
    cli(tmp_path, capsys, "projects", "list", error="Unsupported user configuration")


def test_explicit_home_path_and_wsl_isolation(home, tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("AEK_HOME", "relative")
    cli(tmp_path, capsys, "config", "show", error="absolute local path")
    project = checkout(tmp_path / "git", remote="https://example.org/org/a.git")
    monkeypatch.setenv("AEK_HOME", str(project / "illegal"))
    cli(tmp_path, capsys, "config", "show", error="outside Git")
    standalone = checkout(tmp_path / "standalone")
    monkeypatch.setenv("AEK_HOME", str(standalone))
    cli(tmp_path, capsys, "config", "show", error="outside AEK projects")
    fresh = tmp_path / "prospective"
    fresh.mkdir()
    override = fresh / "central"
    monkeypatch.setenv("AEK_HOME", str(override))
    cli(fresh, capsys, "init", "--register", error="separate locations")
    assert not override.exists() and not (fresh / ".aek").exists()
    monkeypatch.setenv("AEK_HOME", str(home))
    monkeypatch.setattr(user_config.env, "active_kind", lambda: "wsl")
    monkeypatch.setattr(user_config.env, "storage", lambda *_: "windows-mount")
    cli(tmp_path, capsys, "projects", "list", error="native Linux AEK home")
    monkeypatch.setattr(user_config.env, "storage", lambda *_: "native")
    monkeypatch.setenv("WSL_DISTRO_NAME", "first")
    apply(tmp_path, capsys, "config", "set")
    monkeypatch.setenv("WSL_DISTRO_NAME", "second")
    cli(tmp_path, capsys, "projects", "list", error="another home, environment or schema")
    secret = "sk-" + "isolated-example-key"
    monkeypatch.setenv("WSL_DISTRO_NAME", secret)
    assert secret not in cli(tmp_path, capsys, "doctor", "--global", error="potential credential")


def test_management_refuses_linked_home(home, tmp_path, capsys):
    target = tmp_path / "other"
    target.mkdir()
    try:
        home.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Host denies symlink creation")
    cli(tmp_path, capsys, "config", "show", error="symlinks or reparse")
    cli(home, capsys, "init", "--no-central", error="symlinks or reparse")
    assert list(target.iterdir()) == []


def test_registration_move_refresh_and_unregister(home, tmp_path, capsys):
    upstream = "https://example.org/team/demo.git"
    project = checkout(tmp_path / "original", remote=upstream)
    other = checkout(tmp_path / "second", remote=upstream)
    mismatch = checkout(tmp_path / "mismatch", remote=upstream, project="different")
    registration = apply(project, capsys, "projects", "register", str(project))
    assert registration["project_id"] == "example" and registration["validated"]
    assert registration["last_validated"]
    cli(project, capsys, "projects", "register", str(mismatch), "--as", "mismatch",
        error="different project ID")
    second = apply(project, capsys, "projects", "register", str(other), "--as", "second")
    assert second["repository"] == registration["repository"]
    assert second["checkout"] != registration["checkout"]
    git(other, "remote", "set-url", "origin", "https://example.org/other-project.git")
    assert cli(project, capsys, "projects", "status", "second", "--inspect")["observed"]["state"] == "identity-mismatch"
    cli(project, capsys, "projects", "refresh", "second", error="identity changed")
    git(other, "remote", "set-url", "origin", upstream)
    cli(project, capsys, "projects", "move", "example", str(other), error="still exists")
    moved = tmp_path / "moved"
    project.rename(moved)
    status = cli(moved, capsys, "projects", "status", "example", "--inspect")
    assert status["observed"]["state"] == "unavailable-or-incompatible"
    apply(moved, capsys, "projects", "unavailable", "example")
    assert apply(moved, capsys, "projects", "move", "example", str(moved))["status"] == "active"
    assert apply(moved, capsys, "projects", "refresh", "example")["observed_at"]
    state = moved / ".aek/local/state.sqlite3"
    with Store(moved).transaction() as conn:
        put(conn, "phase", "historical", {"exists": True})
    apply(moved, capsys, "projects", "unregister", "example")
    assert state.is_file() and (moved / "AGENTS.md").is_file()
    with Store(moved).transaction(write=False) as conn:
        assert get(conn, "phase", "historical") == {"exists": True}
    summary = cli(moved, capsys, "doctor", "--global")
    assert [item["id"] for item in summary["registered"]] == ["second"]
    assert summary["catalog"]["environments"] == []


def test_combined_init_and_registration_is_preview_only(home, tmp_path, capsys):
    root = tmp_path / "new"
    root.mkdir()
    first = cli(root, capsys, "init", "--register", "--id", "new-project")
    assert first["dry_run"] and not home.exists() and not (root / ".aek").exists()
    result = cli(root, capsys, "init", "--register", "--id", "new-project", "--approve-init", first["digest"])
    assert result["central_registration"]["id"] == "new-project"
    assert cli(root, capsys, "projects", "list")[0]["checkout"] == str(root)


def test_diagnostic_observation_is_scoped_and_no_tools_launch(home, tmp_path, capsys, monkeypatch):
    root = checkout(tmp_path / "project", remote="https://example.org/demo")
    observed = project_registry.observe(root)
    with Store(root).transaction() as conn:
        put(conn, project_registry.env.KIND, "host", {
            "id": "host", "os": observed["environment"]["os"], "kind": observed["environment"]["kind"],
            "verified_at": "2000-01-01T00:00:00+00:00",
            "repository": {"identity": observed["repository"], "path": str(root)},
            "tools": {"graphify": {"state": "unsupported"}}, "integrations": {"graphify": "unverified"},
        })
    monkeypatch.setattr(project_registry.env, "tool", lambda *_: pytest.fail("Diagnostic launched a tool"))
    cli(root, capsys, "integrations", "--environment", "host", error="Choose --project")
    report = cli(root, capsys, "integrations", "--project", "--environment", "host")
    item = next(row for row in report["integrations"] if row["name"] == "graphify")
    assert item["availability"] == [{"id": "host", "fresh": False, "tool": "unsupported", "recorded": "unverified"}]
    assert item["readiness"]["local_executable"] == "not-inspected"
    assert report["canonical_skills"] and not home.exists()


def test_integration_readiness_keeps_configuration_and_availability_separate(
    home, tmp_path, capsys, monkeypatch,
):
    from aek import management_cli

    root = checkout(tmp_path / "project")
    config = root / ".aek/project.toml"
    with config.open("a", encoding="utf-8") as stream:
        stream.write("\n[intelligence]\ngraphify = true\n")
    monkeypatch.setattr(
        management_cli, "trusted_command",
        lambda name, _: "/mock/serena" if name == "serena" else None,
    )
    catalog = cli(root, capsys, "integrations")
    assert all(item["readiness"]["configuration"] == "not-observed"
               for item in catalog["integrations"])
    report = cli(root, capsys, "integrations", "--project")
    items = {row["name"]: row["readiness"] for row in report["integrations"]}
    assert items["graphify"]["configuration"] == "configured"
    assert items["graphify"]["local_executable"] == "missing"
    assert items["serena"]["configuration"] == "disabled"
    assert items["serena"]["local_executable"] == "available"
    assert items["notion-rest"]["configuration"] == "not-configured"
    assert items["notion-rest"]["authorization"] == "required"
    assert items["notion-rest"]["repository_lookup"] == "disabled"
    assert all(row["qualification"] == "not-qualified" for row in items.values())


def test_legacy_inventory_preserves_customizations_and_rejects_stale_plan(tmp_path, capsys):
    root = checkout(tmp_path / "project")
    extra = root / ".claude/skills/custom/SKILL.md"
    extra.parent.mkdir(parents=True)
    extra.write_text("Custom skill", encoding="utf-8")
    for name, value in (("AGENTS.md", b"User AGENTS\r\n"), ("CLAUDE.md", b"User CLAUDE\n"),
                        (".mcp.json", b'{"servers":{"custom":{}}}\n')):
        (root / name).write_bytes(value)
    with Store(root).transaction() as conn:
        conn.execute("DELETE FROM records WHERE kind=?", (project_upgrade.MANIFEST,))
    missing = root / ".agents/skills/aek-codebase-intelligence/SKILL.md"
    missing.unlink()
    plan = cli(root, capsys, "upgrade", "--dry-run")
    rows = {row["path"]: row["state"] for row in plan["inventory"]}
    assert rows["AGENTS.md"] == rows["CLAUDE.md"] == rows[".mcp.json"] == "user-owned"
    assert (root / ".aek/project.toml").is_file()
    assert plan["adopt"] and str(missing.relative_to(root).as_posix()) in plan["changes"]
    assert plan["digest"] == cli(root, capsys, "upgrade")["digest"]
    missing.write_bytes(b"local customization")
    cli(root, capsys, "upgrade", "--approve", plan["digest"], error="current preview")
    assert missing.read_bytes() == b"local customization"
    missing.unlink()
    result = apply(root, capsys, "upgrade")
    assert missing.is_file() and result["state"] == "applied"
    assert (root / "AGENTS.md").read_bytes() == b"User AGENTS\r\n"
    assert (root / "CLAUDE.md").read_bytes() == b"User CLAUDE\n"
    assert extra.read_text(encoding="utf-8") == "Custom skill"
    assert (root / ".mcp.json").read_bytes() == b'{"servers":{"custom":{}}}\n'
    assert cli(root, capsys, "upgrade", "--approve", result["id"])["already_applied"]


def test_upgrade_interruption_resume_and_rollback(tmp_path, capsys, monkeypatch):
    root = checkout(tmp_path / "project")
    original = (root / "AGENTS.md").read_bytes()
    missing = root / ".agents/skills/aek-codebase-intelligence/SKILL.md"
    missing.unlink()
    asset = installation.asset
    monkeypatch.setattr(installation, "asset", lambda name: asset(name) + "\nNew template.\n"
                        if name == "AGENTS.md" else asset(name))
    staged = cli(root, capsys, "upgrade")
    original_publish = project_upgrade._publish
    calls = []

    def interrupted(*args):
        if calls:
            raise OSError("fixture interruption")
        calls.append(True)
        original_publish(*args)

    monkeypatch.setattr(project_upgrade, "_publish", interrupted)
    cli(root, capsys, "upgrade", "--approve", staged["digest"], error="interrupted")
    _, = pending = cli(root, capsys, "upgrade", "history")
    assert pending[0]["state"] == "pending" and missing.is_file()
    cli(root, capsys, "upgrade", "--approve", "invalid", error="current preview")
    monkeypatch.setattr(project_upgrade, "_publish", original_publish)
    assert cli(root, capsys, "upgrade")["digest"] == staged["digest"]
    assert cli(root, capsys, "upgrade", "--approve", staged["digest"])["state"] == "applied"
    assert (root / "AGENTS.md").read_bytes().endswith(b"New template.\n")

    rollback = cli(root, capsys, "upgrade", "rollback", staged["digest"])
    with Store(root).transaction() as conn:
        put(conn, "memory-sample", "unrelated", {"still": "here"})
    modified = missing.read_bytes()
    missing.write_bytes(b"user work")
    cli(root, capsys, "upgrade", "rollback", staged["digest"], "--approve", rollback["digest"], error="current preview")
    assert cli(root, capsys, "upgrade", "rollback", staged["digest"])["blocked"]
    missing.write_bytes(modified)
    assert apply(root, capsys, "upgrade", "rollback", staged["digest"])["state"] == "applied"
    assert not missing.exists() and (root / "AGENTS.md").read_bytes() == original
    with Store(root).transaction(write=False) as conn:
        assert get(conn, "memory-sample", "unrelated") == {"still": "here"}


def test_concurrent_upgrade_is_idempotent(tmp_path, capsys):
    root = checkout(tmp_path / "project")
    (root / "CLAUDE.md").unlink()
    token = cli(root, capsys, "upgrade")["digest"]
    barrier = Barrier(2)

    def apply_same():
        barrier.wait(timeout=10)
        return project_upgrade.run(root, "upgrade", token)

    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = [pool.submit(apply_same) for _ in range(2)]
        results = [call.result(timeout=25) for call in pending]
    assert all(value["state"] == "applied" for value in results)
    assert sum(value.get("already_applied", False) for value in results) == 1
    assert len(cli(root, capsys, "upgrade", "history")) == 1


def test_partial_init_can_continue_from_fresh_preview(home, tmp_path, capsys, monkeypatch):
    root = tmp_path / "initializing"
    root.mkdir()
    first = cli(root, capsys, "init", "--dry-run")
    publish = installation.publish_bytes

    def interrupt_at_instructions(path, *args, **kwargs):
        if path.name == "AGENTS.md":
            raise OSError("fixture interruption")
        publish(path, *args, **kwargs)

    monkeypatch.setattr(installation, "publish_bytes", interrupt_at_instructions)
    cli(root, capsys, "init", "--approve-init", first["digest"], error="OSError")
    config = root / ".aek/project.toml"
    assert not config.exists() and not (root / "AGENTS.md").exists()
    assert not (root / ".aek/local/state.sqlite3").exists()
    monkeypatch.setattr(installation, "publish_bytes", publish)
    cli(root, capsys, "init", "--approve-init", first["digest"], error="current preview")
    fresh = cli(root, capsys, "init", "--dry-run")
    assert fresh["files"]["AGENTS.md"] == "create"
    cli(root, capsys, "init", "--approve-init", fresh["digest"])
    assert cli(root, capsys, "validate")["valid"] and not home.exists()
    original = config.read_bytes()
    config.write_bytes(original.replace(b"schema = 1", b"schema = 99", 1))
    cli(root, capsys, "upgrade", error="configuration schema")
    assert config.read_bytes() != original


def test_newer_manifest_and_case_collision_are_safe(tmp_path, capsys):
    root = checkout(tmp_path / "project")
    file = root / "CLAUDE.md"
    file.rename(root / "staging.md")
    (root / "staging.md").rename(root / "claude.md")
    inventory = cli(root, capsys, "upgrade", "inventory")
    row = next(row for row in inventory["files"] if row["path"] == "CLAUDE.md")
    assert row["state"] == "conflict"
    with Store(root).transaction() as conn:
        put(conn, project_upgrade.MANIFEST, "current", {"schema": 99}, replace=True)
    cli(root, capsys, "upgrade", error="Unsupported managed-file")
    cli(root, capsys, "init", error="Unsupported managed-file")
    assert (root / "claude.md").exists()
