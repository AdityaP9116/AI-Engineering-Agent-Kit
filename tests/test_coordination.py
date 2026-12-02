import copy
import json
import platform
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from aek import coordination, installation, workflow, workspace
from aek import environment_registry as env
from aek.cli import main
from aek.core import Error, Store, get, now, put, settings

PROJECT = "coordination-fixture"


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), "-c", "user.name=AEK Fixture", "-c", "user.email=fixture@example.invalid", *args],
        text=True, stderr=subprocess.PIPE,
    ).strip()


@pytest.fixture
def checkout(tmp_path):
    root = tmp_path / "source"
    root.mkdir()
    git(root, "init", "-q")
    (root / "approved.txt").write_text("base\n", encoding="utf-8")
    (root / ".gitignore").write_text("private.tmp\n", encoding="utf-8")
    installation.init(root, key=PROJECT)
    git(root, "add", "--", "approved.txt", ".gitignore")
    git(root, "commit", "-qm", "Fixture base")
    store = Store(root)
    with store.transaction() as conn:
        workflow.create(conn, "parent", "Coordinate a synthetic task", ["verified"], {"complexity": 1})
        workflow.advance(conn, root, "parent", "understand", {"scope": "One fixture file"})
        workflow.advance(conn, root, "parent", "diagnose", {
            "observation": "base text", "hypothesis": "replace base",
            "experiment": "check source", "result": "expected state", "evidence": "fixture commit",
        })
        workflow.advance(conn, root, "parent", "plan", {"steps": ["Edit only the approved file"]})
    return root


def observation(root, key="local", os_name=None, kind=None):
    return {
        "schema": 1, "id": key, "execution_host": key,
        "os": os_name or platform.system().lower(), "kind": kind or env.active_kind(),
        "os_version": "Fixture", "architecture": "x86_64", "resource_group": "laptop",
        "provenance": "local-probe", "verified_at": now(), "repository": env.repository(root, PROJECT),
        "tools": {name: {"state": "callable", "path": "/fixture/" + name, "version": "1.0", "reason": None}
                  for name in ("git", "python", "codex")},
        "integrations": {"serena": "configured"}, "cpu_count": 8, "memory_total_mib": 8192,
        "memory_available_mib": 4096, "credentials": {"notion_rest": False},
        "gpus": [{"slot": 0, "name": "Fixture GPU", "compute": "8.6", "total_mib": 8000, "used_mib": 1000}],
    }


def register(root, data=None):
    data = data or observation(root)
    with Store(root).transaction() as conn:
        return env.register(conn, PROJECT, data["id"], data, observed=True)


def contract(root):
    return {
        "task_id": "parent", "primary": "fixture-primary", "provider": "codex",
        "target": "local", "objective": "Change fixture text", "base": git(root, "rev-parse", "HEAD"),
        "scope": ["approved.txt"], "requirements": {"write": True, "tools": ["git"]},
        "acceptance": ["expected text"], "verification": ["Review the file and run fixture checks"],
        "deliverables": ["A commit"], "review": ["Confirm the changed path"],
    }


def approved(root, key="sample", data=None):
    register(root)
    cfg, state = settings(root), Store(root)
    with state.transaction() as conn:
        if data is None:
            data = contract(root)
        preview = coordination.propose(root, cfg, conn, key, data)
        assert preview["state"] == "recommended"
        assert not get(conn, coordination.KIND, key)
        result = coordination.propose(root, cfg, conn, key, data, preview["digest"])
        assert result["state"] == "approved"
    return result


def invoke(root, capsys, *args):
    assert main(["--root", str(root), *args]) == 0
    return json.loads(capsys.readouterr().out)


def test_probe_credential_presence_tool_paths_and_no_disclosure(checkout, monkeypatch):
    monkeypatch.setenv("AEK_NOTION_TOKEN", "ntn_synthetic_0123456789")
    monkeypatch.setattr(env, "trusted_command", lambda name, root: "/fixture/graphify" if name == "graphify" else None)
    calls = []

    def exercise(argv, root, **kwargs):
        assert not root.is_relative_to(checkout)
        calls.append((argv, kwargs))
        return 0, b"graphify 0.9.115"

    monkeypatch.setattr(env, "process", exercise)
    # Keep the actual Git repository inspection independent from the mocked version process.
    monkeypatch.setattr(env, "repository", lambda *_: {"project": PROJECT})
    snapshot = env.discover(checkout, PROJECT, "local", "laptop")
    assert snapshot["credentials"]["notion_rest"] is True
    assert snapshot["tools"]["graphify"]["state"] == "unsupported"
    assert snapshot["tools"]["claude"]["state"] == "not-installed"
    assert "ntn_synthetic" not in json.dumps(snapshot)
    assert calls == [(["/fixture/graphify", "--version"], {"timeout": 3, "env": {}})]


def test_tool_timeout_and_wsl_listing(checkout, monkeypatch):
    monkeypatch.setattr(env, "trusted_command", lambda name, root: "/fixtures/" + name)

    def output(argv, root, **kwargs):
        assert kwargs["timeout"] in {3, 5}
        if argv[1] == "--version":
            raise subprocess.TimeoutExpired(argv, 3)
        assert argv[1] == "--list" and argv[-1] == "--quiet"
        return 0, ("Ubuntu\n" if "--running" in argv else "Ubuntu\ndocker-desktop\n").encode("utf-16-le")

    monkeypatch.setattr(env, "process", output)
    assert env.tool(checkout, "codex", "native")["reason"] == "TimeoutExpired"
    monkeypatch.setattr(env.platform, "system", lambda: "Windows")
    assert env.wsl_listing(checkout)["distributions"] == [
        {"name": "Ubuntu", "running": True}, {"name": "docker-desktop", "running": False},
    ]


def test_wsl_mapping_rejects_traversal_before_tool_execution(checkout, monkeypatch):
    monkeypatch.setattr(env, "active_kind", lambda: "wsl")

    def unexpected(*args, **kwargs):
        pytest.fail("Unsafe input reached a subprocess")

    monkeypatch.setattr(env, "process", unexpected)
    with pytest.raises(Error, match="project-relative"):
        env.mapped_checkout(checkout, r"C:\source\..\other", PROJECT)
    with pytest.raises(Error, match="absolute Windows"):
        env.mapped_checkout(checkout, r"\\server\share\fixture", PROJECT)


def test_registry_requires_valid_fresh_observations(checkout):
    stale = observation(checkout, "stale")
    stale["verified_at"] = (datetime.now(UTC) - timedelta(days=8)).isoformat()
    stale = register(checkout, stale)
    with Store(checkout).transaction() as conn:
        declared = env.register(conn, PROJECT, "manual", {"os": "linux", "kind": "remote", "resource_group": "other"})
    assert not env.fresh(declared) and not env.fresh(stale)
    choice = env.rank([declared, stale], PROJECT, {"tools": ["python"]})
    assert choice["state"] == "blocked" and choice["recommended"] is None
    invalid = observation(checkout, "invalid")
    invalid["credentials"]["notion_rest"] = "synthetic value"
    with pytest.raises(Error, match="booleans"):
        register(checkout, invalid)


def test_hard_requirements_score_and_shared_resources(checkout):
    native = register(checkout)
    peer = copy.deepcopy(native)
    win = copy.deepcopy(native)
    win.update(id="windows", os="windows")
    peer.update(id="ubuntu", os="linux", kind="wsl")
    for sample in (win, peer):
        sample["tools"]["nvcc"] = {"state": "callable"}
    request = {"os": "linux", "tools": ["nvcc"], "prefer": ["windows"], "gpu_compute": "8.6", "gpu_mib": 5000}
    result = env.rank([win, peer], PROJECT, request)
    assert result["recommended"] == "ubuntu" and not result["candidates"][1]["eligible"]
    contenders = [win, peer]
    win["os"] = "linux"
    assert env.rank(contenders, PROJECT, request)["recommended"] == "windows"
    assert env.rank(contenders, PROJECT, {"os": "linux"})["recommended"] == "ubuntu"
    allocated = {"target": {"resource_group": "laptop"}, "requirements": env.requirements({"gpu_mib": 3000})}
    result = env.rank(contenders, PROJECT, request, [allocated])
    assert result["state"] == "blocked"
    assert all("shared allocations" in " ".join(row["missing"]) for row in result["candidates"])
    assert env.rank([peer], PROJECT, {"integrations": ["serena:rust"]})["state"] == "blocked"
    peer["verification"]["serena:rust"] = {"at": now(), "state": "live-verified"}
    assert env.rank([peer], PROJECT, {"integrations": ["serena:rust"]})["state"] == "recommended"


def test_manual_resource_reservations_can_be_released(checkout):
    target = register(checkout)
    with Store(checkout).transaction() as conn:
        reserve = env.reserve(conn, "experiment", {"resource_group": "laptop", "memory_mib": 3500, "note": "External job"})
        assert env.rank([target], PROJECT, {"memory_mib": 1024}, [reserve])["state"] == "blocked"
        assert env.release(conn, "experiment")["state"] == "released"
        assert coordination._resource_claims(conn) == []
        assert env.rank([target], PROJECT, {"memory_mib": 1024})["state"] == "recommended"


def test_worktree_preview_conflict_and_approval(checkout, capsys):
    entry = approved(checkout)
    base = entry["base"]
    original = checkout / "approved.txt"
    original.write_text("user change\n", encoding="utf-8")
    preview = invoke(checkout, capsys, "workspace", "create", "sample")
    assert not Path(preview["path"]).exists()
    assert preview["base"] == base and preview["branch"] == "aek/sample"
    assert main(["--root", str(checkout), "workspace", "create", "sample", "--approve", "incorrect"]) == 2
    assert "digest" in capsys.readouterr().err
    git(checkout, "branch", "aek/sample", base)
    assert main(["--root", str(checkout), "workspace", "create", "sample", "--approve", preview["digest"]]) == 2
    assert "already exists" in capsys.readouterr().err
    assert original.read_text(encoding="utf-8") == "user change\n"


def test_git_lifecycle_handoff_and_review(checkout, capsys):
    assignment = approved(checkout)
    cfg, store = settings(checkout), Store(checkout)
    preview = invoke(checkout, capsys, "workspace", "create", "sample")
    destination = Path(preview["path"])
    # A configured checkout hook would write a marker if Git ran it.
    hooks = checkout / ".git" / "hooks"
    hook = hooks / "post-checkout"
    hook.write_text("#!/bin/sh\nprintf unexpected > hook-executed.txt\n", encoding="utf-8")
    hook.chmod(0o755)
    receipt = invoke(checkout, capsys, "workspace", "create", "sample", "--approve", preview["digest"])
    assert receipt["state"] == "ready" and not (destination / "hook-executed.txt").exists()
    assert git(checkout, "rev-parse", "HEAD") == assignment["base"]
    assert git(destination, "branch", "--show-current") == "aek/sample"
    with store.transaction() as conn:
        with pytest.raises(Error, match="Cannot return"):
            coordination.step(checkout, conn, "sample", "return", {})
        packet = coordination.handoff(checkout, cfg, conn, "sample")
        assert packet["native_launch"]["manual"] and packet["native_launch"]["cwd"] == str(destination)
        assert not get(conn, "handoff", "sample")
        coordination.handoff(checkout, cfg, conn, "sample", "Fixture recipient acknowledged")
        coordination.step(checkout, conn, "sample", "confirm", {"evidence": "Synthetic implementation started"})
    (destination / "outside.txt").write_text("not approved\n", encoding="utf-8")
    git(destination, "add", "outside.txt")
    git(destination, "commit", "-qm", "Outside scope")
    with store.transaction() as conn, pytest.raises(Error, match="outside approved scope"):
        coordination.step(checkout, conn, "sample", "return", {"commit": git(destination, "rev-parse", "HEAD")})
    git(destination, "rm", "outside.txt")
    (destination / "approved.txt").write_text("fixture result\n", encoding="utf-8")
    git(destination, "add", "approved.txt")
    git(destination, "commit", "-qm", "Scoped result")
    head = git(destination, "rev-parse", "HEAD")
    with store.transaction() as conn:
        result = coordination.step(checkout, conn, "sample", "return", {
            "commit": head, "behavior": "Updates only fixture text", "tests": ["Source text check"],
            "criteria": {"expected text": {"passed": True, "evidence": "Read approved.txt"}},
        })
        assert result["result"]["changed_files"] == ["approved.txt"]
        coordination.step(checkout, conn, "sample", "verify", {"reviewer": "fixture", "evidence": "Confirmed text"})
        coordination.step(checkout, conn, "sample", "integrate", {"commit": head, "approved_by": "fixture owner"})
        exported = coordination.export_assignment(conn, "sample")
        assert exported["digest"] == assignment["approval"]
    (destination / "private.tmp").write_text("keep me", encoding="utf-8")
    with pytest.raises(Error, match="ignored"):
        workspace.cleanup(store, checkout, "sample")
    assert (destination / "private.tmp").read_text(encoding="utf-8") == "keep me"
    (destination / "private.tmp").unlink()
    cleanup = invoke(checkout, capsys, "workspace", "cleanup", "sample")
    assert destination.is_dir()
    result = invoke(checkout, capsys, "workspace", "cleanup", "sample", "--approve", cleanup["digest"])
    assert result["state"] == "removed" and not destination.exists()
    assert git(checkout, "rev-parse", "refs/heads/aek/sample") == head
    assert (checkout / "approved.txt").read_text(encoding="utf-8") == "base\n"


@pytest.mark.parametrize("retained", ["unchanged", "legacy", "missing", "moved", "symbolic"])
def test_integration_after_clean_worktree_removal(checkout, capsys, retained):
    entry = approved(checkout)
    cfg, store = settings(checkout), Store(checkout)
    preview = invoke(checkout, capsys, "workspace", "create", "sample")
    directory = Path(preview["path"])
    invoke(checkout, capsys, "workspace", "create", "sample", "--approve", preview["digest"])
    with store.transaction() as conn:
        coordination.handoff(checkout, cfg, conn, "sample", "Fixture handoff received")
        coordination.step(checkout, conn, "sample", "confirm", {"evidence": "Fixture edit started"})

    (directory / "approved.txt").write_text("reviewed change\n", encoding="utf-8")
    git(directory, "add", "approved.txt")
    git(directory, "commit", "-qm", "Scoped change")
    head = git(directory, "rev-parse", "HEAD")
    with store.transaction() as conn:
        coordination.step(checkout, conn, "sample", "return", {
            "commit": head, "behavior": "Edited the assigned file", "tests": ["Read approved.txt"],
            "criteria": {"expected text": {"passed": True, "evidence": "Reviewed expected text"}},
        })
        coordination.step(checkout, conn, "sample", "verify", {"reviewer": "fixture", "evidence": "Reviewed the diff"})
    cleanup = invoke(checkout, capsys, "workspace", "cleanup", "sample")
    receipt = invoke(checkout, capsys, "workspace", "cleanup", "sample", "--approve", cleanup["digest"])
    assert receipt["state"] == "removed" and not directory.exists()

    if retained == "unchanged":
        # A replacement object should never change the evidence for the reviewed commit ID.
        git(checkout, "replace", head, entry["base"])
    elif retained == "legacy":
        with store.transaction() as conn:
            receipt.pop("removed_head")
            put(conn, workspace.KIND, "sample", receipt, replace=True)
    elif retained == "missing":
        git(checkout, "branch", "--move", "aek/sample", "preserved-review")
        git(checkout, "tag", "aek/sample", head)
    elif retained == "moved":
        git(checkout, "branch", "preserved-review", head)
        git(checkout, "update-ref", "refs/heads/aek/sample", entry["base"], head)
    elif retained == "symbolic":
        git(checkout, "branch", "preserved-review", head)
        git(checkout, "symbolic-ref", "refs/heads/aek/sample", "refs/heads/preserved-review")
    assert git(checkout, "cat-file", "-t", head) == "commit"

    approval = {"commit": head, "approved_by": "fixture owner"}
    if retained in {"unchanged", "legacy"}:
        if retained == "unchanged":
            with pytest.raises(Error, match="changed-file list"), store.transaction() as conn:
                task = get(conn, coordination.KIND, "sample")
                task["result"]["changed_files"] = []
                put(conn, coordination.KIND, "sample", task, replace=True)
                coordination.step(checkout, conn, "sample", "integrate", approval)
        with store.transaction() as conn:
            result = coordination.step(checkout, conn, "sample", "integrate", approval)
        assert result["state"] == "integration-approved"
        assert result["result"]["changed_files"] == ["approved.txt"]
        assert git(checkout, "rev-parse", "refs/heads/aek/sample") == head
    else:
        with store.transaction() as conn, pytest.raises(Error, match="Retained branch"):
            coordination.step(checkout, conn, "sample", "integrate", approval)
        with store.transaction(write=False) as conn:
            assert get(conn, coordination.KIND, "sample")["state"] == "verified"
    assert git(checkout, "rev-parse", "HEAD") == entry["base"]
    assert not directory.exists()


@pytest.mark.parametrize("changed_identity", [False, True])
def test_read_only_review_separates_attestation_and_repository_check(checkout, changed_identity):
    data = contract(checkout) | {"scope": [], "requirements": {"write": False, "tools": ["git"]}}
    entry = approved(checkout, data=data)
    cfg, store = settings(checkout), Store(checkout)
    with store.transaction() as conn:
        coordination.handoff(checkout, cfg, conn, "sample", "Read-only handoff received")
        coordination.step(checkout, conn, "sample", "confirm", {"evidence": "Operator reports read-only work"})
        coordination.step(checkout, conn, "sample", "return", {
            "commit": entry["base"], "behavior": "Read pinned source", "tests": ["Reviewed the approved Git object"],
            "criteria": {"expected text": {"passed": True, "evidence": "Reported result at pinned commit"}},
        })
    git(checkout, "commit", "--allow-empty", "-qm", "Advance the shared checkout")
    actual_head = git(checkout, "rev-parse", "HEAD")
    assert actual_head != entry["base"]
    evidence = {"reviewer": "fixture", "evidence": "Reviewed operator report"}
    if changed_identity:
        git(checkout, "remote", "add", "origin", "https://example.invalid/different-project.git")
        with store.transaction() as conn, pytest.raises(Error, match="approved repository"):
            coordination.step(checkout, conn, "sample", "verify", evidence)
        with store.transaction(write=False) as conn:
            assert get(conn, coordination.KIND, "sample")["state"] == "results-returned"
        return

    with store.transaction() as conn:
        evidence |= {"contribution": "useful", "contribution_evidence": "Reviewed the pinned result"}
        verified = coordination.step(checkout, conn, "sample", "verify", evidence)
        report = coordination.report(conn, "sample")["report"]
        from aek.orchestration_outcomes import task_activity

        activity = task_activity(checkout, cfg, conn, entry["task_id"])
    review = verified["review_result"]
    assert verified["state"] == "verified"
    assert review["execution_attestation"] == "operator-attested"
    assert review["repository_verification"] == {
        "identity": entry["repository"], "approved_commit": entry["base"], "observed_head": actual_head,
    }
    assert report["review_result"] == review
    assert activity["assignments"][0]["contribution"] == "useful"
    assert activity["assignments"][0]["recommendation"] is None
    assert activity["assignments"][0]["native_session"] is None
    assert verified["result"]["changed_files"] == []


def test_provider_adapters_and_model_router_are_independent(checkout):
    files = installation.adapter_files(settings(checkout)["project"])
    codex = files[".agents/skills/aek-environment-coordination/SKILL.md"]
    claude = files[".claude/skills/aek-environment-coordination/SKILL.md"]
    assert codex == claude and files["CLAUDE.md"].startswith("@AGENTS.md")
    request = approved(checkout)
    assert request["model_tier"] == "LIGHTWEIGHT" and request["target"]["id"] == "local"
    with Store(checkout).transaction() as conn, pytest.raises(Error, match="already exists"):
        coordination.propose(checkout, settings(checkout), conn, "sample", contract(checkout))
