"""Bounded Hypothesis checks for approval, journal ordering and scoped paths."""

import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from aek import context_selection, installation, project_upgrade
from aek.core import Error, project_path

BOUNDED = settings(max_examples=20, derandomize=True, deadline=None, database=None)
ADAPTERS = [".agents/skills/aek-project-context/SKILL.md", ".agents/skills/aek-session-handoff/SKILL.md"]


@BOUNDED
@given(st.sampled_from(("..", ".", "LPT1", "con.txt", "trailing.", "trailing ", "", "C:other", "bad\\path")),
       st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=6))
def test_scope_never_accepts_unsafe_path_segment(segment, leaf):
    with pytest.raises(Error, match="safe project-relative"):
        project_path(Path.cwd(), f"fixture/{segment}/{leaf}")


@BOUNDED
@given(st.lists(st.integers(min_value=0, max_value=800), min_size=2, max_size=90))
def test_context_operations_preserve_both_ceilings(costs):
    with sqlite3.connect(":memory:") as conn:
        conn.execute("CREATE TABLE records (kind TEXT, id TEXT, data TEXT, PRIMARY KEY (kind,id))")
        receipt = context_selection.receipt(None, "case", "fixture-scope", 900)
        accepted, used = 0, 0
        # Zero-cost requests still consume receipt operations once accepted.
        for amount in [*costs, *([0] * 70)]:
            if accepted >= 64 or used + amount > 900:
                with pytest.raises(Error, match="limit|exhausted"):
                    context_selection.remember(conn, receipt, [], amount, {}, [])
            else:
                context_selection.remember(conn, receipt, [], amount, {}, [])
                accepted += 1
                used += amount
            assert receipt["operations"] == accepted and receipt["used"] == used
        assert accepted <= 64 and used <= 900


class UpgradeJournal(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        self.directory = TemporaryDirectory(prefix="aek-property-")
        self.root = Path(self.directory.name)
        installation.init(self.root, key="property-fixture", providers=["codex"])
        self.paths = [self.root / name for name in ADAPTERS]
        for path in self.paths:
            path.unlink()
        self.owned = {}
        self.previous = None

    def teardown(self):
        self.directory.cleanup()

    def report(self):
        return project_upgrade.run(self.root, "history")

    @rule()
    def preview(self):
        before = self.report()
        self.previous = project_upgrade.run(self.root, "upgrade")["digest"]
        assert self.report() == before

    @rule(index=st.integers(0, 1), suffix=st.integers(0, 99))
    def owner_edit(self, index, suffix):
        value = f"Owner content {suffix}\n".encode()
        self.paths[index].write_bytes(value)
        self.owned[index] = value

    @rule()
    def reject_unapproved(self):
        before = self.report()
        with pytest.raises(Error, match="current preview"):
            project_upgrade.run(self.root, "upgrade", "unapproved")
        assert self.report() == before

    @precondition(lambda self: self.previous is not None)
    @rule()
    def apply_or_resume(self):
        before = {row["id"] for row in self.report() if row["state"] == "applied"}
        try:
            project_upgrade.run(self.root, "upgrade", self.previous)
        except Error:
            assert before == {row["id"] for row in self.report() if row["state"] == "applied"}

    @precondition(lambda self: not any(path.exists() for path in self.paths) and not self.report())
    @rule()
    def interrupt_after_publication(self):
        self.previous = project_upgrade.run(self.root, "upgrade")["digest"]
        publish = project_upgrade._publish
        calls = []

        def stop(*args):
            if calls:
                raise OSError("fixture interruption")
            calls.append(True)
            return publish(*args)

        with patch.object(project_upgrade, "_publish", side_effect=stop), pytest.raises(Error, match="interrupted"):
            project_upgrade.run(self.root, "upgrade", self.previous)
        assert sum(path.exists() for path in self.paths) == 1
        assert [row["state"] for row in self.report()] == ["pending"]

    @precondition(lambda self: any(row["action"] == "upgrade" and row["state"] == "applied" for row in self.report()))
    @rule()
    def rollback_preserves_owner_changes(self):
        previous = self.report()[0]
        try:
            preview = project_upgrade.run(self.root, "rollback", operation=previous["id"])
            project_upgrade.run(self.root, "rollback", preview["digest"], previous["id"])
        except Error:
            # A stale or conflicting rollback cannot alter the owner-defined invariant below.
            assert self.report()[0]["id"] == previous["id"]

    @invariant()
    def owner_bytes_are_preserved(self):
        for index, expected in self.owned.items():
            assert self.paths[index].read_bytes() == expected


TestUpgradeJournal = UpgradeJournal.TestCase
TestUpgradeJournal.settings = settings(max_examples=6, stateful_step_count=8, derandomize=True,
                                      deadline=None, database=None)
