"""Model-free checks for scaffold pins from real simulated pilot approvals."""

import copy
import os
import stat
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from aek import eval_manifest as manifest
from aek import eval_pilot_git as git
from aek import eval_pilot_spec as spec
from aek import eval_pilots as pilot
from aek.core import Store, put
from aek.eval_native_lifecycle import AppServerStop
from aek.eval_offline_admission import (
    Attempt,
    LifecycleObservation,
    ReviewObservation,
    assess_fixture,
    assess_simulated_pilot_fixture,
)
from aek.intelligence_source import digest


def setup(directory, arm):
    parent = Path(directory)
    root = parent / "management"
    root.mkdir()
    store = Store(root, create=True)
    source = parent / "source"
    source.mkdir()
    git.git(source, "init", "--template=", "--object-format=sha1")
    (source / "candidate.py").write_text("# fixture starter\n", encoding="utf-8")
    (source / ".gitignore").write_text("*.ignored\n", encoding="utf-8")
    git.git(source, "add", ".")
    tree = git.git(source, "write-tree").decode().strip()
    revision = (
        git.git(
            source,
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.com",
            "commit-tree",
            tree,
            data=b"fixture base\n",
        )
        .decode()
        .strip()
    )
    git.git(source, "update-ref", "HEAD", revision)
    task = spec.case("armscan-reverse-resume") | {"revision": revision, "scope": ["candidate.py"]}
    cfg = {"project": {"id": "test-study", "providers": ["codex"]}}
    controls = {
        "environment": "local",
        "host": "codex",
        "host_version": "fixture-host",
        "model": "fixture-model",
        "effort": "medium",
        "seed": 31,
        "repeat": 0,
        "study": "single",
        "timeout_seconds": 60,
        "max_turns": 5,
        "permission_profile": "fixture",
        "network_profile": "offline",
        "resource_use": "none",
        "hardware": "fixture",
        "toolchain": "fixture",
        "grader_sha256": "2" * 64,
        "grader_isolation": "fixture",
        "retention": "fixture",
        "cleanup": "fixture",
        "evidence_class": "simulated",
        "common_host_sha256": "1" * 64,
    }
    with (
        patch.object(spec, "catalog", return_value={task["id"]: task}),
        store.transaction() as conn,
    ):
        pilot.prepare(
            root,
            cfg,
            conn,
            "fixture",
            task["id"],
            arm,
            controls,
            str(source),
            str(parent / "checkout"),
        )
        preview = pilot.approval(cfg, conn, "fixture", None)
    with (
        patch.object(spec, "catalog", return_value={task["id"]: task}),
        store.transaction() as conn,
    ):
        approved = pilot.approval(cfg, conn, "fixture", None, preview["digest"])
    return store, approved


class ScaffoldBridge(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store, self.plan = setup(directory.name, "a")
        self.seal = self.plan["digest"]
        prep = self.plan["preparation"]
        self.root = Path(prep["workspace"])
        self.source = Path(prep["source_cache"])
        self.scaffold = self.root / "PILOT-TASK.md"
        base = prep["task"]["revision"]
        # Materialize boring fixture work before marking the checkout stopped.
        (self.root / "candidate.py").write_text("# fixture candidate\n", encoding="utf-8")
        git.git(self.root, "add", "candidate.py")
        tree = git.git(self.root, "write-tree").decode().strip()
        self.candidate = (
            git.git(
                self.root,
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.com",
                "commit-tree",
                tree,
                "-p",
                base,
                data=b"stopped fixture result\n",
            )
            .decode()
            .strip()
        )
        git.git(self.root, "update-ref", "--no-deref", "HEAD", self.candidate)
        self.candidate_patch = git.git(self.root, "diff", "--binary", base, self.candidate)
        self.commit = git.git(self.root, "cat-file", "commit", self.candidate)
        pins = prep["worktree_baseline"]
        self.expect = Attempt(
            "1" * 40,
            "2" * 64,
            "attempt-1",
            "fixture-scope",
            tuple(pins["identity"]),
            pins["git_protected"],
            base,
            tuple(prep["task"]["scope"]),
            "maker",
            "reviewer",
            digest(self.candidate_patch),
            digest(self.commit),
        )
        self.lifecycle = LifecycleObservation(
            self.expect, "completed", AppServerStop("eof", 0), True
        )
        self.review = ReviewObservation(self.expect, "reviewer", True)

    def assess(self, *, seal=None, expected=None):
        expected = expected if expected is not None else self.expect
        native_git = git.git

        def instrument(root, *args, **kwargs):
            self.assertNotEqual(
                Path(root).resolve(), self.root.resolve(), "Git ran on stopped checkout"
            )
            return native_git(root, *args, **kwargs)

        with (
            patch.object(git, "git", side_effect=instrument),
            patch.object(
                pilot,
                "approval",
                side_effect=AssertionError("approval called during stopped inspection"),
            ),
        ):
            return assess_simulated_pilot_fixture(
                self.store,
                "fixture",
                self.seal if seal is None else seal,
                expected,
                replace(self.lifecycle, attempt=expected),
                replace(self.review, attempt=expected),
                patch=self.candidate_patch,
                commit=self.commit,
            )

    def test_clean_real_sealed_pilot_and_legacy_no_pins(self):
        with self.store.transaction(write=False) as conn:
            before = list(conn.execute("SELECT * FROM records ORDER BY kind, id"))
        result = self.assess()
        self.assertTrue(result.fixture_consistent, result.reason)
        self.assertEqual(result.replayed_commit, self.candidate)
        self.assertFalse(result.dispatch_authorized)
        self.assertRegex(result.worktree_sha256, r"^[0-9a-f]{64}$")
        legacy = assess_fixture(
            self.expect,
            self.lifecycle,
            self.review,
            stopped_checkout=self.root,
            trusted_starter_repo=self.source,
            patch=self.candidate_patch,
            commit=self.commit,
        )
        self.assertFalse(legacy.fixture_consistent)
        with self.store.transaction(write=False) as conn:
            self.assertEqual(list(conn.execute("SELECT * FROM records ORDER BY kind, id")), before)

    def test_one_byte_plus_same_size_and_mode_is_detected(self):
        original = self.scaffold.read_bytes()
        mode = self.scaffold.stat().st_mode
        self.scaffold.write_bytes(bytes([original[0] ^ 1]) + original[1:])
        self.assertEqual(self.scaffold.stat().st_mode, mode)
        self.assertEqual(self.scaffold.stat().st_size, len(original))
        self.assertFalse(self.assess().fixture_consistent)

    @unittest.skipIf(os.name == "nt", "Windows inspector has no POSIX file-mode claim")
    def test_observed_mode_change_is_detected_even_with_original_bytes(self):
        original = self.scaffold.read_bytes()
        mode = stat.S_IMODE(self.scaffold.stat().st_mode)
        self.scaffold.chmod(mode ^ stat.S_IXUSR)
        self.assertEqual(self.scaffold.read_bytes(), original)
        self.assertFalse(self.assess().fixture_consistent)

    def test_extra_ignored_file_and_empty_directory_are_rejected(self):
        extra = self.root / "extra.ignored"
        extra.write_bytes(b"invisible to ordinary git status")
        self.assertFalse(self.assess().fixture_consistent)
        extra.unlink()
        (self.root / "empty").mkdir()
        self.assertFalse(self.assess().fixture_consistent)

    def test_stale_seal_and_out_of_plan_scope_are_rejected(self):
        self.assertFalse(self.assess(seal="3" * 64).fixture_consistent)
        self.assertFalse(
            self.assess(expected=replace(self.expect, write_paths=("other.py",))).fixture_consistent
        )

    def test_no_mutable_preparation_or_plan_pin_substitutions(self):
        for variant in ("hash", "mode", "extra"):
            with self.subTest(variant=variant):
                changed = copy.deepcopy(self.plan)
                prep = changed["preparation"]
                if variant == "hash":
                    prep["files"]["PILOT-TASK.md"] = "0" * 64
                elif variant == "mode":
                    old = prep["worktree_baseline"]["scaffold_modes"]["PILOT-TASK.md"]
                    prep["worktree_baseline"]["scaffold_modes"]["PILOT-TASK.md"] = (
                        0o700 if old != 0o700 else 0o600
                    )
                else:
                    prep["files"]["extra.ignored"] = "0" * 64
                with self.store.transaction() as conn:
                    put(conn, pilot.PREP, "fixture", prep, replace=True)
                self.assertFalse(self.assess().fixture_consistent, "mutable PREP shortcut")
                with self.store.transaction() as conn:
                    put(conn, pilot.PLAN, "fixture", changed, replace=True)
                self.assertFalse(
                    self.assess().fixture_consistent, "mutated PLAN with original digest"
                )
                with self.store.transaction() as conn:
                    put(conn, pilot.PREP, "fixture", self.plan["preparation"], replace=True)
                    put(conn, pilot.PLAN, "fixture", self.plan, replace=True)

    def test_even_genuine_other_simulated_pilot_arm_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            other, other_plan = setup(directory, "b")
            result = assess_simulated_pilot_fixture(
                other,
                "fixture",
                other_plan["digest"],
                self.expect,
                self.lifecycle,
                self.review,
                patch=self.candidate_patch,
                commit=self.commit,
            )
            self.assertFalse(result.fixture_consistent)

    def test_even_rehashed_impossible_scaffold_pins_are_refused(self):
        for variant in ("hash", "mode", "extra"):
            with self.subTest(variant=variant):
                forged = copy.deepcopy(self.plan)
                prep = forged["preparation"]
                modes = prep["worktree_baseline"]["scaffold_modes"]
                if variant == "hash":
                    prep["files"]["PILOT-TASK.md"] = "0" * 64
                elif variant == "mode":
                    old = modes["PILOT-TASK.md"]
                    modes["PILOT-TASK.md"] = None if old is not None else 0o600
                else:
                    prep["files"]["extra.ignored"] = "0" * 64
                    modes["extra.ignored"] = modes["PILOT-TASK.md"]
                forged["digest"] = manifest.fingerprint(
                    {
                        key: value
                        for key, value in forged.items()
                        if key not in {"digest", "approved_at", "state", "model_calls"}
                    }
                )
                with self.store.transaction() as conn:
                    put(conn, pilot.PREP, "fixture", prep, replace=True)
                    put(conn, pilot.PLAN, "fixture", forged, replace=True)
                self.assertFalse(self.assess(seal=forged["digest"]).fixture_consistent)
