"""aek merge: the owner's yes merges one exact commit, once, and nothing else moves main."""

# ruff: noqa: F401, F811 - pytest finds the imported fixtures by name

import json
import re
import sys

import pytest
from test_agent_notes import TASK, git, team
from test_agent_notes_lead_builds import confirm, finish, lead_submits, review

from aek import merge
from aek.core import Error, Store, get, put, records

SMALL = "typo"


class Work:
    """A project whose task branch is reviewed and ready to merge."""

    def __init__(self, team, origin=None):
        self.team, self.root, self.origin = team, team.root, origin
        self.main = git(self.root, "rev-parse", "HEAD")
        git(self.root, "switch", "-q", "-c", "task/parse")

    def ready(self, value=2):
        self.team.join("lead", "verifier")
        self.head = lead_submits(self.team, value)
        self.note = review(self.team, self.head)["id"]
        return self

    def commit(self, name, text, *, root=None):
        root = root or self.root
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
        git(root, "add", "-A")
        git(root, "commit", "-qm", f"change {name}")
        return git(root, "rev-parse", "HEAD")

    def on_main(self, name, text):
        """Another change lands on main while the task branch stays checked out."""
        git(self.root, "switch", "-q", "main")
        code = self.commit(name, text)
        if self.origin:
            git(self.root, "push", "-q", "origin", "main")
        git(self.root, "switch", "-q", "task/parse")
        return code

    def settings(self, text):
        return self.on_main(".aek/merge.toml", text)

    def card(self, *args, target=TASK):
        return self.team.ok("lead", "merge", *([target] if target else []), *args)

    def no(self, *args, match, target=TASK):
        said = self.team.no("lead", "merge", *([target] if target else []), *args)
        assert re.search(match, said), said
        return said

    def yes(self, card, *args, target=TASK):
        return self.card(*args, "--approve", card["digest"], "--approved-by", "Aditya", target=target)

    def tip(self, name="main", root=None):
        return git(root or self.root, "rev-parse", name)

    def rows(self, kind=merge.MERGE):
        with Store(self.root).transaction(write=False) as conn:
            return records(conn, kind)


@pytest.fixture
def work(team):
    return Work(team)


@pytest.fixture
def shared(team, tmp_path):
    """The same project with a remote, and a teammate's clone of it."""
    origin = tmp_path / "origin.git"
    git(team.root, "init", "-q", "--bare", "-b", "main", str(origin))
    git(team.root, "remote", "add", "origin", str(origin))
    git(team.root, "push", "-q", "origin", "main")
    work = Work(team, origin)
    work.mate = tmp_path / "mate"
    git(team.root, "clone", "-q", str(origin), str(work.mate))
    git(work.mate, "config", "user.name", "Mate")
    git(work.mate, "config", "user.email", "mate@example.com")
    return work


def mate_pushes(work, name="other.txt", text="theirs\n"):
    code = work.commit(name, text, root=work.mate)
    git(work.mate, "push", "-q", "origin", "main")
    return code


# The normal path


def test_the_yes_merges_the_reviewed_commit_and_then_the_task_is_recorded(work):
    work.ready()
    card = work.card()
    assert work.tip() == work.main, "a card moves nothing"
    assert card["submitted"] == work.head and card["base"] == work.main and card["missing"] == []
    assert card["review"]["note"] == work.note and card["review"]["by"] == "verifier.1"
    assert (card["files"], card["changed_lines"], card["pushes_to"]) == (1, 2, None)
    done = work.yes(card)
    assert done["state"] == "done" and work.tip() == card["result"] == done["result"]
    assert git(work.root, "rev-parse", "main^1", "main^2").split() == [work.main, work.head]
    assert git(work.root, "rev-parse", "main^{tree}") == git(work.root, "rev-parse", f"{work.head}^{{tree}}")
    message = git(work.root, "log", "-1", "--format=%B", "main")
    for part in (f"Merge {TASK}: Parse durations", f"AEK-Commit: {work.head}", "AEK-Check: 1", f"note {work.note}"):
        assert part in message
    assert git(work.root, "rev-parse", f"refs/aek/{TASK}/{work.head[:12]}") == work.head
    confirm(work.team, "lead", work.note)
    assert finish(work.team, work.head) == "COMPLETE"


@pytest.mark.parametrize("style", ["merge", "squash"])
def test_record_accepts_the_merged_commit_as_well(work, style):
    work.settings(f'style = "{style}"\n')
    work.ready()
    done = work.yes(work.card())
    confirm(work.team, "lead", work.note)
    assert finish(work.team, done["result"]) == "COMPLETE"


def test_record_refuses_another_commit_on_main(work):
    work.ready()
    work.yes(work.card())
    confirm(work.team, "lead", work.note)
    later = work.on_main("later.txt", "x\n")
    with pytest.raises(AssertionError, match="commit changed after the work was submitted"):
        finish(work.team, later)


def test_it_also_runs_from_another_copy_of_the_project(work):
    work.ready()
    card = work.team.ok("verifier", "merge", TASK)
    work.team.ok("verifier", "merge", TASK, "--approve", card["digest"], "--approved-by", "Aditya")
    assert work.tip() == card["result"]


# The first table of the design


def test_a_new_commit_on_the_branch_is_not_offered(work):
    work.ready()
    card = work.card()
    newer = work.commit("extra.py", "X = 1\n")
    assert work.card()["submitted"] == work.head
    work.yes(card)
    assert newer not in git(work.root, "rev-list", "main").split()


def test_main_moved_with_other_files_tests_again_and_needs_a_new_yes(work):
    work.ready()
    old = work.card()
    moved = work.on_main("other.txt", "theirs\n")
    work.no("--approve", old["digest"], "--approved-by", "Aditya", match="new card")
    assert work.tip() == moved
    card = work.card()
    assert card["main_gained"] == 1 and card["base"] == moved and card["review"]["note"] == work.note
    assert card["digest"] != old["digest"]
    ran = work.rows("check")[-1]
    assert ran["id"] == card["test"]["check"] == "2" and ran["passed"]
    assert ran["tree"] == git(work.root, "rev-parse", f"{card['result']}^{{tree}}")
    assert ran["tree"] != git(work.root, "rev-parse", f"{work.head}^{{tree}}")
    work.yes(card)
    assert git(work.root, "show", "main:other.txt") == "theirs" and "2" in git(work.root, "show", "main:src/duration.py")


def test_main_that_breaks_the_test_on_the_merged_files_is_refused(work):
    work.ready()
    work.on_main("check.py", "raise SystemExit('broken by main')\n")
    work.no(match="did not pass on the merged files")
    assert work.rows("check")[-1]["passed"] is False


@pytest.mark.parametrize("text", ["VALUE = 7\n", "# note\n\n\n\n\nVALUE = 0\n"])
def test_main_moved_in_the_same_files_or_with_a_conflict_needs_a_new_review(work, text):
    work.ready()
    work.on_main("src/duration.py", text)
    work.no(match="Bring main into the branch")


def test_the_same_file_without_a_conflict_needs_a_new_review(work):
    lines = [f"L{number} = 0" for number in range(20)]
    work.on_main("src/long.py", "\n".join(lines) + "\n")
    git(work.root, "merge", "-q", "main")
    work.commit("src/long.py", "\n".join(["L0 = 1", *lines[1:]]) + "\n")
    work.ready()
    work.on_main("src/long.py", "\n".join([*lines[:-1], "L19 = 1"]) + "\n")
    work.no(match="src/long.py.*Bring main into the branch")


def test_squash_gives_one_parent_and_the_same_files(work):
    base = work.settings('style = "squash"\nmessage_suffix = "[skip ci]"\n')
    work.ready()
    done = work.yes(work.card())
    assert git(work.root, "rev-list", "--parents", "-1", "main").split() == [done["result"], base]
    assert git(work.root, "log", "-1", "--format=%s", "main").endswith("[skip ci]")
    work.no(match="already")


def test_unfinished_edits_on_main_are_refused_and_survive(work):
    work.ready()
    git(work.root, "switch", "-q", "main")
    (work.root / "check.py").write_text("mine\n")
    work.no(match="unfinished edits")
    assert (work.root / "check.py").read_text() == "mine\n" and work.tip() == work.main


def test_edits_made_after_the_card_survive_too(work):
    work.ready()
    card = work.card()
    git(work.root, "switch", "-q", "main")
    (work.root / "src/duration.py").write_text("mine\n")
    work.no("--approve", card["digest"], "--approved-by", "Aditya", match="unfinished edits")
    assert (work.root / "src/duration.py").read_text() == "mine\n" and work.tip() == work.main
    assert work.rows() == []


@pytest.mark.parametrize("ignored", [False, True])
def test_a_file_that_git_does_not_track_is_never_overwritten(work, ignored):
    work.commit("notes.txt", "from the branch\n")
    work.ready()
    git(work.root, "switch", "-q", "main")
    if ignored:
        (work.root / ".git/info/exclude").write_text("notes.txt\n")
    (work.root / "notes.txt").write_text("mine\n")
    work.no(match="notes.txt")
    assert (work.root / "notes.txt").read_text() == "mine\n" and work.tip() == work.main


def test_unrelated_untracked_files_do_not_stop_a_merge(work):
    work.ready()
    git(work.root, "switch", "-q", "main")
    (work.root / "scratch.txt").write_text("mine\n")
    work.yes(work.card())
    assert (work.root / "scratch.txt").read_text() == "mine\n"
    assert (work.root / "src/duration.py").read_text() == "VALUE = 2\n" and git(work.root, "status", "--porcelain") == "?? scratch.txt"


# What must be true


def test_work_that_is_not_finished_is_refused(work):
    work.no(match="names no commit")
    work.team.join("lead", "verifier")
    lead_submits(work.team)
    work.no(match="The task is in VERIFY, not in RECORD.*No verifier passed")
    work.no(target="missing", match="Unknown workflow")


def test_a_changed_plan_needs_its_yes_before_the_merge(work):
    work.ready()
    with Store(work.root).transaction() as conn:
        task = get(conn, "workflow", TASK)
        task["plan"]["steps"] = ["Something else"]
        put(conn, "workflow", TASK, task, replace=True)
    work.no(match="changed since the owner approved it")


def test_a_typed_review_never_counts(work):
    team = work.team
    code = team.commit("lead", 2)
    team.step("execute", {"summary": "done"})
    team.check(code)
    team.step("verify", {"results": {name: {"passed": True, "evidence": "ran"} for name in
                                     ("Old inputs unchanged", "Minutes over 59")}})
    team.step("review", {"disposition": "accepted", "reviewer": "verifier.1", "evidence": "read"})
    assert team.task()["stage"] == "RECORD"
    work.no(match="No verifier passed")


def small(work, lines=1):
    """A small job on its own branch, without a verifier."""
    team = work.team
    git(work.root, "switch", "-q", "-c", f"task/{SMALL}{lines}", "main")
    key = f"{SMALL}{lines}"
    team.ok("lead", "workflow", "start", key, "--small", "--objective", "Set the value", "--criterion",
            "Minutes over 59", "--step", "Set it")
    team.approve_test(key)
    team.approve_plan(key)
    code = work.commit("src/duration.py", "VALUE = 2\n" + "# line\n" * (lines - 1))

    def step(event, data):
        return team.ok("lead", "workflow", "step", key, event, "--data", "-", text=json.dumps(data))

    step("execute", {"summary": "done"})
    team.check(code, task=key)
    step("verify", {"results": {"Minutes over 59": {"passed": True, "evidence": "ran"}}})
    step("review", {"disposition": "accepted", "reviewer": "me", "evidence": "read"})
    return key


def test_the_owners_yes_replaces_the_review_on_a_small_job_and_the_card_lists_earlier_ones(work):
    key = small(work)
    card = work.card(target=key)
    assert card["review"] == "none, your yes replaces it" and card["last_small_merges"] == []
    work.yes(card, target=key)
    git(work.root, "switch", "-q", "main")
    work.commit("src/duration.py", "VALUE = 1\n")
    again = small(work, 2)
    card = work.card(target=again)
    assert [(row["task"], row["changed_lines"]) for row in card["last_small_merges"]] == [(key, 2)]


def test_a_small_job_is_measured_again_at_the_merge(work):
    key = small(work, 30)
    git(work.root, "switch", "-q", "main")
    work.commit(".aek/merge.toml", "small_lines = 5\n")
    work.no(target=key, match="No verifier passed.*more than 5")


def test_the_project_wide_test_runs_on_the_merged_files(work):
    command = json.dumps([sys.executable, "-c", "import pathlib, sys\nif pathlib.Path('bad').exists(): sys.exit('bad')\nprint('all good')"])
    work.settings(f'[test]\ncommand = {command}\nexpect = "all good"\nuses_python = true\n')
    work.ready()
    card = work.card()
    assert card["project_test"]["passed"] is True
    work.card()
    assert len(work.rows(merge.TEST)) == 1, "the same files are not tested twice"
    work.on_main("bad", "x\n")
    work.no(match="project-wide test did not pass")


def test_settings_are_read_from_main_and_not_from_the_branch(work):
    work.commit(".aek/merge.toml", 'style = "squash"\nsmall_lines = 9999\n')
    work.ready()
    assert work.card()["style"] == "merge"


@pytest.mark.parametrize("text", ['style = "rebase"', 'github = "no"', "other = 1", 'branch = "-x"', "[test]\ncommand = []",
                                  'message_suffix = "a\\nb"', '[test]\ncommand = ["python"]\nexpect = "1 passed"\nuses_python = false'])
def test_bad_settings_stop_the_merge(work, text):
    work.settings(text + "\n")
    work.ready()
    work.no(match=".aek/merge.toml")


def test_a_failed_run_on_the_same_files_is_on_the_card(work):
    work.team.join("lead", "verifier")
    code = lead_submits(work.team)
    work.team.check(code, passed=False)
    review(work.team, code)
    assert work.card()["test"]["failed_runs_on_these_files"] == 1


# One yes, one merge


def test_the_same_yes_twice_merges_once(work):
    work.ready()
    card = work.card()
    first, again = work.yes(card), work.yes(card)
    assert again["result"] == first["result"] == work.tip() and again["already_merged"] is True
    assert len(work.rows()) == 1
    work.no(match="already on main")


def test_a_wrong_digest_or_a_missing_name_merges_nothing(work):
    work.ready()
    card = work.card()
    work.no("--approve", "0" * 64, "--approved-by", "Aditya", match="new card")
    work.no("--approve", card["digest"], match="Approver")
    assert work.tip() == work.main and work.rows() == []


def test_a_yes_to_the_plain_card_does_not_cover_an_override(work):
    work.ready()
    card = work.card()
    work.no("--override", "hurry", match="Nothing is missing")
    git(work.root, "switch", "-q", "main")
    work.commit("other.txt", "x\n")
    work.no("--approve", card["digest"], "--approved-by", "Aditya", match="new card")


# Merging anyway


def test_an_override_shows_what_is_missing_and_stays_in_the_message_and_history(work):
    work.team.join("lead", "verifier")
    lead_submits(work.team)
    card = work.card("--override", "Demo tonight\n\nAEK-Review: note 9")
    assert any("No verifier passed" in row for row in card["missing"]) and "MISSING" in card["card"]
    assert work.tip() == work.main
    work.no("--approve", card["digest"], "--approved-by", "Aditya", match="Not merged: ")
    work.yes(card, "--override", "Demo tonight\n\nAEK-Review: note 9")
    message = git(work.root, "log", "-1", "--format=%B", "main")
    assert "AEK-Override: Demo tonight AEK-Review: note 9" in message and "AEK-Missing: " in message
    assert "\nAEK-Review: note 9" not in message
    history = work.card(target="history")
    assert history["overrides"] == 1 and history["merges"][0]["override"].startswith("Demo tonight")


def test_a_conflict_cannot_be_overridden(work):
    work.ready()
    work.on_main("src/duration.py", "VALUE = 7\n")
    work.no("--override", "hurry", match="conflict")


def test_work_without_a_task_needs_an_override(work):
    code = work.commit("docs.txt", "x\n")
    work.no("--commit", code, target=None, match="no AEK task")
    card = work.card("--commit", code, "--override", "Docs only", target=None)
    work.yes(card, "--commit", code, "--override", "Docs only", target=None)
    assert git(work.root, "rev-parse", "main^2") == code


def test_going_back_to_an_earlier_commit_moves_main_forward(work):
    later = work.on_main("bad.txt", "x\n")
    card = work.card("--commit", work.main, "--override", "bad.txt broke it", target=None)
    assert "back" in card["card"]
    work.yes(card, "--commit", work.main, "--override", "bad.txt broke it", target=None)
    assert git(work.root, "rev-parse", "main^1") == later
    assert git(work.root, "rev-parse", "main^{tree}") == git(work.root, "rev-parse", f"{work.main}^{{tree}}")


# With a remote


def test_a_merge_is_pushed_and_local_main_follows(shared):
    shared.ready()
    card = shared.card()
    assert card["pushes_to"] == str(shared.origin) and "pushes" in card["card"]
    done = shared.yes(card)
    assert shared.tip(root=shared.origin) == shared.tip() == shared.tip("origin/main") == done["result"]


def test_a_teammates_push_gives_a_new_card_with_their_work(shared):
    shared.ready()
    old = shared.card()
    theirs = mate_pushes(shared)
    shared.no("--approve", old["digest"], "--approved-by", "Aditya", match="new card")
    assert shared.tip(root=shared.origin) == theirs and shared.rows() == []
    card = shared.card()
    assert card["base"] == theirs and card["main_gained"] == 1
    shared.yes(card)
    assert git(shared.origin, "show", "main:other.txt") == "theirs"


def test_local_main_with_unpushed_work_is_refused(shared):
    shared.ready()
    git(shared.root, "switch", "-q", "main")
    shared.commit("mine.txt", "x\n")
    shared.no(match="has work that GitHub doesn't")


def hook(work, text):
    path = work.origin / "hooks/update"
    path.write_text(f"#!/bin/sh\n{text}\n", newline="\n")
    path.chmod(0o755)
    return path


def test_a_refused_push_leaves_nothing_half_approved(shared):
    shared.ready()
    card = shared.card()
    path = hook(shared, "echo not today >&2; exit 1")
    shared.no("--approve", card["digest"], "--approved-by", "Aditya", match="not today")
    assert shared.tip() == shared.main == shared.tip(root=shared.origin)
    assert [row["state"] for row in shared.rows()] == ["cancelled"]
    path.unlink()
    shared.no("--approve", card["digest"], "--approved-by", "Aditya", match="was used")
    shared.no("--continue", match="No merge is waiting")
    shared.yes(shared.card())
    assert shared.tip() == shared.tip(root=shared.origin) != shared.main


def interrupted(work, monkeypatch, name):
    """Stop in the middle of the merge step, as a crash would."""
    card = work.card()

    def crash(*_, **__):
        raise Error("the computer went to sleep")

    with monkeypatch.context() as patch:
        patch.setattr(merge, name, crash)
        work.no("--approve", card["digest"], "--approved-by", "Aditya", match="--continue")
    assert [row["state"] for row in work.rows()] in (["pending"], ["landed"])
    return card


@pytest.mark.parametrize("name", ["_push", "_move_local"])
def test_continue_finishes_a_merge_that_was_cut_off(shared, monkeypatch, name):
    shared.ready()
    card = interrupted(shared, monkeypatch, name)
    shared.no(match="--continue")
    done = shared.card("--continue")
    assert done["state"] == "done" and shared.tip() == shared.tip(root=shared.origin) == card["result"]


def test_continue_cancels_when_main_moved_meanwhile(shared, monkeypatch):
    shared.ready()
    interrupted(shared, monkeypatch, "_push")
    theirs = mate_pushes(shared)
    shared.no("--continue", match="cancelled")
    assert shared.tip(root=shared.origin) == theirs and shared.rows()[0]["state"] == "cancelled"
    shared.card()


def test_a_push_never_restores_commits_that_were_removed_from_main(shared, monkeypatch):
    theirs = mate_pushes(shared)
    shared.ready()
    interrupted(shared, monkeypatch, "_push")
    git(shared.mate, "push", "-q", "--force", "origin", f"{shared.main}:main")
    shared.no("--continue", match="cancelled")
    assert shared.tip(root=shared.origin) == shared.main != theirs


def test_github_can_be_left_out(shared):
    shared.settings("github = false\n")
    before = shared.tip(root=shared.origin)
    shared.ready()
    card = shared.card()
    assert card["pushes_to"] is None
    shared.yes(card)
    assert shared.tip(root=shared.origin) == before and shared.tip() == card["result"]


def test_a_token_in_the_remote_address_is_never_shown(shared):
    shared.ready()
    git(shared.root, "remote", "set-url", "origin", "https://me:s3cretvalue@127.0.0.1:1/x.git")
    said = shared.no(match="fetch")
    assert "s3cretvalue" not in said


# History and the board


def test_history_lists_what_did_not_come_through_aek(work):
    assert work.card(target="history")["merges"] == []
    work.ready()
    work.yes(work.card())
    assert work.card(target="history")["not_through_aek"] == []
    around = work.on_main("sneaky.txt", "x\n")
    history = work.card(target="history")
    assert [row["commit"] for row in history["not_through_aek"]] == [around]
    assert history["merges"][0]["task"] == TASK and history["no_longer_on_main"] == []
    git(work.root, "branch", "-f", "main", work.main)
    assert work.card(target="history")["no_longer_on_main"][0]["task"] == TASK


def test_the_board_shows_the_card_until_it_is_merged(work):
    work.ready()
    card = work.card()
    board = work.team.vault / "Board.md"
    assert f"code {card['code']}" in board.read_text(encoding="utf-8") and card["code"] == card["digest"][:8]
    work.yes(card)
    assert card["code"] not in board.read_text(encoding="utf-8")


def test_a_branch_of_aek_does_not_judge_itself(work, monkeypatch):
    work.ready()
    monkeypatch.setattr(merge, "__file__", str(work.root / "src/duration.py"))
    work.no(match="installed copy")


# Found by a fresh reviewer


def approve(work, card, match):
    return work.no("--approve", card["digest"], "--approved-by", "Aditya", match=match)


def test_a_push_that_never_answered_is_not_called_cancelled(shared, monkeypatch):
    shared.ready()
    card = shared.card()
    with monkeypatch.context() as patch:
        patch.setattr(merge, "_push", lambda *_: (None, "", "Git did not finish"))
        approve(shared, card, "--continue")
    assert shared.rows()[0]["state"] == "pending"
    git(shared.root, "push", "-q", "origin", f"{card['result']}:main")  # the server finishes it later
    assert shared.card("--continue")["state"] == "done"


def test_a_push_that_fails_twice_is_cancelled_and_history_still_knows_it_if_it_lands(shared, monkeypatch):
    shared.ready()
    card = shared.card()
    with monkeypatch.context() as patch:
        patch.setattr(merge, "_push", lambda *_: (128, "", "could not sign in"))
        approve(shared, card, "could not sign in.*--continue")
        shared.no("--continue", match="cancelled.*could not sign in")
    git(shared.root, "push", "-q", "origin", f"{card['result']}:main")
    history = shared.card(target="history")
    assert history["not_through_aek"] == [] and history["merges"][0]["result"] == card["result"]


def test_a_flaky_failure_can_be_tested_again_after_the_task_was_recorded(work):
    work.ready()
    confirm(work.team, "lead", work.note)
    assert finish(work.team, work.head) == "COMPLETE"
    git(work.root, "switch", "-q", "task/parse")
    work.on_main("other.txt", "x\n")
    result = work.card()["result"]
    with Store(work.root).transaction() as conn:
        put(conn, "check", "2", get(conn, "check", "2") | {"passed": False, "outcome": "failed"}, replace=True)
    work.no(match="did not pass on the merged files")
    work.team.ok("lead", "check", "run", TASK, "--commit", result)
    assert work.card()["test"]["failed_runs_on_these_files"] == 1


def test_a_failed_project_wide_test_runs_again_and_the_failure_stays_on_the_card(work, tmp_path):
    flag = tmp_path / "broken"
    flag.touch()
    command = json.dumps([sys.executable, "-c", f"import os, sys\nif os.path.exists({str(flag)!r}): sys.exit(1)\nprint('all good')"])
    work.settings(f'[test]\ncommand = {command}\nexpect = "all good"\n')
    work.ready()
    work.no(match="project-wide test did not pass")
    flag.unlink()
    card = work.card()
    assert card["project_test"]["failed_runs_on_these_files"] == 1 and "failed 1 time" in card["card"]
    work.yes(card)


def test_continue_finishes_a_local_merge_that_stopped_before_the_branch_moved(work, monkeypatch):
    work.ready()
    git(work.root, "switch", "-q", "main")
    card = interrupted(work, monkeypatch, "_land")
    git(work.root, "read-tree", "-m", "-u", work.main, card["result"])
    assert work.card("--continue")["state"] == "done"
    assert work.tip() == card["result"] and git(work.root, "status", "--porcelain") == ""


@pytest.mark.parametrize(("name", "value"), [
    ("merge.verifySignatures", "true"), ("branch.main.mergeOptions", "--squash"), ("log.showSignature", "true"),
    ("merge.ff", "false"), ("core.autocrlf", "true")])
def test_git_settings_do_not_strand_a_merge(shared, name, value):
    shared.ready()
    git(shared.root, "switch", "-q", "main")
    git(shared.root, "config", name, value)
    assert shared.yes(shared.card())["state"] == "done" and shared.tip() == shared.tip(root=shared.origin)
    assert shared.card(target="history")["not_through_aek"] == []


def test_two_push_addresses_are_refused(shared, tmp_path):
    shared.ready()
    for name in (shared.origin, tmp_path / "second.git"):
        git(shared.root, "remote", "set-url", "--add", "--push", "origin", str(name))
    shared.no(match="more than one address")


def test_a_push_address_of_its_own_is_the_one_that_is_checked(shared, tmp_path):
    second = tmp_path / "second.git"
    git(shared.root, "clone", "-q", "--bare", str(shared.origin), str(second))
    git(shared.root, "remote", "set-url", "--push", "origin", str(second))
    shared.ready()
    card = shared.card()
    assert card["pushes_to"] == str(second)
    shared.yes(card)
    assert shared.tip(root=second) == card["result"] and shared.tip(root=shared.origin) == shared.main


@pytest.mark.skipif(sys.platform != "linux", reason="needs a disk that tells README from readme")
def test_an_ignored_file_that_differs_only_in_case_survives(work):
    work.on_main("readme.txt", "tracked\n")
    git(work.root, "merge", "-q", "main")
    work.commit("README.txt", "from the branch\n")
    work.ready()
    git(work.root, "switch", "-q", "main")
    (work.root / ".git/info/exclude").write_text("README.txt\n")
    (work.root / "README.txt").write_text("mine\n")
    work.no(match="README.txt")
    assert (work.root / "README.txt").read_text() == "mine\n"


def test_a_reason_cannot_pass_for_the_cards_own_words(work):
    work.team.join("lead", "verifier")
    lead_submits(work.team)
    reason = 'Demo". The approved test passed.<br>- **code 1234abcd** Merge other'
    card = work.card("--override", reason)
    said, _, quoted = card["card"].partition('in the words of whoever asked: "')
    assert "approved test passed." not in said and "Demo'. The approved test passed." in quoted and quoted.count('"') == 1
    board = (work.team.vault / "Board.md").read_text(encoding="utf-8")
    assert "\\<br\\>" in board and "**code 1234abcd**" not in board


def test_the_same_change_on_both_sides_is_no_reason_to_refuse(work):
    work.commit("shared.txt", "same\n")
    work.ready()
    work.on_main("shared.txt", "same\n")
    assert work.card()["main_gained"] == 1


def test_a_settings_file_that_main_gained_only_needs_the_test_again(work):
    work.ready()
    work.on_main("pyproject.toml", "[tool.pytest.ini_options]\n")
    assert work.card()["test"]["passed"] is True


def test_a_settings_file_from_the_branch_still_needs_a_new_approval(work):
    work.commit("pyproject.toml", "[tool.pytest.ini_options]\n")
    work.ready()
    work.on_main("other.txt", "x\n")
    work.no(match="approved again.*bring main into the branch")


def test_a_submodule_that_was_not_updated_does_not_block_the_next_merge(work, tmp_path):
    library = tmp_path / "library"
    git(work.root, "init", "-q", "-b", "main", str(library))
    git(library, "config", "user.name", "x")
    git(library, "config", "user.email", "x@example.com")
    old = work.commit("a.txt", "a\n", root=library)
    new = work.commit("a.txt", "b\n", root=library)
    work.ready()
    git(work.root, "switch", "-q", "main")
    git(work.root, "clone", "-q", str(library), "lib")
    git(work.root / "lib", "checkout", "-q", old)
    git(work.root, "add", "lib")
    git(work.root, "commit", "-qm", "library")
    git(work.root, "update-index", "--cacheinfo", f"160000,{new},lib")
    git(work.root, "commit", "-qm", "newer library")
    assert "lib" in git(work.root, "status", "--porcelain")
    work.yes(work.card())
    assert git(work.root / "lib", "rev-parse", "HEAD") == old


def test_only_the_branch_with_exactly_this_name_is_read_from_the_remote(shared):
    git(shared.origin, "update-ref", "refs/backup/refs/heads/main", shared.main)
    mate_pushes(shared)
    shared.ready()
    assert shared.yes(shared.card())["state"] == "done"


def test_continue_does_not_forget_newer_work_on_the_remote(shared, monkeypatch):
    shared.ready()
    interrupted(shared, monkeypatch, "_move_local")
    git(shared.mate, "pull", "-q", "--ff-only", "origin", "main")
    theirs = mate_pushes(shared)
    git(shared.root, "fetch", "-q", "origin")
    shared.card("--continue")
    assert shared.tip("origin/main") == theirs


@pytest.mark.parametrize("address", ["https://me:s3cret@host/x.git", "https://me:p@s3cret@host/x.git"])
def test_sign_in_details_are_cut_from_addresses(address):
    assert merge.SIGN_IN.sub("", address) == "https://host/x.git"


def test_a_late_cancel_does_not_undo_a_finished_merge(shared, monkeypatch):
    shared.ready()
    interrupted(shared, monkeypatch, "_push")
    stale, store = shared.rows()[0], Store(shared.root)
    shared.card("--continue")
    monkeypatch.setattr(merge, "_land", lambda *_, **__: "too late")
    assert merge._finish(shared.root, store, stale)["state"] == "done"
    assert shared.rows()[0]["state"] == "done"


def test_an_openspec_plan_that_was_replaced_needs_a_new_yes(work):
    work.ready()
    with Store(work.root).transaction() as conn:
        task = get(conn, "workflow", TASK)
        task["change"], task["plan"] = "parse-change", {"change": "parse-change", "fingerprint": "a"}
        put(conn, "workflow", TASK, task, replace=True)
        put(conn, "plan", "parse-change", {"id": "parse-change", "fingerprint": "b"})
    work.no(match="OpenSpec plan was approved again")
