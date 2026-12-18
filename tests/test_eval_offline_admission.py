import os
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from aek.eval_native_lifecycle import AppServerStop, protected_fingerprint
from aek.eval_offline_admission import (
    Attempt,
    LifecycleObservation,
    ReviewObservation,
    assess_fixture,
)
from aek.eval_pilot_git import setup
from aek.eval_pilot_worktree import identity
from aek.intelligence_source import digest


class OfflineAdmission(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        self.source = base / "trusted-starter"
        self.source.mkdir()
        self.root = self.source
        self.git("init", "--template=", "--object-format=sha1")
        (self.root / "sample.txt").write_text("one\n")
        (self.root / "other.txt").write_text("original\n")
        self.git("add", ".")
        self.git("commit", "-m", "starter")
        self.starter = self.git("rev-parse", "HEAD").decode().strip()
        (self.root / ".gitignore").write_text("*.ignored\n")
        self.git("add", ".gitignore")
        self.git("commit", "--amend", "--no-edit")
        self.starter = self.git("rev-parse", "HEAD").decode().strip()
        self.root = base / "trial"
        self.root.mkdir()
        setup(self.root, self.source, {"revision": self.starter, "scope": ("sample.txt",)},
              checkout=True)
        fingerprint = protected_fingerprint(self.root)
        (self.root / "sample.txt").write_text("two\n")
        self.git("commit", "-am", "candidate")
        self.patch = self.git("diff", "--no-ext-diff", "HEAD^", "HEAD")
        self.commit = self.git("cat-file", "commit", "HEAD")
        self.expected = Attempt(
            "ea1265de547d40a8597d9bb6974a272f5fb2db6c", digest(b"fixture"), "attempt-2",
            "scope-2", tuple(identity(self.root)), fingerprint,
            self.starter, ("sample.txt",),
            "writer", "reviewer", digest(self.patch), digest(self.commit),
        )
        self.lifecycle = LifecycleObservation(self.expected, "completed", AppServerStop("eof", 0), True)
        self.review = ReviewObservation(self.expected, "reviewer", True)

    def git(self, *args):
        env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
                   GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
                   GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid")
        return subprocess.check_output(["git", "-c", "commit.gpgSign=false", *args], cwd=self.root,
                                       env=env, stderr=subprocess.PIPE)

    def assess(self, **overrides):
        kwargs = {"expected": self.expected, "lifecycle": self.lifecycle, "review": self.review,
                      "stopped_checkout": self.root,
                      "trusted_starter_repo": self.source, "patch": self.patch, "commit": self.commit}
        return assess_fixture(**(kwargs | overrides))

    def pinned(self, expected, **inputs):
        return self.assess(expected=expected, lifecycle=replace(self.lifecycle, attempt=expected),
                           review=replace(self.review, attempt=expected), **inputs)

    def test_actual_replay_is_fixture_only(self):
        result = self.assess()
        self.assertTrue(result.fixture_consistent, result.reason)
        self.assertEqual(result.replayed_commit, self.git("rev-parse", "HEAD").decode().strip())
        self.assertRegex(result.worktree_sha256, r"^[a-f0-9]{64}$")
        self.assertFalse(result.dispatch_authorized)

    def test_observations_do_not_transfer_between_attempts(self):
        for field, value in {
            "attempt_id": "attempt-1", "runtime_sha256": digest(b"other runtime"),
            "aek_revision": "0" * 40, "process_scope_id": "other scope",
            "starter": "0" * 40, "write_paths": ("other.txt",),
        }.items():
            with self.subTest(field=field):
                stale = replace(self.expected, **{field: value})
                self.assertFalse(self.assess(review=replace(self.review, attempt=stale)).fixture_consistent)

    def test_missing_negative_and_self_reviews(self):
        self.assertFalse(self.assess(review=None).fixture_consistent)
        self.assertFalse(self.assess(lifecycle=None).fixture_consistent)
        self.assertFalse(self.assess(review=replace(self.review, passed=False)).fixture_consistent)
        self.assertFalse(self.pinned(replace(self.expected, implementer=" Reviewer ")).fixture_consistent)
        self.assertFalse(self.assess(review=replace(self.review, actor="writer")).fixture_consistent)

    def test_late_review_cannot_promote_cancelled_or_unclean_attempt(self):
        for change in ({"terminal": "cancelled"}, {"scope_empty": False}, {"scope_empty": 1},
                       {"stop": AppServerStop("kill", 0)}, {"stop": AppServerStop("eof", 1)}):
            with self.subTest(change=change):
                self.assertFalse(self.assess(lifecycle=replace(self.lifecycle, **change)).fixture_consistent)

    def test_real_protected_metadata_is_rechecked(self):
        self.git("config", "--local", "aek.changed", "yes")
        result = self.assess()
        self.assertEqual(result.reason, "protected Git metadata changed")

    def test_actual_replay_rejects_pinned_patch_for_wrong_tree(self):
        wrong_commit = self.commit.replace(self.git("rev-parse", "HEAD^{tree}").strip(),
                                           self.git("rev-parse", "HEAD~1^{tree}").strip())
        result = self.pinned(replace(self.expected, commit_sha256=digest(wrong_commit)), commit=wrong_commit)
        self.assertEqual(result.reason, "protected checkout, exact-patch replay, or stopped-worktree inspection failed")

    def test_actual_replay_rejects_path_outside_pinned_scope(self):
        result = self.pinned(replace(self.expected, write_paths=("other.txt",)))
        self.assertEqual(result.reason, "protected checkout, exact-patch replay, or stopped-worktree inspection failed")

    def test_patch_and_commit_are_byte_bound(self):
        self.assertFalse(self.assess(patch=self.patch+b"\n").fixture_consistent)
        self.assertFalse(self.assess(commit=self.commit+b"\n").fixture_consistent)


    def test_trusted_starter_cannot_alias_trial_checkout(self):
        self.assertFalse(self.assess(trusted_starter_repo=self.root).fixture_consistent)

    def test_stopped_checkout_head_must_be_replayed_commit(self):
        (self.root / ".git/HEAD").write_text(self.starter + "\n")
        self.assertFalse(self.assess().fixture_consistent)

    def test_untracked_and_ignored_paths_are_rejected(self):
        for name in ("extra.txt", "extra.ignored"):
            with self.subTest(name=name):
                path = self.root / name
                path.write_text("unexpected\n")
                try:
                    self.assertFalse(self.assess().fixture_consistent)
                finally:
                    path.unlink()

    def test_index_mismatch_rejected_even_when_worktree_restored(self):
        path = self.root / "sample.txt"
        path.write_text("staged\n")
        self.git("add", "sample.txt")
        path.write_text("two\n")
        self.assertFalse(self.assess().fixture_consistent)

    def test_unstaged_changes_rejected_even_when_index_matches(self):
        (self.root / "sample.txt").write_text("unstaged\n")
        self.assertFalse(self.assess().fixture_consistent)
