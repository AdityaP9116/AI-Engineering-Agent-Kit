"""Terminal evidence snapshots with real SQLite and model-free scaffold replay."""

import json
import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

import test_eval_pilot_scaffold_bridge as scaffold

from aek import eval_pilot_fixture_attempts as attempts
from aek import eval_pilot_fixture_receipts as receipts
from aek.core import Error

WRITER = """
from contextlib import contextmanager
import os, sys
from pathlib import Path
from aek.core import Store, required
from aek import eval_pilot_fixture_attempts as attempts, eval_pilot_fixture_receipts as receipts
from aek.eval_offline_admission import Attempt, LifecycleObservation, ReviewObservation
from aek.eval_native_lifecycle import AppServerStop

class InterruptedStore(Store):
    @contextmanager
    def transaction(self, write=True):
        with super().transaction(write) as conn:
            yield conn
            if write and sys.argv[2] == 'pre':
                os._exit(81)
        if write:
            os._exit(82)

p = Path(sys.argv[1])
store = InterruptedStore(p/'management')
with store.transaction(write=False) as conn:
    row = required(conn, attempts.ATTEMPT, 'attempt-1')
pins = row['expected']
expected = Attempt(**(pins | {'checkout_identity': tuple(pins['checkout_identity']),
                             'write_paths': tuple(pins['write_paths'])}))
receipts.record(store, 'fixture', row['plan_digest'], 'attempt-1', row['seal'],
                LifecycleObservation(expected, 'completed', AppServerStop('eof', 0), True),
                ReviewObservation(expected, expected.reviewer, True),
                patch=(p/'patch').read_bytes(), commit=(p/'commit').read_bytes(),
                worktree_sha256=sys.argv[3])
raise AssertionError('expected writer interruption')
"""

READER = """
import json, sqlite3, sys
from pathlib import Path
with sqlite3.connect(Path(sys.argv[1]).as_uri() + '?mode=ro', uri=True) as db:
    print(json.dumps([(k, i, json.loads(v)) for k,i,v in
                      db.execute('SELECT kind,id,data FROM records ORDER BY kind,id')]))
"""


class FixtureReceipts(unittest.TestCase):
    def setUp(self):
        scaffold.ScaffoldBridge.setUp(self)
        self.first = self.expect.attempt_id
        self.attempt_seal = self.approve(self.expect)["seal"]
        observed = scaffold.ScaffoldBridge.assess(self)
        self.assertTrue(observed.fixture_consistent, observed.reason)
        self.worktree = observed.worktree_sha256

    def approve(self, expected, predecessor=None):
        row = attempts.propose(self.store, "fixture", self.seal, expected, predecessor=predecessor)
        return attempts.propose(
            self.store, "fixture", self.seal, expected, predecessor=predecessor, approve=row["seal"]
        )

    def submit(self, **changes):
        data = {
            "store": self.store,
            "pilot_id": "fixture",
            "plan_digest": self.seal,
            "attempt_id": self.first,
            "attempt_seal": self.attempt_seal,
            "lifecycle": self.lifecycle,
            "review": self.review,
            "patch": self.candidate_patch,
            "commit": self.commit,
            "worktree_sha256": self.worktree,
        }
        return receipts.record(**(data | changes))

    def rows(self):
        with self.store.transaction(write=False) as conn:
            return {
                (k, i): json.loads(v)
                for k, i, v in conn.execute("SELECT kind,id,data FROM records")
            }

    def test_exact_retry_is_historical_after_successor_and_checkout_drift(self):
        before = self.rows()
        first = self.submit()
        self.assertFalse(first.historical)
        self.assertEqual(first.receipt["replayed_commit"], self.candidate)
        self.assertEqual(self.rows(), before | {(receipts.KIND, self.first): first.receipt})
        self.approve(replace(self.expect, attempt_id="attempt-2"), self.first)
        self.scaffold.write_bytes(b"no longer the observed snapshot")
        before = self.rows()
        with patch.object(receipts, "assess_simulated_pilot_fixture", side_effect=AssertionError):
            retry = self.submit()
        self.assertTrue(retry.historical)
        self.assertEqual(retry.receipt, first.receipt)
        self.assertEqual(self.rows(), before)
        self.assertNotIn((receipts.KIND, "attempt-2"), before)

    def test_conflicting_replays_and_bad_initial_input_never_write(self):
        before = self.rows()
        with self.assertRaises(Error):
            self.submit(worktree_sha256="0" * 64)
        self.assertEqual(self.rows(), before)
        self.submit()
        after = self.rows()
        for change in (
            {"worktree_sha256": "0" * 64},
            {"patch": self.candidate_patch + b"\n"},
            {"commit": self.commit + b"\n"},
            {"attempt_seal": "0" * 64},
            {"lifecycle": replace(self.lifecycle, scope_empty=False)},
            {"review": replace(self.review, passed=False)},
        ):
            with self.subTest(change=change), self.assertRaisesRegex(Error, "Conflicting"):
                self.submit(**change)
        self.assertEqual(self.rows(), after)

    def assert_late_block(self, mutate):
        actual = receipts.assess_simulated_pilot_fixture

        def cut(*args, **kwargs):
            out = actual(*args, **kwargs)
            self.assertTrue(out.fixture_consistent, out.reason)
            mutate()
            return out

        with (
            patch.object(receipts, "assess_simulated_pilot_fixture", side_effect=cut),
            self.assertRaisesRegex(Error, "current pending"),
        ):
            self.submit()
        self.assertFalse(any(k == receipts.KIND for k, _ in self.rows()))

    def test_cancel_after_assessment(self):
        self.assert_late_block(
            lambda: attempts.cancel(self.store, "fixture", self.first, self.attempt_seal)
        )

    def test_supersede_after_assessment_and_cannot_credit_successor(self):
        successor = replace(self.expect, attempt_id="attempt-2")
        self.assert_late_block(lambda: self.approve(successor, self.first))
        seal = self.rows()[(attempts.ATTEMPT, successor.attempt_id)]["seal"]
        with self.assertRaises(Error):
            self.submit(attempt_id=successor.attempt_id, attempt_seal=seal)
        self.assertFalse(any(k == receipts.KIND for k, _ in self.rows()))

    def test_commit_ack_loss_independent_sqlite_reader(self):
        p = self.root.parent
        writer, reader = p / "writer.py", p / "reader.py"
        writer.write_text(WRITER, encoding="utf-8")
        reader.write_text(READER, encoding="utf-8")
        (p / "patch").write_bytes(self.candidate_patch)
        (p / "commit").write_bytes(self.commit)

        def read():
            return json.loads(
                subprocess.check_output(
                    [sys.executable, "-I", str(reader), str(self.store.path)],
                    timeout=15,
                )
            )

        def interrupt(mode, code):
            done = subprocess.run(
                [sys.executable, str(writer), str(p), mode, self.worktree],
                check=False,
                capture_output=True,
                timeout=15,
                env=os.environ | {"PYTHONPATH": str(Path(receipts.__file__).resolve().parents[1])},
            )
            self.assertEqual(done.returncode, code, done.stderr.decode())
            self.assertEqual(done.stdout, b"")

        before = read()
        interrupt("pre", 81)
        self.assertEqual(read(), before)
        interrupt("post", 82)
        committed = read()
        self.assertEqual([row for row in committed if row[0] != receipts.KIND], before)
        (row,) = [entry[2] for entry in committed if entry[:2] == [receipts.KIND, self.first]]
        recovered = self.submit()
        self.assertTrue(recovered.historical)
        self.assertEqual(recovered.receipt, row)
        self.assertEqual(read(), committed)

    def test_two_simultaneous_identical_receipts_only_one_first_write(self):
        actual = receipts.assess_simulated_pilot_fixture
        gate = Barrier(2, timeout=10)

        def intercept(*args, **kwargs):
            result = actual(*args, **kwargs)
            gate.wait()
            return result

        with (
            patch.object(receipts, "assess_simulated_pilot_fixture", side_effect=intercept),
            ThreadPoolExecutor(2) as workers,
        ):
            a, b = workers.submit(self.submit), workers.submit(self.submit)
            a, b = a.result(timeout=15), b.result(timeout=15)
        self.assertNotEqual(a.historical, b.historical)
        self.assertEqual(a.receipt, b.receipt)
        self.assertEqual(
            [key for key in self.rows() if key[0] == receipts.KIND], [(receipts.KIND, self.first)]
        )
