"""The lead builds by default, and the verifier stays in a copy nobody built in."""

# ruff: noqa: F401, F811 - pytest finds the imported fixtures by name

import json

import pytest
from test_agent_notes import FAIL, HANDOFF, PASS, PROGRESS, TASK, git, team, three

from aek import notes
from aek.core import Error, Store, get, put

SUBMIT = ("handoff", "--to", "verifier", "--commit", "HEAD")


@pytest.fixture
def pair(team):
    team.join("lead", "verifier")
    return team


def add_copy(group, name):
    group.copies[name] = group.base / name
    git(group.root, "worktree", "add", "-q", "--detach", str(group.copies[name]))


def lead_submits(group, value=2):
    code = group.commit("lead", value)
    number = group.send("lead", *SUBMIT, text=HANDOFF)["id"]
    group.note("verifier", "read", number)
    group.note("verifier", "done", number, "--outcome", "accepted")
    group.view(code)
    return code


def review(group, code, verdict="pass"):
    passed = verdict == "pass"
    return group.send("verifier", "review", "--verdict", verdict, "--check", group.check(code, passed),
                      text=PASS if passed else FAIL)


def confirm(group, seat, number):
    group.note(seat, "read", number)
    group.note(seat, "done", number, "--outcome", "confirmed")


def finish(group, code, match=None):
    if match is None:
        group.ok("lead", "handoff", "create", "final", "--data", "-", text=json.dumps(
            {"task_id": TASK, "objective": "Parse durations", "next_action": "Merge"}))
    group.view(code, "lead")
    call = ("workflow", "step", TASK, "record", "--data", "-", "--as", group.who["lead"])
    data = json.dumps({"handoff": "final", "summary": "Parsed"})
    if match:
        return group.no("lead", *call, text=data, match=match)
    return group.ok("lead", *call, text=data)["stage"]


def edit_seats(group, change):
    """Change the stored seats, to stand in for a task that an older AEK wrote."""
    with Store(group.root).transaction() as conn:
        entry = get(conn, notes.TASK, TASK)
        change(entry)
        put(conn, notes.TASK, TASK, entry, replace=True)


def seats(group):
    with Store(group.root).transaction(write=False) as conn:
        return get(conn, notes.TASK, TASK)


# The lead builds


def test_the_lead_submits_gets_the_review_and_finishes_without_a_builder(pair):
    first = lead_submits(pair, 1)
    assert pair.task()["stage"] == "VERIFY"
    failed = review(pair, first, "fail")
    assert failed["to"] == ["lead"] and failed["stage"] == "DIAGNOSE_OR_RESEARCH"
    confirm(pair, "lead", failed["id"])
    pair.diagnose(["Carry minutes"], "--as", pair.who["lead"], mark="two")
    code = lead_submits(pair, 2)
    passed = review(pair, code)
    assert passed["to"] == ["lead"] and passed["stage"] == "RECORD"
    finish(pair, code, match="lead still has to confirm review")
    confirm(pair, "lead", passed["id"])
    assert finish(pair, code) == "COMPLETE"


def test_the_lead_can_submit_with_a_workflow_step_and_then_hand_off(pair):
    pair.commit("lead", 2)
    pair.step("execute", {"summary": "done"}, "--as", pair.who["lead"])
    pair.send("lead", *SUBMIT, text=HANDOFF)
    assert seats(pair)["version"]["by"] == "lead"


def test_the_lead_cannot_submit_while_a_builder_holds_a_seat(three):
    three.commit("lead", 1)
    data = json.dumps({"summary": "done"})
    step = ("workflow", "step", TASK, "execute", "--data", "-", "--as", three.who["lead"])
    three.no("lead", *step, text=data, match="builder-1.1 holds a seat")
    three.send("lead", *SUBMIT, text=HANDOFF, match="builder-1.1 holds a seat")
    assert three.task()["stage"] == "EXECUTE" and seats(three)["version"] is None
    three.ok("lead", "agent", "release", TASK, "--seat", "builder-1", "--reason", "done", "--as", three.who["lead"])
    lead_submits(three)
    assert three.task()["stage"] == "VERIFY"


def test_a_lead_that_replaces_a_builder_is_not_stuck_on_its_old_review(three):
    code, _ = three.submit(1)
    old = review(three, code, "fail")
    assert old["to"] == ["builder-1", "lead"]
    three.ok("lead", "agent", "release", TASK, "--seat", "builder-1", "--reason", "gone", "--as", three.who["lead"])
    three.note("lead", "read", old["id"])
    three.diagnose(["Again"], "--as", three.who["lead"], mark="two")
    code = lead_submits(three)
    confirm(three, "lead", review(three, code)["id"])
    assert finish(three, code) == "COMPLETE"


# The verifier's copy


def test_a_verifier_cannot_join_in_the_leads_copy(team):
    team.join("lead")
    team.no("lead", "agent", "join", TASK, "--seat", "verifier", match="separate copies")


def test_the_leads_old_copy_stays_closed_to_verifiers_after_a_take_over(team):
    add_copy(team, "desk")
    team.ok("desk", "agent", "join", TASK, "--seat", "lead")
    team.ok("lead", "agent", "join", TASK, "--seat", "lead", "--take-over", "session gone")
    team.no("desk", "agent", "join", TASK, "--seat", "verifier", match="separate copies")
    team.no("lead", "agent", "join", TASK, "--seat", "verifier", match="separate copies")


def test_a_builders_copy_stays_closed_to_verifiers_after_a_release(three):
    three.ok("lead", "agent", "release", TASK, "--seat", "builder-1", "--reason", "done", "--as", three.who["lead"])
    three.no("builder-1", "agent", "join", TASK, "--seat", "verifier-2", match="separate copies")


def test_a_builder_cannot_join_in_a_verifiers_copy(pair):
    pair.no("verifier", "agent", "join", TASK, "--seat", "builder-1", match="separate copies")


def test_a_lead_can_always_take_over_but_then_the_verifier_has_to_move(team):
    add_copy(team, "desk")
    team.ok("desk", "agent", "join", TASK, "--seat", "lead")
    old = team.ok("lead", "agent", "join", TASK, "--seat", "verifier")["you"]
    team.who["lead"] = team.ok("lead", "agent", "join", TASK, "--seat", "lead", "--take-over", "desk is gone")["you"]
    team.commit("lead", 2)
    team.send("lead", *SUBMIT, text=HANDOFF, match="separate copies")
    team.ok("lead", "agent", "release", TASK, "--seat", "verifier", "--reason", "moves", "--as", team.who["lead"])
    team.no("lead", "note", "list", "--as", old, match="no longer holds")
    team.send("lead", *SUBMIT, text=HANDOFF)
    team.no("lead", "agent", "join", TASK, "--seat", "verifier", match="separate copies")
    team.join("verifier")
    assert team.note("verifier", "list")["waiting"] == 1


def test_tasks_from_before_the_upgrade_close_the_leads_copy_too(team):
    add_copy(team, "desk")
    team.ok("desk", "agent", "join", TASK, "--seat", "lead")
    edit_seats(team, lambda entry: entry["places"].pop("lead", None))
    team.no("desk", "agent", "join", TASK, "--seat", "verifier", match="separate copies")
    team.ok("lead", "agent", "join", TASK, "--seat", "lead", "--take-over", "session gone")
    team.no("desk", "agent", "join", TASK, "--seat", "verifier", match="separate copies")


def test_a_verifier_who_joined_the_leads_copy_before_the_upgrade_cannot_review(three):
    code, _ = three.submit(2)
    three.view(code, "lead")

    def move(entry):
        entry["places"].pop("lead", None)
        entry["seats"]["verifier"]["checkout"] = entry["seats"]["lead"]["checkout"]

    edit_seats(three, move)
    three.copies["verifier"] = three.root
    three.send("verifier", "review", "--verdict", "pass", "--check", three.check(code), text=PASS,
               match="separate copies")
    assert three.task()["stage"] == "VERIFY"


# What each seat sees


def test_the_verifier_sees_the_leads_progress_only_after_its_verdict(pair):
    progress = pair.send("lead", "progress", text=PROGRESS)["id"]
    pair.note("verifier", "read", progress, match="Record your verdict")
    code = lead_submits(pair)
    pair.note("verifier", "read", progress, match="Record your verdict")
    review(pair, code)
    assert "minutes come next" in pair.note("verifier", "read", progress)["text"]


def test_a_verdict_on_one_version_does_not_open_progress_on_the_next(pair):
    review(pair, lead_submits(pair, 1), "fail")
    progress = pair.send("lead", "progress", text=PROGRESS)["id"]
    pair.note("verifier", "read", progress, match="Record your verdict")
    helper = pair.ok("verifier", "agent", "join", TASK, "--seat", "helper-1")["you"]
    pair.no("verifier", "note", "read", progress, "--as", helper, match="Record your verdict")


def test_the_lead_reads_a_copy_of_the_review_of_a_builders_version(three):
    code, _ = three.submit(2)
    passed = review(three, code)
    assert passed["to"] == ["builder-1", "lead"]
    confirm(three, "builder-1", passed["id"])
    finish(three, code, match="lead still has to read review")
    three.note("lead", "read", passed["id"])
    assert finish(three, code) == "COMPLETE"


@pytest.mark.parametrize("read_first", [True, False])
def test_a_released_builder_does_not_block_the_finish(three, read_first):
    code, _ = three.submit(2)
    passed = review(three, code)["id"]
    if read_first:
        three.note("lead", "read", passed)
    three.ok("lead", "agent", "release", TASK, "--seat", "builder-1", "--reason", "gone", "--as", three.who["lead"])
    if not read_first:
        finish(three, code, match="lead still has to read review")
        three.note("lead", "read", passed)
    assert finish(three, code) == "COMPLETE"
    assert "has to" not in (three.vault / "Board.md").read_text()


def test_the_same_handoff_text_submits_when_the_first_note_did_not(pair):
    pair.commit("lead", 2)
    first = pair.send("lead", *SUBMIT, text=HANDOFF)["id"]
    assert pair.send("lead", *SUBMIT, text=HANDOFF)["id"] == first
    edit_seats(pair, lambda entry: entry.update(version=None))  # a lead's handoff submitted nothing before
    second = pair.send("lead", *SUBMIT, text=HANDOFF)["id"]
    assert second != first and seats(pair)["version"]["note"] == second
    assert [row["id"] for row in pair.note("verifier", "list")["notes"]] == [second]


def test_an_assignment_nobody_returned_is_refused_without_a_crash(pair):
    review(pair, lead_submits(pair))
    entry = {"id": "a1", "task_id": TASK, "state": "confirmed"}
    with Store(pair.root).transaction(write=False) as conn, pytest.raises(Error, match="no passing review"):
        notes.guard_assignment(conn, entry, "verify", {}, pair.who["verifier"], str(pair.copies["verifier"]))


def test_a_join_stores_the_hosts_session_when_there_is_one(team):
    team.monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "50aa9e60-644c")
    team.join("lead")
    team.monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "not an id\n")
    team.join("verifier")
    team.monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    team.join("builder-1")
    held = seats(team)["seats"]
    assert held["lead"]["session"] == "50aa9e60-644c"
    assert "session" not in held["verifier"] and "session" not in held["builder-1"]


def test_a_missing_review_asks_for_a_new_session(pair):
    code = pair.commit("lead", 2)
    pair.send("lead", *SUBMIT, text=HANDOFF)
    finish(pair, code, match="verifier.1 has not reviewed it yet")
    pair.ok("lead", "agent", "release", TASK, "--seat", "verifier", "--reason", "gone", "--as", pair.who["lead"])
    finish(pair, code, match="Have a new session review it")
