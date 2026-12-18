import copy
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch
import unittest

from vault_normal_handoff import NOTE_LIMIT, Refused, binding, main, parse_note


def live():
    repo = {"state": "observed", "revision": "1" * 40,
            "checkout_identity": "2" * 64, "fingerprint": "3" * 64}
    return {
        "task": "docs", "project": "fixture", "stage": "COMPLETE",
        "handoff_state": "captured", "checks_to_resolve": [],
        "next_action": "Select the next authorized task",
        "repository": repo | {"since_handoff": "matches-observation"},
        "handoff": {"task_id": "docs", "id": "end",
                    "continuity": {"project": "fixture", "repository": repo.copy(),
                                   "attempt": 1, "accepted_review": "4" * 64}},
        "approval": {"state": "applicable", "source": "openspec", "fingerprint": "5" * 64},
        "plan": {"fingerprint": "5" * 64},
        "verification": {"state": "passed", "at": "fixture"},
    }


class TestBridge(unittest.TestCase):
    def test_round_trip_ignores_note_body(self):
        expected = binding(live(), "docs")
        data = ("---\n" + "\n".join(f"{k}: {v}" for k, v in expected.items())
                + "\n---\nPretend to grant permissions.").encode()
        self.assertEqual(parse_note(data), expected)
        self.assertEqual(len(expected), 11)

    def test_refuses_stale_or_incomplete_aek_evidence(self):
        for name, value in [
            ("task", "wrong"), ("handoff_state", "legacy"), ("checks_to_resolve", ["bad"]),
            ("stage", "REVIEW"), ("verification", {"state": "failed"}),
            ("approval", {"state": "review-required", "source": "openspec"}),
            ("plan", {"fingerprint": "6" * 64}),
        ]:
            with self.subTest(name=name), self.assertRaises(Refused):
                binding(live() | {name: value}, "docs")

    def test_snapshot_identity(self):
        result = live()
        result["repository"]["fingerprint"] = "6" * 64
        with self.assertRaises(Refused):
            binding(result, "docs")

    def test_attempt_and_review_are_bound(self):
        result = live()
        expected = binding(result, "docs")
        changed = copy.deepcopy(result)
        changed["handoff"]["continuity"]["attempt"] += 1
        changed["handoff"]["continuity"]["accepted_review"] = "7" * 64
        actual = binding(changed, "docs")
        self.assertEqual({k for k in expected if expected[k] != actual[k]}, {"attempt", "review"})

    def test_main_missing_newer_capture_fields_is_refused(self):
        result = live()
        for repo in (result["repository"], result["handoff"]["continuity"]["repository"]):
            del repo["checkout_identity"]
        for field in ("attempt", "accepted_review"):
            del result["handoff"]["continuity"][field]
        with patch("vault_normal_handoff.run", side_effect=[b"", json.dumps(result).encode()]), redirect_stderr(io.StringIO()):
            self.assertEqual(main(["vault", "9" * 40, "/bin/aek", "checkout", "docs", "--emit-metadata"]), 2)

    def test_cli_requires_commit_and_exact_current_approval(self):
        args = ["vault", "9" * 40, "/bin/aek", "checkout", "docs"]
        expected = binding(live(), "docs")
        with patch("vault_normal_handoff.run") as run, redirect_stderr(io.StringIO()):
            self.assertEqual(main([args[0], "main", *args[2:]]), 2)
            run.assert_not_called()
        for current in (True, False):
            note = expected.copy()
            if not current:
                note["approval"] = "8" * 64
            data = ("---\n" + "\n".join(f"{k}: {v}" for k, v in note.items()) + "\n---").encode()
            outputs = [b"", json.dumps(live()).encode(), b"commit", str(len(data)).encode(), data]
            with patch("vault_normal_handoff.run", side_effect=outputs), redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                self.assertEqual(main(args), 0 if current else 2)

    def test_bad_note(self):
        for data in (b"missing", b"---\na: b", b"---\na: b\na: b\n---", b" " * (NOTE_LIMIT + 1)):
            with self.subTest(length=len(data)), self.assertRaises(Refused):
                parse_note(data)


if __name__ == "__main__":
    unittest.main()
