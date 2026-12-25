"""Gaps that an independent reviewer found in agent notes, and rules that had no test."""

# ruff: noqa: F401, F811 - pytest finds the imported fixtures by name

import json
import os
import time
from pathlib import Path

import pytest
import test_coordination as coordination_fixture
from test_agent_notes import (
    ANSWER,
    FAIL,
    HANDOFF,
    PASS,
    PROGRESS,
    QUESTION,
    TASK,
    git,
    start,
    team,
    three,
)

from aek import coordination, notes, notes_vault
from aek import environment_registry as env
from aek.cli import main
from aek.core import Store, settings


def cut_off(group, seat, *args, text):
    """Record a note and stop before its file is written, as a killed process would."""
    with group.monkeypatch.context() as patch:
        patch.setattr(notes_vault, "publish", lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
        with pytest.raises(KeyboardInterrupt):
            group.send(seat, *args, text=text)


def test_an_assignment_goes_from_the_builders_copy_to_integration(team):
    observed = coordination_fixture.observation(team.root)
    observed["repository"] = env.repository(team.root, "sample")
    cfg, request = settings(team.root), coordination_fixture.contract(team.root) | {"task_id": TASK, "scope": ["src"]}
    with Store(team.root).transaction() as conn:
        env.register(conn, "sample", "local", observed, observed=True)
        digest = coordination.propose(team.root, cfg, conn, "a1", request)["digest"]
        coordination.propose(team.root, cfg, conn, "a1", request, digest)
    preview = team.ok("lead", "workspace", "create", "a1")
    made = team.ok("lead", "workspace", "create", "a1", "--approve", preview["digest"])
    team.ok("lead", "delegate", "handoff", "a1", "--supplied", "given")
    team.copies["builder-1"] = Path(made["path"])
    team.join("lead", "builder-1", "verifier")
    base = git(team.root, "rev-parse", "HEAD")
    number = team.send("lead", "handoff", "--to", "builder-1", "--commit", base, text=HANDOFF)["id"]
    team.note("builder-1", "read", number)
    assert team.note("builder-1", "done", number, "--outcome", "accepted")["assignment"] == "a1"

    def delegate(seat, event, data, match=None):
        call = ("delegate", "step", "a1", event, "--data", "-", "--as", team.who[seat])
        if match:
            return team.no(seat, *call, text=json.dumps(data), match=match)
        return team.ok(seat, *call, text=json.dumps(data))["state"]

    question = team.send("builder-1", "question", "--to", "lead", text=QUESTION)["id"]
    delegate("builder-1", "return", {}, match="has no answer")
    team.note("builder-1", "withdraw", question)
    code, _ = team.submit()
    result = {"commit": code, "behavior": "parses", "tests": ["check"],
              "criteria": {name: {"passed": True, "evidence": "check"} for name in request["acceptance"]}}
    delegate("lead", "return", result, match="Only the builder")
    assert delegate("builder-1", "return", result) == "results-returned"
    review = {"reviewer": "verifier", "evidence": "review note"}
    delegate("verifier", "verify", review, match="no passing review")
    passed = team.send("verifier", "review", "--verdict", "pass", "--check", team.check(code), text=PASS)["id"]
    assert delegate("verifier", "verify", review) == "verified"
    approve = {"commit": code, "approved_by": "owner"}
    delegate("lead", "integrate", approve, match="still has to confirm review")
    team.note("builder-1", "read", passed)
    team.note("builder-1", "done", passed, "--outcome", "confirmed")
    team.note("lead", "read", passed)
    assert delegate("lead", "integrate", approve) == "integration-approved"
    team.no("lead", "delegate", "step", "a1", "cancel", "--data", "-", text="{}", match="say who you are")


def test_agents_cannot_join_a_task_that_would_get_stuck(team):
    team.ok("lead", "workflow", "start", "odd", "--objective", "Sign in", "--criterion", "Rejects a wrong password")
    team.no("lead", "agent", "join", "odd", "--seat", "lead", match="reads like a credential")
    code = team.commit("lead", 2)
    team.step("execute", {"summary": "done"})
    team.check(code)
    team.step("verify", {"results": {name: {"passed": True, "evidence": "seen"}
                                     for name in ("Old inputs unchanged", "Minutes over 59")}})
    team.no("lead", "agent", "join", TASK, "--seat", "lead", match="already verified")
    team.step("rediagnose", {"reason": "bring agents in"})
    team.join("lead")


def test_a_new_attempt_cannot_pass_on_the_old_version(three):
    code, _ = three.submit()
    check = three.check(code, False)
    review = three.send("verifier", "review", "--verdict", "fail", "--check", check, text=FAIL)["id"]
    three.note("builder-1", "read", review)
    three.note("builder-1", "done", review, "--outcome", "confirmed")
    three.diagnose(["Parse minutes"], "--as", three.who["lead"], mark="two")
    three.commit("builder-1", 2)
    three.step("execute", {"summary": "again"}, "--as", three.who["builder-1"], seat="builder-1")
    three.send("verifier", "review", "--verdict", "pass", "--check", three.check(code), text=PASS,
               match="No version has been handed")


def test_a_cut_off_handoff_never_stands_in_for_a_newer_commit(three):
    old = three.commit("builder-1", 1)
    send = ("handoff", "--to", "verifier", "--commit", "HEAD")
    cut_off(three, "builder-1", *send, text=HANDOFF)
    new = three.commit("builder-1", 2)
    three.send("builder-1", *send, text=HANDOFF, match="another commit and is only half sent")
    three.ok("lead", "vault", "check")
    three.send("builder-1", *send, text=HANDOFF, match="rediagnose first")
    lead = ("--as", three.who["lead"])
    three.step("rediagnose", {"reason": "A newer commit replaces the submitted one"}, *lead)
    three.diagnose(["Parse minutes again"], *lead, mark="two")
    second = three.send("builder-1", *send, text=HANDOFF)["id"]
    assert f"code: {old}" in three.file(1).read_text() and f"code: {new}" in three.file(second).read_text()
    assert [row["id"] for row in three.note("verifier", "list")["notes"]] == [second]


def test_a_cut_off_correction_cannot_become_a_second_answer(three):
    question = three.send("builder-1", "question", "--to", "lead", text=QUESTION)["id"]
    first = three.send("lead", "answer", "--reply-to", question, text=ANSWER)["id"]
    fix = ("answer", "--reply-to", question, "--replaces", first)
    cut_off(three, "lead", *fix, text=ANSWER.replace("Raise an error", "Return 0"))
    three.send("lead", *fix, text=ANSWER.replace("Raise an error", "Return None"), match="only half sent")
    three.ok("lead", "vault", "check")
    third = three.send("lead", "answer", "--reply-to", question, "--replaces", 3,
                       text=ANSWER.replace("Raise an error", "Return None"))["id"]
    assert [row["id"] for row in three.note("builder-1", "list")["notes"]] == [third]


def test_criteria_are_judged_by_number_whatever_they_say(team):
    criteria = ["1M parses", "1m parses", "Shows **Total:** first", *(f"{n} {'long ' * 60}" for n in range(12))]
    team.ok("lead", "workflow", "start", "odd", "--objective", "Odd words",
            *(part for text in criteria for part in ("--criterion", text)))
    team.who["lead"] = team.ok("lead", "agent", "join", "odd", "--seat", "lead")["you"]
    found = notes.parts(notes.body_text("Fine.\n\n" + "\n".join(f"**{n}:** passed, seen" for n in range(1, 16))))
    assert len(found) == 15


def test_odd_file_names_in_the_vault_do_not_stop_saves(three):
    (three.vault / "decisions" / "café note.md").write_text("Use seconds")
    start(three)
    assert "decisions/café note.md" in git(three.vault, "-c", "core.quotePath=false", "ls-files").splitlines()


def test_saving_the_vault_does_not_run_its_configured_filters(three, tmp_path):
    mark = tmp_path / "ran"
    git(three.vault, "config", "filter.odd.clean", f"touch {mark}; cat")
    (three.vault / "tasks" / ".gitattributes").write_text("* filter=odd\n")
    start(three)
    assert "tasks/" in git(three.vault, "ls-files") and not mark.exists()


def test_a_replacement_learns_of_the_last_handoff_and_the_failed_review(three):
    code, handoff = three.submit()
    review = three.send("verifier", "review", "--verdict", "fail", "--check", three.check(code, False), text=FAIL)["id"]
    three.ok("lead", "agent", "release", TASK, "--seat", "builder-1", "--reason", "gone", "--as", three.who["lead"])
    joined = three.join("builder-1")
    assert (joined["last_handoff_sent"], joined["last_review"]) == (handoff, review)
    assert joined["criteria"] == {"1": "Old inputs unchanged", "2": "Minutes over 59"}


def test_a_correction_keeps_the_receiver_and_the_owner_mark(three):
    team = three
    base = git(team.root, "rev-parse", "HEAD")
    first = team.send("builder-1", "handoff", "--to", "verifier", "--commit", base, text=HANDOFF)["id"]
    changed = HANDOFF.replace("is ready", "is ready now")
    team.send("builder-1", "handoff", "--to", "lead", "--replaces", first, "--commit", base, text=changed, match="same seat")
    question = team.send("builder-1", "question", "--to", "lead", text=QUESTION)["id"]
    team.send("builder-1", "handoff", "--replaces", first, "--commit", base, text=changed, match="has no answer")
    team.note("lead", "escalate", question, "--recommend", "Raise")
    again = team.send("builder-1", "question", "--replaces", question, text=QUESTION.replace("empty", "blank"))["id"]
    team.send("lead", "answer", "--reply-to", again, text=ANSWER, match="for the owner")
    team.send("lead", "question", "--to", "builder-1", "--replaces", again, text=QUESTION, match="your own note")


def test_only_the_receiver_of_an_accepted_version_reviews_it(three):
    team = three
    code = team.commit("builder-1", 1)
    team.view(code)
    number = team.send("builder-1", "handoff", "--to", "verifier", "--commit", code, text=HANDOFF)["id"]
    review = ("review", "--verdict", "pass", "--check", team.check(code))
    team.send("verifier", *review, text=PASS, match="still needs you to accept")
    team.copies["verifier-2"] = team.base / "verifier-2"
    git(team.root, "worktree", "add", "-q", "--detach", str(team.copies["verifier-2"]), code)
    team.join("verifier-2")
    team.send("verifier-2", *review, text=PASS, match="No version has been handed to you")
    team.note("verifier", "read", number)
    team.note("verifier", "done", number, "--outcome", "refused", "--reason", "missing file")
    team.send("verifier", *review, text=PASS, match="You refused the handoff")


def test_the_same_review_of_a_resubmitted_version_is_a_new_note(three):
    team = three
    code, _ = team.submit()
    fail = ("review", "--verdict", "fail", "--check")
    old = team.check(code, False)
    one = team.send("verifier", *fail, old, text=FAIL)["id"]
    team.note("builder-1", "read", one)
    team.note("builder-1", "done", one, "--outcome", "confirmed")
    team.diagnose(["Again"], "--as", team.who["lead"], mark="two")
    again = team.send("builder-1", "handoff", "--to", "verifier", "--commit", code, text=HANDOFF)["id"]
    team.note("verifier", "read", again)
    team.note("verifier", "done", again, "--outcome", "accepted")
    team.send("verifier", *fail, old, text=FAIL, match="another version, plan or attempt")
    replaced = team.check(code, False)
    team.approve_test(TASK, "-B")
    team.send("verifier", *fail, replaced, text=FAIL, match="a test that was replaced")
    check = team.check(code, False)
    two = team.send("verifier", *fail, check, text=FAIL)
    assert two["id"] != one and two["stage"] == "DIAGNOSE_OR_RESEARCH"
    assert team.send("verifier", *fail, check, text=FAIL)["id"] == two["id"]


def test_a_copy_that_built_never_reviews_and_a_builder_never_takes_the_lead(three):
    team = three
    lead = ("--as", team.who["lead"])
    team.ok("lead", "agent", "release", TASK, "--seat", "builder-1", "--reason", "moved", *lead)
    old, team.copies["builder-1"] = team.copies["builder-1"], team.base / "moved"
    git(team.root, "worktree", "add", "-q", "--detach", str(team.copies["builder-1"]))
    team.join("builder-1")
    team.copies["old"] = old
    team.no("old", "agent", "join", TASK, "--seat", "verifier-2", match="separate copies")
    team.no("builder-1", "agent", "join", TASK, "--seat", "lead", "--take-over", "mine", match="the main checkout")


def test_rules_that_had_no_test(three):
    team = three
    mine = team.send("builder-1", "question", "--to", "lead", text=QUESTION)["id"]
    team.note("lead", "waive", mine, "--seat", "lead", "--reason", "busy", match="owe yourself")
    team.no("lead", "workflow", "step", TASK, "record", "--data", "-", "--as", team.who["lead"],
            text="{}", match="lead still has to answer question")
    team.note("builder-1", "withdraw", mine)
    code = team.commit("builder-1", 1)
    (team.copies["builder-1"] / "stray.txt").write_text("x")
    submit = ("handoff", "--to", "verifier", "--commit", code)
    team.send("builder-1", *submit, text=HANDOFF, match="nothing left uncommitted")
    (team.copies["builder-1"] / "stray.txt").unlink()
    cut_off(team, "builder-1", "progress", text=PROGRESS)
    team.send("builder-1", *submit, text=HANDOFF, match="only half sent")
    draft = team.vault / notes_vault.TEMP / "x.part"
    draft.touch()
    team.ok("lead", "vault", "check")
    assert draft.exists()
    os.utime(draft, (time.time() - 700,) * 2)
    team.ok("lead", "vault", "check")
    assert not draft.exists()


def test_a_late_repair_does_not_reopen_an_older_handoff(three):
    base = git(three.root, "rev-parse", "HEAD")
    send = ("handoff", "--to", "builder-1", "--commit", base)
    cut_off(three, "lead", *send, text=HANDOFF)
    newer = three.send("lead", *send, text=HANDOFF.replace("is ready", "is ready now"))["id"]
    three.ok("lead", "vault", "check")
    assert [row["id"] for row in three.note("builder-1", "list")["notes"]] == [newer]


def test_a_finish_repairs_the_vault_first(three):
    team = three
    code, _ = team.submit()
    first = team.send("verifier", "review", "--verdict", "fail", "--check", team.check(code, False), text=FAIL)["id"]
    team.diagnose(["Again"], "--as", team.who["lead"], mark="two")
    team.note("builder-1", "read", first)
    team.note("builder-1", "done", first, "--outcome", "confirmed")
    code, _ = team.submit(2)
    second = team.send("verifier", "review", "--verdict", "pass", "--check", team.check(code), text=PASS)["id"]
    team.note("builder-1", "read", second)
    team.note("builder-1", "done", second, "--outcome", "confirmed")
    team.note("lead", "read", second)
    team.ok("lead", "handoff", "create", "final", "--data", "-", text=json.dumps(
        {"task_id": TASK, "objective": "Parse", "next_action": "Merge"}))
    path = team.file(second)
    path.unlink()
    team.view(code, "lead")
    record = ("workflow", "step", TASK, "record", "--data", "-", "--as", team.who["lead"])
    assert team.ok("lead", *record, text='{"handoff": "final", "summary": "Parsed"}')["stage"] == "COMPLETE"
    assert path.exists()


def test_a_pass_does_not_carry_over_when_the_same_commit_is_submitted_again(three):
    team = three
    code, _ = team.submit(2)
    review = team.send("verifier", "review", "--verdict", "pass", "--check", team.check(code), text=PASS)["id"]
    team.note("builder-1", "read", review)
    team.note("builder-1", "done", review, "--outcome", "confirmed")
    lead = ("--as", team.who["lead"])
    team.step("rediagnose", {"reason": "look again"}, *lead)
    team.diagnose(["Parse minutes"], *lead, mark="two")
    team.send("builder-1", "handoff", "--to", "verifier", "--commit", code, text=HANDOFF)
    team.no("lead", "workflow", "step", TASK, "record", "--data", "-", *lead, text="{}", match="no passing review")


def test_a_repeated_review_without_a_current_version_gets_a_clear_refusal(three):
    code, _ = three.submit()
    check = three.check(code, False)
    review = ("review", "--verdict", "fail", "--check", check)
    number = three.send("verifier", *review, text=FAIL)["id"]
    three.note("builder-1", "read", number)
    three.note("builder-1", "done", number, "--outcome", "confirmed")
    three.diagnose(["Again"], "--as", three.who["lead"], mark="two")
    three.step("execute", {"summary": "again"}, "--as", three.who["builder-1"], seat="builder-1")
    three.send("verifier", *review, text=FAIL, match="No version has been handed")


def test_the_send_help_lists_the_parts_each_note_needs(capsys):
    with pytest.raises(SystemExit):
        main(["note", "send", "--help"])
    shown = capsys.readouterr().out
    assert all(part in shown for names in notes.PARTS.values() for part in names)


@pytest.mark.parametrize("command", [
    ("context", "snapshot", "--data", "x.json"), ("workflow", "show", TASK), ("check", "show", TASK),
])
def test_other_commands_in_a_worktree_point_at_the_main_checkout(three, capsys, command):
    capsys.readouterr()
    copy = str(three.copies["builder-1"])
    assert main(["--root", copy, *command]) == 2
    err = capsys.readouterr().err
    assert f'--root "{three.root}"' in err and "Don't run aek init here" in err


def test_the_brief_that_every_agent_starts_with_works_in_a_worktree(three):
    home, copy = (three.ok(seat, "context", "brief", "--level", "1") for seat in ("lead", "builder-1"))
    assert copy.pop("read_from") == str(three.root) and copy == home
    assert not (three.copies["builder-1"] / ".aek/local/state.sqlite3").exists()


def test_a_check_of_a_submitted_version_says_where_it_counts(three):
    code, _ = three.submit()
    number = three.check(code)
    seen = three.ok("lead", "check", "show", TASK, "--id", number)
    assert seen["counts_now"] is False
    reason, = seen["outdated_because"]
    assert "changed" not in reason and f"has {code[:12]} checked out" in reason and "verifier's copy" in reason
    three.view(code)
    three.send("verifier", "review", "--verdict", "pass", "--check", number, text=PASS)
    three.view(code, "lead")
    shown = three.ok("lead", "check", "show", TASK, "--id", number)
    assert shown["counts_now"] and shown["outdated_because"] == []


def test_a_checkout_without_a_record_anywhere_is_still_told_to_init(tmp_path, capsys):
    assert main(["--root", str(tmp_path), "context", "brief", "--level", "1"]) == 2
    assert "Run aek init" in capsys.readouterr().err
