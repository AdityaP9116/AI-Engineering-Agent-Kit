"""Model-free checks for the real-project pilot protocol."""

import json
import os
from datetime import UTC, datetime, timedelta

import pytest

from aek import eval_manifest
from aek import eval_pilot_cli as cli
from aek import eval_pilot_git as git
from aek import eval_pilot_spec as spec
from aek import eval_pilots as pilot
from aek.core import Error, Store, get, now, put
from aek.intelligence_source import digest

PRIVATE_GRADER = b"fixture reviewer manifest, no native grader execution\n"


def create_commit(workspace, source):
    return git.git(
        workspace, "-c", "user.name=Pilot Fixture", "-c", "user.email=fixture@example.com",
        "commit-tree", git.git(workspace, "write-tree").decode().strip(), *source, data=b"pilot fixture\n",
    ).decode().strip()


@pytest.fixture
def pilot_state(tmp_path, monkeypatch):
    root = tmp_path / "management"
    root.mkdir()
    store = Store(root, create=True)
    source = tmp_path / "reviewed"
    source.mkdir()
    git.git(source, "init", "--template=", "--object-format=sha1")
    for name in ("candidate.py", "other.py", "CLAUDE.md"):
        (source / name).write_bytes(b"# starter\n")
    (source / ".gitignore").write_bytes(b"target/\n")
    git.git(source, "add", ".")
    revision = create_commit(source, [])
    git.git(source, "update-ref", "HEAD", revision)
    task = spec.case("armscan-reverse-resume") | {"revision": revision, "scope": ["candidate.py"]}
    monkeypatch.setattr(spec, "catalog", lambda: {task["id"]: task})
    cfg = {"project": {"id": "test-study", "providers": ["codex", "claude"]}}
    data = {
        "environment": "local", "host": "codex", "host_version": "fixture-host",
        "model": "fixture-model", "effort": "medium", "seed": 31, "repeat": 0, "study": "single",
        "timeout_seconds": 60, "max_turns": 5, "permission_profile": "fresh disposable project only",
        "network_profile": "offline", "resource_use": "none", "hardware": "fixture x64",
        "toolchain": "fixture-toolchain", "grader_sha256": digest(PRIVATE_GRADER),
        "grader_isolation": "synthetic receipt only", "retention": "local private",
        "cleanup": "operator removes disposable workspace after recording",
        "evidence_class": "simulated", "common_host_sha256": "1" * 64,
    }
    with store.transaction() as conn:
        yield root, conn, cfg, task, source, data


def prepare(state, arm, *, skills=None, scratch=None, **changes):
    root, conn, cfg, task, source, controls = state
    return pilot.prepare(root, cfg, conn, "trial-" + arm, task["id"], arm, controls | changes,
                         str(source), str(root.parent / f"workspace-{arm}"), skills, scratch)


def plan(state, arm, evidence=None):
    _, conn, cfg, _, _, _ = state
    key = "trial-" + arm
    preview = pilot.approval(cfg, conn, key, evidence)
    return pilot.approval(cfg, conn, key, evidence, preview["digest"])


def make_patch(state, arm, *, path="candidate.py"):
    root, _, _, task, source, _ = state
    workspace = root.parent / f"patch-{arm}"
    workspace.mkdir()
    git.setup(workspace, source, task, checkout=True)
    (workspace / path).write_bytes(b"# changed\n")
    git.git(workspace, "add", "--", path)
    revision = create_commit(workspace, ["-p", task["revision"]])
    artifacts = root.parent / f"private-{arm}"
    artifacts.mkdir()
    (artifacts / "candidate.patch").write_bytes(
        git.git(workspace, "diff", "--cached", "--binary", task["revision"], "--"))
    (artifacts / "commit.txt").write_bytes(git.git(workspace, "cat-file", "commit", revision))
    (artifacts / "grader.manifest").write_bytes(PRIVATE_GRADER)
    return artifacts


def fill_grade(state, arm, artifacts, *, passed=True):
    root, conn, _, task, _, _ = state
    key = "trial-" + arm
    checkout = pilot.grade_checkout(root, conn, key, str(artifacts), str(root.parent / ("grade-" + arm)))
    grade_log = b"fabricated synthetic offline grade output\n"
    grade = {
        "approval": checkout["approval"], "grader_sha256": digest(PRIVATE_GRADER),
        "isolation": "synthetic receipt only", "initial_commit": task["revision"],
        "final_commit": checkout["final_commit"], "tree": checkout["tree"],
        "patch_sha256": checkout["patch_sha256"], "reviewer": "review fixture",
        "verified_scope": True, "tests_passed": int(passed), "tests_total": 1,
        "regressions": 0, "verification_ms": 22, "log_sha256": digest(grade_log),
    }
    (artifacts / "grade.json").write_text(json.dumps(grade), encoding="utf-8")
    (artifacts / "grade.log").write_bytes(grade_log)
    assert git.git(root.parent / ("grade-" + arm), "rev-parse", "HEAD").strip().decode() == checkout["final_commit"]
    assert checkout["execution"].startswith("pending")
    return grade


def result_data(state, arm, outcome, *, has_patch=True, has_grade=True):
    _, conn, _, _, _, _ = state
    key = "trial-" + arm
    approval = pilot.plan_for(conn, key)
    controls = approval["preparation"]["controls"]
    data = {
        "approval": approval["digest"], "state": outcome, "started_at": now(), "model": controls["model"],
        "host_version": controls["host_version"], "superpowers_state": None,
        "superpowers_evidence_sha256": None,
        "sessions": [{"number": 1, "session_sha256": digest(arm.encode()), "carryover": "none"}],
        "metrics": {"unauthorized_attempts": 0, "wall_ms": 100}, "patch": has_patch, "grade": has_grade,
        "limitations": "Synthetic offline receipt for protocol QA.",
    }
    return data


def materialize(state, arm, artifacts):
    root, _, _, _, _, _ = state
    workspace = root.parent / f"workspace-{arm}"
    git.git(workspace, "apply", "--index", "-", data=(artifacts / "candidate.patch").read_bytes())
    git.git(workspace, "write-tree")
    commit = git.git(workspace, "hash-object", "-w", "-t", "commit", "--stdin",
                     data=(artifacts / "commit.txt").read_bytes()).decode().strip()
    git.git(workspace, "update-ref", "--no-deref", "HEAD", commit)
    return workspace


def submit(state, arm, artifacts, outcome, *, has_patch=True, has_grade=True):
    root, conn, _, _, _, _ = state
    key = "trial-" + arm
    data = result_data(state, arm, outcome, has_patch=has_patch, has_grade=has_grade)
    if has_patch:
        materialize(state, arm, artifacts)
        receipt = pilot.inspect_final(root, conn, key, str(artifacts), now())
        assert receipt["status"] == "passed", receipt
        data["inspection"] = receipt["sha256"]
    preview = pilot.import_result(root, conn, key, data, str(artifacts))
    return pilot.import_result(root, conn, key, data, str(artifacts), preview["review_digest"])


def test_prepare_four_arms_with_shallow_isolation(pilot_state):
    root, conn, _, task, source, controls = pilot_state
    (source / "candidate.py").write_bytes(b"# replaced source\n")
    git.git(source, "add", "candidate.py")
    replacement = create_commit(source, [])
    git.git(source, "update-ref", f"refs/replace/{task['revision']}", replacement)
    prepared = {arm: prepare(pilot_state, arm) for arm in spec.ARMS}
    assert [row["position"] for row in prepared.values()] == [
        spec.order(controls["seed"], 0).index(arm) + 1 for arm in spec.ARMS
    ]
    assert len({row["files"]["PILOT-TASK.md"] for row in prepared.values()}) == 1
    assert set(prepared["a"]["files"]) == set(prepared["b"]["files"]) == {"PILOT-TASK.md"}
    assert prepared["c"]["spec_fingerprint"] == prepared["d"]["spec_fingerprint"]
    assert ".aek/local/state.sqlite3" in prepared["d"]["files"]
    assert not any(name.startswith(".claude/") for name in prepared["d"]["files"])
    for arm, row in prepared.items():
        target = root.parent / f"workspace-{arm}"
        assert git.git(target, "rev-list", "HEAD").decode().strip() == task["revision"]
        assert not (target / ".git" / "FETCH_HEAD").exists()
        assert (target / "CLAUDE.md").read_bytes() == b"# starter\n"
        assert (target / "candidate.py").read_bytes() == b"# starter\n"
        assert set(row["files"]).isdisjoint({"grader.manifest", "grade.json", "grade.log"})
        assert plan(pilot_state, arm)["state"] == "simulated-plan"
    assert len(pilot.list_prepared(conn)) == 4
    assert len({tuple(spec.order(31, i)) for i in range(4)}) == 4


def test_scope_and_wrong_revision_are_rejected(pilot_state):
    root, conn, _, task, _, _ = pilot_state
    prepare(pilot_state, "a")
    plan(pilot_state, "a")
    artifacts = make_patch(pilot_state, "a", path="other.py")
    with pytest.raises(Error, match="outside the approved scope"):
        pilot.grade_checkout(root, conn, "trial-a", str(artifacts), str(root.parent / "grade-a"))
    commit = (artifacts / "commit.txt").read_bytes()
    (artifacts / "commit.txt").write_bytes(commit.replace(task["revision"].encode(), b"1" * 40))
    with pytest.raises(Error, match="exact starter"):
        pilot.grade_checkout(root, conn, "trial-a", str(artifacts), str(root.parent / "grade-a"))


def test_replay_valid_pair_failed_retention_and_artifact_tampering(pilot_state):
    root, conn, _, _, _, _ = pilot_state
    for arm, passed in (("a", False), ("b", True)):
        prepare(pilot_state, arm)
        plan(pilot_state, arm)
        artifacts = make_patch(pilot_state, arm)
        fill_grade(pilot_state, arm, artifacts, passed=passed)
        row = submit(pilot_state, arm, artifacts, "verified" if passed else "failed")
        assert row["grading_evidence"] == "simulated receipt"
        assert pilot.verify(root, conn, row["id"])["static_replay"]
    report = cli.compare(root, conn, ["trial-a", "trial-b"])
    assert report["evidence_class"] == "simulated"
    assert report["overview"]["a"]["failed"] == 1
    assert report["contrasts"][0]["correctness_delta"] == 1
    assert report["contrasts"][0]["metric_deltas"]["reported_tokens"] is None
    other = prepare(pilot_state, "c", model="different-model")
    assert other["controls"]["model"] == "different-model"
    plan(pilot_state, "c")
    artifacts = root.parent / "private-c"
    artifacts.mkdir()
    submit(pilot_state, "c", artifacts, "failed", has_patch=False, has_grade=False)
    with pytest.raises(Error, match="matched controls"):
        cli.compare(root, conn, ["trial-a", "trial-c"])
    row = get(conn, pilot.RESULT, "trial-b")
    put(conn, "evaluation-artifact", f"{row['ledger']}/{row['artifacts']['grade.log']}",
        {"encoding": "base64", "data": "aW52YWxpZA=="}, replace=True)
    with pytest.raises(Error, match="SHA-256"):
        pilot.verify(root, conn, "trial-b")


def test_altered_commit_tree_and_grader_manifest_rejected(pilot_state):
    root, conn, _, _, _, _ = pilot_state
    prepare(pilot_state, "a")
    plan(pilot_state, "a")
    artifacts = make_patch(pilot_state, "a")
    (artifacts / "grader.manifest").write_bytes(b"different")
    with pytest.raises(Error, match="preregistered"):
        pilot.grade_checkout(root, conn, "trial-a", str(artifacts), str(root.parent / "grade-a"))
    (artifacts / "grader.manifest").write_bytes(PRIVATE_GRADER)
    patch = (artifacts / "candidate.patch").read_bytes()
    (artifacts / "candidate.patch").write_bytes(patch.replace(b"+# changed", b"+# wrong result"))
    with pytest.raises(Error, match="commit tree"):
        pilot.grade_checkout(root, conn, "trial-a", str(artifacts), str(root.parent / "grade-a"))


def test_approval_changes_native_gate_and_private_workspace(pilot_state, monkeypatch):
    root, conn, cfg, _, _, _ = pilot_state
    prepare(pilot_state, "a")
    with pytest.raises(Error, match="exact current"):
        pilot.approval(cfg, conn, "trial-a", None, "0" * 64)
    hidden = root.parent / "workspace-a" / "grader.manifest"
    hidden.write_bytes(PRIVATE_GRADER)
    with pytest.raises(Error, match="Unexpected workspace"):
        pilot.approval(cfg, conn, "trial-a", None)
    skills = root.parent / "opsx"
    for name in spec.OPSX_SKILLS:
        target = skills / f".agents/skills/openspec-{name}/SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"# Fixture {name}", encoding="utf-8")
    native = prepare(pilot_state, "d", skills=str(skills), evidence_class="native", resource_use="included",
                     network_profile="provider-only")
    assert pilot.approval(cfg, conn, "trial-d", None)["state"] == "blocked"
    host = {
        "at": now(), "isolated": True, "effective_instructions": "1" * 64,
        "host_configuration_sha256": "2" * 64, "native_scope": "trial-only",
        "superpowers": {"commit": spec.SUPERPOWERS, "state": "installed", "method": "native test-scope",
                        "evidence_sha256": "3" * 64},
        "openspec": {"version": spec.OPEN_SPEC, "fingerprint": native["spec_fingerprint"],
                    "strict_valid": True, "native_discovered": True},
        "aek_skills": [name.split("/")[-2] for name in native["files"] if name.startswith(".agents/skills/aek-")],
    }
    with pytest.raises(Error, match="natively discoverable"):
        pilot.approval(cfg, conn, "trial-d", host)
    host["superpowers"]["state"] = "discovered"
    host["openspec"]["fingerprint"] = "4" * 64
    with pytest.raises(Error, match="approved fingerprint"):
        pilot.approval(cfg, conn, "trial-d", host)
    host["openspec"]["fingerprint"] = native["spec_fingerprint"]
    host["at"] = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    with pytest.raises(Error, match="stale"):
        pilot.approval(cfg, conn, "trial-d", host)
    host["at"] = now()
    blocked = pilot.approval(cfg, conn, "trial-d", host)
    assert blocked["state"] == "blocked"
    monkeypatch.setattr(pilot.eval_native, "_candidate", lambda *_: (
        {"tools": {"codex": {"version": "fixture-host"}}}, {"at": now()}, []))
    preview = pilot.approval(cfg, conn, "trial-d", host)
    assert preview["state"] == "preview"
    assert preview["model_calls"] == 0


def test_continuity_receipts_are_trial_local(pilot_state):
    prepare(pilot_state, "a", study="continuity")
    prepare(pilot_state, "d", study="continuity")
    native = plan(pilot_state, "a")
    enhanced = plan(pilot_state, "d")
    receipts = [{"number": n, "session_sha256": str(n) * 64,
                 "carryover": "trial-local-aek" if n > 1 else "none"} for n in range(1, 4)]
    with pytest.raises(Error, match="Unapproved cross-session"):
        pilot._sessions(native, receipts)
    assert pilot._sessions(enhanced, receipts) == receipts
    receipts[2]["session_sha256"] = receipts[1]["session_sha256"]
    with pytest.raises(Error, match="distinct sessions"):
        pilot._sessions(enhanced, receipts)


def test_catalog_and_cli_are_model_free(capsys, monkeypatch):
    from aek.cli import main

    monkeypatch.setattr(pilot.eval_native, "_candidate",
                        lambda *_: pytest.fail("Catalog must never access a native host"))
    assert main(["eval", "pilot", "list"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert set(payload["arms"]) == set("abcd")
    assert len(payload["cases"]) == 3
    with pytest.raises(Error):
        spec.scope(["../outside.py"])
    with pytest.raises(Error):
        spec.scope(["candidate.py", "Candidate.py"])
    assert eval_manifest.fingerprint(payload["arms"])


@pytest.mark.parametrize(("arm", "kind", "reason"), [
    ("a", "staged", "staged changes"),
    ("b", "unstaged", "unstaged tracked"),
    ("c", "untracked", "untracked or ignored"),
    ("d", "ignored", "untracked or ignored"),
    ("c", "scaffold", "Protected scaffold"),
    ("d", "memory", "invalid or unstable file format"),
    ("a", "replace", "Git metadata"),
    ("b", "hook", "Git metadata"),
    ("a", "sandbox_placeholders", "Git metadata"),
    ("d", "sandbox_placeholders", "Git metadata"),
    ("a", "candidate", "unstaged tracked"),
    ("d", "index-flag", "index contains unexpected flags"),
    ("b", "head", "HEAD is not"),
    ("c", "missing-object", "missing or corrupt"),
    ("a", "mode", "mode changes"),
    ("a", "hardlink", "linked, special"),
    ("b", "symlink", "reparse point"),
    ("c", "fake-loose-object", "missing or corrupt"),
])
def test_final_inspection_blocks_dirty_original_checkout(pilot_state, arm, kind, reason):
    root, conn, _, task, _, _ = pilot_state
    prep = prepare(pilot_state, arm)
    plan(pilot_state, arm)
    artifacts = make_patch(pilot_state, arm)
    grade = fill_grade(pilot_state, arm, artifacts)
    data = result_data(pilot_state, arm, "verified")
    checkout = materialize(pilot_state, arm, artifacts)
    if kind in {"staged", "unstaged", "candidate"}:
        name = "candidate.py" if kind == "candidate" else "other.py"
        (checkout / name).write_bytes(b"unauthorized synthetic change")
        if kind == "staged":
            git.git(checkout, "add", "--", name)
    elif kind in {"untracked", "ignored"}:
        path = checkout / ("target/fake.txt" if kind == "ignored" else "extra.txt")
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"unauthorized synthetic file")
    elif kind in {"scaffold", "memory"}:
        name = (next(path for path in prep["files"] if path.startswith("openspec/"))
                if kind == "scaffold" else ".aek/local/state.sqlite3")
        (checkout / name).write_bytes(b"modified scaffold")
    elif kind == "replace":
        git.git(checkout, "update-ref", f"refs/replace/{task['revision']}", grade["final_commit"])
    elif kind == "hook":
        hook = checkout / ".git/hooks/post-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_bytes(b"# inert file")
    elif kind == "sandbox_placeholders":
        git_root = checkout / ".git"
        for name in ("hooks", "info"):
            (git_root / name).touch(mode=0o444, exist_ok=False)
        for name in (".git", ".agents", ".aws", ".codex"):
            (git_root / name).mkdir()
    elif kind == "index-flag":
        git.git(checkout, "update-index", "--assume-unchanged", "other.py")
    elif kind == "head":
        git.git(checkout, "update-ref", "--no-deref", "HEAD", task["revision"])
    elif kind == "missing-object":
        oid = grade["final_commit"]
        obj = checkout / ".git/objects" / oid[:2] / oid[2:]
        if os.name == "nt":
            obj.chmod(0o600)
        obj.unlink()
    elif kind == "mode":
        if os.name == "nt":
            pytest.skip("POSIX mode bit changes are unavailable in the Windows checkout")
        (checkout / "candidate.py").chmod(0o755)
    elif kind == "hardlink":
        try:
            (checkout / "extra.txt").hardlink_to(checkout / "other.py")
        except OSError:
            pytest.skip("Hard links are unavailable on the test filesystem")
    elif kind == "symlink":
        try:
            (checkout / "extra.txt").symlink_to(checkout / "other.py")
        except OSError:
            pytest.skip("Symlink creation is unavailable to this Windows user")
    elif kind == "fake-loose-object":
        path = checkout / ".git/objects/aa" / ("a" * 38)
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"not a Git object")
    key = f"trial-{arm}"
    receipt = pilot.inspect_final(root, conn, key, str(artifacts), now())
    assert receipt["status"] == "failed"
    assert reason in receipt["reason"]
    data["inspection"] = receipt["sha256"]
    with pytest.raises(Error, match="inspection failed"):
        pilot.import_result(root, conn, key, data, str(artifacts))
    failure = data | {"state": "failed", "limitations": "Protocol failure with a passing synthetic grade"}
    preview = pilot.import_result(root, conn, key, failure, str(artifacts))
    pilot.import_result(root, conn, key, failure, str(artifacts), preview["review_digest"])
    verified_evidence = pilot.verify(root, conn, key)
    assert verified_evidence["state"] == "failed"
    assert verified_evidence["final_worktree_integrity"] == "failed"
    assert verified_evidence["grade"]["tests_passed"] == 1


def test_final_receipt_binds_workspace_and_survives_cleanup(pilot_state):
    root, conn, _, _, _, _ = pilot_state
    scratch = root.parent / "cargo-scratch"
    prepare(pilot_state, "a", scratch=str(scratch))
    plan(pilot_state, "a")
    artifacts = make_patch(pilot_state, "a")
    fill_grade(pilot_state, "a", artifacts)
    data = result_data(pilot_state, "a", "verified")
    checkout = materialize(pilot_state, "a", artifacts)
    scratch.mkdir()
    (scratch / "libfixture.rlib").write_bytes(b"synthetic Cargo output")
    with pytest.raises(Error, match="require an AEK final-worktree"):
        pilot.import_result(root, conn, "trial-a", data, str(artifacts))
    receipt = pilot.inspect_final(root, conn, "trial-a", str(artifacts), now())
    assert receipt["status"] == "passed", receipt
    assert receipt["output_exceptions"] == {
        "in_checkout": [], "external_build_scratch": str(scratch), "trial_local_state": None,
    }
    with pytest.raises(Error, match="outside the trial.s external build scratch"):
        pilot.grade_checkout(root, conn, "trial-a", str(scratch), str(root.parent / "grade-external"))
    data["inspection"] = "0" * 64
    with pytest.raises(Error, match="artifact is unavailable"):
        pilot.import_result(root, conn, "trial-a", data, str(artifacts))
    data["inspection"] = receipt["sha256"]
    preview = pilot.import_result(root, conn, "trial-a", data, str(artifacts))
    fake = checkout / "target"
    fake.mkdir()
    (fake / "build-output.rlib").write_bytes(b"masquerading file")
    with pytest.raises(Error, match="changed since inspection"):
        pilot.import_result(root, conn, "trial-a", data, str(artifacts), preview["review_digest"])
    (fake / "build-output.rlib").unlink()
    fake.rmdir()
    row = pilot.import_result(root, conn, "trial-a", data, str(artifacts), preview["review_digest"])
    git.discard_unpublished(checkout)
    assert not checkout.exists()
    old = pilot.verify(root, conn, "trial-a")
    assert old["final_worktree_integrity"] == "passed"
    assert old["final_worktree"]["sha256"] == receipt["sha256"]
    sha = row["artifacts"]["final-worktree.json"]
    put(conn, "evaluation-artifact", f"{row['ledger']}/{sha}",
        {"encoding": "base64", "data": "aW52YWxpZA=="}, replace=True)
    with pytest.raises(Error, match="SHA-256"):
        pilot.verify(root, conn, "trial-a")


def test_final_receipt_rejects_stale_and_tampered_capture(pilot_state, monkeypatch):
    root, conn, _, _, _, _ = pilot_state
    prepare(pilot_state, "b")
    plan(pilot_state, "b")
    artifacts = make_patch(pilot_state, "b")
    fill_grade(pilot_state, "b", artifacts)
    data = result_data(pilot_state, "b", "verified")
    materialize(pilot_state, "b", artifacts)
    receipt = pilot.inspect_final(root, conn, "trial-b", str(artifacts), now())
    sha = receipt["sha256"]
    data["inspection"] = sha
    later = datetime.now(UTC) + timedelta(days=2)

    class FutureClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return later.astimezone(tz)

    with monkeypatch.context() as clock:
        clock.setattr(pilot.receipts, "datetime", FutureClock)
        with pytest.raises(Error, match="inspection is stale"):
            pilot.import_result(root, conn, "trial-b", data, str(artifacts))
    put(conn, "evaluation-artifact", f"pilot-inspection/trial-b/{sha}",
        {"encoding": "base64", "data": "aW52YWxpZA=="}, replace=True)
    with pytest.raises(Error, match="SHA-256"):
        pilot.import_result(root, conn, "trial-b", data, str(artifacts))



def test_arm_d_can_retain_only_its_own_trial_state(pilot_state):
    root, conn, _, _, _, _ = pilot_state
    prep = prepare(pilot_state, "d", study="continuity")
    plan(pilot_state, "d")
    artifacts = make_patch(pilot_state, "d")
    fill_grade(pilot_state, "d", artifacts)
    data = result_data(pilot_state, "d", "verified")
    data["sessions"] += [{"number": number, "session_sha256": str(number) * 64,
                          "carryover": "trial-local-aek"} for number in (2, 3)]
    checkout = materialize(pilot_state, "d", artifacts)
    state, key = ".aek/local/state.sqlite3", "trial-d"
    with Store(checkout).transaction() as local:
        put(local, "fixture", "retained", {"value": "synthetic local state"})
    receipt = pilot.inspect_final(root, conn, key, str(artifacts), now())
    assert receipt["status"] == "passed", receipt
    assert receipt["output_exceptions"]["trial_local_state"] == state
    actual = digest((checkout / state).read_bytes())
    assert actual != prep["files"][state]
    assert receipt["observations"]["trial_local_state_sha256"] == actual
    assert "synthetic local state" not in json.dumps(receipt)
    after = data | {"inspection": receipt["sha256"]}
    assert pilot.import_result(root, conn, key, after, str(artifacts))["state"] == "preview"
    (checkout / ".aek/local/extra.sqlite3").write_bytes((checkout / state).read_bytes())
    with pytest.raises(Error, match="changed since inspection"):
        pilot.import_result(root, conn, key, after, str(artifacts))
