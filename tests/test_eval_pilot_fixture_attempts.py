"""Fixture-only lifecycle controls on real pilot approvals and Store transactions."""

import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from aek import eval_pilot_fixture_attempts as fixture
from aek import eval_pilot_git as git
from aek import eval_pilot_spec as spec
from aek import eval_pilots as pilot
from aek.core import Error, Store, get, put, records
from aek.eval_offline_admission import Attempt


def setup(directory, arm="a"):
    parent = Path(directory)
    root = parent / "management"
    root.mkdir()
    store = Store(root, create=True)
    source = parent / "source"
    source.mkdir()
    git.git(source, "init", "--template=", "--object-format=sha1")
    (source / "candidate.py").write_text("# fixture starter\n", encoding="utf-8")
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
    prep = approved["preparation"]
    baseline = prep["worktree_baseline"]
    expect = Attempt(
        "1" * 40,
        "2" * 64,
        "attempt-1",
        "fixture-scope",
        tuple(baseline["identity"]),
        baseline["git_protected"],
        revision,
        tuple(task["scope"]),
        "maker",
        "reviewer",
        "3" * 64,
        "4" * 64,
    )
    return store, approved, expect


class FixtureAttempts(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store, self.plan, self.first = setup(self.directory.name)
        self.digest = self.plan["digest"]

    def offer(self, expect, predecessor=None, approve=None):
        return fixture.propose(
            self.store, "fixture", self.digest, expect, predecessor=predecessor, approve=approve
        )

    def admit(self, expect, predecessor=None):
        seal = self.offer(expect, predecessor)["seal"]
        return self.offer(expect, predecessor, seal)

    def rows(self, kind):
        with self.store.transaction(write=False) as conn:
            return records(conn, kind)

    def test_wrong_pins_exact_seal_and_duplicate(self):
        for change in (
            {"starter": "9" * 40},
            {"write_paths": ("wrong",)},
            {"checkout_identity": (0, 0)},
            {"protected_fingerprint": "8" * 64},
            {"reviewer": "  MAKER "},
        ):
            with self.subTest(change=change), self.assertRaises(Error):
                self.offer(replace(self.first, **change))
        with self.assertRaises(Error):
            fixture.propose(self.store, "fixture", "9" * 64, self.first)
        preview = self.offer(self.first)
        self.assertEqual(self.rows(fixture.ATTEMPT), [])
        changed = replace(self.first, patch_sha256="0" * 64)
        with self.assertRaisesRegex(Error, "exact current fixture expectation"):
            self.offer(changed, approve=preview["seal"])
        admitted = self.offer(self.first, approve=preview["seal"])
        self.assertEqual(admitted["state"], "pending")
        with self.assertRaisesRegex(Error, "already used"):
            self.offer(changed)
        self.assertEqual(self.rows(fixture.ATTEMPT), [admitted])
        self.assertEqual(self.rows(pilot.PLAN), [self.plan])
        self.assertEqual(self.rows(pilot.RESULT), [])

    def test_mutable_state_cannot_impersonate_simulated_plan(self):
        with self.store.transaction() as conn:
            put(conn, pilot.PLAN, "fixture", self.plan | {"state": "approved-manual"}, replace=True)
        with self.assertRaisesRegex(Error, "sealed arm-A offline simulated"):
            self.offer(self.first)
        self.assertEqual(self.rows(fixture.ATTEMPT), [])

    def test_other_simulated_arms_cannot_preview_or_write_fixture_attempts(self):
        for arm in ("b", "c"):
            with self.subTest(arm=arm), tempfile.TemporaryDirectory() as directory:
                store, plan, expected = setup(directory, arm)
                self.assertEqual(plan["state"], "simulated-plan")
                self.assertEqual(plan["preparation"]["arm"], arm)
                before = store.path.read_bytes()
                for approve in (None, "a" * 64):
                    with self.subTest(approve=approve), self.assertRaisesRegex(Error, "arm-A"):
                        fixture.propose(store, "fixture", plan["digest"], expected, approve=approve)
                self.assertEqual(store.path.read_bytes(), before)

    def test_model_calls_must_be_strict_integer_zero_to_preview_or_write(self):
        for calls in (False, 0.0, 1):
            with self.subTest(calls=calls):
                with self.store.transaction() as conn:
                    put(
                        conn,
                        pilot.PLAN,
                        "fixture",
                        self.plan | {"model_calls": calls},
                        replace=True,
                    )
                before = self.store.path.read_bytes()
                for approve in (None, "a" * 64):
                    with self.subTest(approve=approve), self.assertRaisesRegex(Error, "arm-A"):
                        self.offer(self.first, approve=approve)
                self.assertEqual(self.store.path.read_bytes(), before)

    def test_cancel_invalidates_older_replace_preview(self):
        first = self.admit(self.first)
        second = replace(self.first, attempt_id="attempt-2")
        stale = self.offer(second, "attempt-1")
        with self.assertRaisesRegex(Error, "current pending"):
            fixture.cancel(self.store, "fixture", "attempt-1", "0" * 64)
        cancelled = fixture.cancel(self.store, "fixture", "attempt-1", first["seal"])
        self.assertEqual(cancelled["state"], "cancelled")
        with self.assertRaisesRegex(Error, "exact current fixture expectation"):
            self.offer(second, "attempt-1", stale["seal"])
        admitted = self.admit(second, "attempt-1")
        self.assertEqual(self.rows(fixture.ATTEMPT), [cancelled, admitted])
        with self.assertRaisesRegex(Error, "current pending"):
            fixture.cancel(self.store, "fixture", "attempt-1", first["seal"])

    def test_two_replacements_only_one_commits(self):
        first = self.admit(self.first)
        offers = [replace(self.first, attempt_id=f"attempt-{n}") for n in (2, 3)]
        seals = [self.offer(expect, "attempt-1")["seal"] for expect in offers]
        barrier = Barrier(2, timeout=10)

        def cut(expect, seal):
            barrier.wait()
            try:
                return self.offer(expect, "attempt-1", seal)
            except Error as exc:
                return str(exc)

        with ThreadPoolExecutor(2) as workers:
            calls = [workers.submit(cut, expect, seal) for expect, seal in zip(offers, seals)]
            outcomes = [call.result(timeout=15) for call in calls]
        self.assertEqual(outcomes.count("Fixture predecessor is no longer current"), 1)
        (winner,) = [result for result in outcomes if isinstance(result, dict)]
        self.assertEqual(self.rows(fixture.ATTEMPT), [first | {"state": "superseded"}, winner])
        with self.store.transaction(write=False) as conn:
            self.assertEqual(
                get(conn, fixture.CURRENT, "fixture"), {"attempt": winner["expected"]["attempt_id"]}
            )

    def test_replacement_rolls_back_entire_transaction_if_pointer_write_fails(self):
        first = self.admit(self.first)
        second = replace(self.first, attempt_id="attempt-2")
        seal = self.offer(second, "attempt-1")["seal"]

        def fail_pointer(conn, kind, key, row, **options):
            if kind == fixture.CURRENT:
                raise Error("injected pointer write failure")
            return put(conn, kind, key, row, **options)

        with (
            patch.object(fixture, "put", side_effect=fail_pointer),
            self.assertRaisesRegex(Error, "injected pointer write failure"),
        ):
            self.offer(second, "attempt-1", seal)
        self.assertEqual(self.rows(fixture.ATTEMPT), [first])
        self.assertEqual(self.rows(fixture.CURRENT), [{"attempt": "attempt-1"}])
        self.assertEqual(self.offer(second, "attempt-1", seal)["state"], "pending")

    def test_cancel_and_replacement_cannot_both_win_same_preview(self):
        first = self.admit(self.first)
        second = replace(self.first, attempt_id="attempt-2")
        seal = self.offer(second, "attempt-1")["seal"]
        barrier = Barrier(2, timeout=10)

        def cancel_current():
            barrier.wait()
            try:
                return fixture.cancel(self.store, "fixture", "attempt-1", first["seal"])
            except Error:
                return None

        def replace_current():
            barrier.wait()
            try:
                return self.offer(second, "attempt-1", seal)
            except Error:
                return None

        with ThreadPoolExecutor(2) as workers:
            left = workers.submit(cancel_current)
            right = workers.submit(replace_current)
            cancelled, replaced = left.result(timeout=15), right.result(timeout=15)
        if cancelled is not None:
            self.assertIsNone(replaced)
            self.assertEqual(self.rows(fixture.ATTEMPT), [cancelled])
            self.assertEqual(cancelled["state"], "cancelled")
        else:
            self.assertIsNotNone(replaced)
            self.assertEqual(
                self.rows(fixture.ATTEMPT), [first | {"state": "superseded"}, replaced]
            )
