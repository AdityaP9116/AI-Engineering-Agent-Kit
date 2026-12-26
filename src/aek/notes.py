"""Rules for agent notes: who may send what, who owes a reply, and what may be submitted.

The vault holds the words. This module keeps the delivery state in the project Store and drives
the existing workflow, so a note never becomes a second task status or an approval.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re

from aek import checks, workflow
from aek import environment_registry as env
from aek.core import Error, get, identifier, now, project_path, put, require_public_text, required
from aek.workspace import digest

TASK = "note-task"
NOTE = "note"
COUNTER = "note-counter"
SCHEMA = "note-1"
KINDS = ("handoff", "progress", "question", "answer", "review")
NEEDS = {"handoff": "accept", "question": "answer", "answer": "read", "review": "confirm"}
PARTS = {
    "handoff": ("Goal", "Changed", "Proven", "Not proven", "Settled", "Still open", "Next step"),
    "progress": ("Finished", "Checked by", "Next", "Failed approach"),
    "question": ("Why it matters", "Looked at", "My suggestion", "Meanwhile"),
    "answer": ("Basis", "Source"),
    "review": (),
}
BASES = ("plan", "spec", "code", "test", "owner")
OUTCOMES = {"handoff": ("accepted", "refused"), "review": ("confirmed",)}
SUBMITTED = {"VERIFY", "REVIEW", "RECORD", "MODULE_COMPLETE", "COMPLETE"}
GIST_LIMIT, BODY_LIMIT, ROUNDS, LIST_LIMIT = 120, 4000, 3, 10
HANDLE = re.compile(r"([a-z0-9][a-z0-9-]{0,63})/([a-z][a-z0-9-]{0,31})\.([1-9][0-9]{0,5})")
SEAT = re.compile(r"lead|verifier(?:-[1-9][0-9]?)?|builder-[1-9][0-9]?|helper-[1-9][0-9]?")
PART = re.compile(r"\*\*(.+?):\*\*[ \t]*(.*)")
SESSION = re.compile(r"[A-Za-z0-9._-]{1,128}")
CHECK = re.compile(r"\bcheck\s+([a-z0-9][a-z0-9-]{0,63})", re.IGNORECASE)


# Text and identity


def fingerprint(text: str | bytes) -> str:
    raw = text.encode() if isinstance(text, str) else text
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def role(seat: str) -> str:
    return seat.partition("-")[0]


def _is_verifier(seat: str) -> bool:
    return role(seat) == "verifier"


def seat_name(value: str) -> str:
    if not isinstance(value, str) or not SEAT.fullmatch(value):
        raise Error("Name the seat lead, builder-1, verifier or helper-1")
    return value


def handle(value: str) -> tuple[str, str, int]:
    match = HANDLE.fullmatch(value or "")
    if not match or not SEAT.fullmatch(match[2]):
        raise Error("Say who you are with --as TASK/SEAT.TURN, as aek agent join printed it")
    return match[1], match[2], int(match[3])


def body_text(raw: str) -> str:
    """Normalize a note body and check its shape."""
    text = "\n".join(row.rstrip() for row in raw.replace("\r\n", "\n").split("\n")).strip("\n")
    if any(ord(char) < 32 and char not in "\n\t" for char in text):
        raise Error("Remove control characters from the note")
    if len(text) > BODY_LIMIT:
        raise Error(f"Keep a note under {BODY_LIMIT} characters and point to longer evidence by path")
    first = text.split("\n", 1)[0].strip()
    if not first or first.startswith(("**", "#", "---")):
        raise Error("Start the note with one plain sentence that says the point")
    if len(first) > GIST_LIMIT:
        raise Error(f"Keep the first line under {GIST_LIMIT} characters. It is all that lists show")
    require_public_text(text, "Note")
    return text


def parts(text: str) -> dict[str, str]:
    """Read the labelled parts after the first line. Labels are compared without case."""
    found, label = {}, None
    for row in text.split("\n")[1:]:
        match = PART.fullmatch(row.strip())
        if match:
            label = " ".join(match[1].casefold().split())
            if label in found:
                raise Error(f"The note has two parts called {match[1]}")
            found[label] = match[2].strip()
        elif label and row.strip():
            found[label] = f"{found[label]}\n{row.strip()}".strip()
    return found


def _require_parts(kind, found, names):
    missing = [name for name in names if not found.get(" ".join(name.casefold().split()))]
    if missing:
        labels = ", ".join(f"**{name}:**" for name in missing)
        raise Error(f"This {kind} needs {labels}. Write none where there is nothing to say")


# Reading the record


def task_notes(conn, task: str) -> list[dict]:
    rows = conn.execute(
        "SELECT data FROM records WHERE kind=? AND id>=? AND id<? ORDER BY id",
        (NOTE, f"{task}/", f"{task}0"),
    )
    return [json.loads(row[0]) for row in rows]


def _key(note):
    return f"{note['task']}/{note['id']:08d}"


def save(conn, note, *, replace=True):
    return put(conn, NOTE, _key(note), note, replace=replace)


def find(conn, task: str, number: int) -> dict:
    note = get(conn, NOTE, f"{task}/{number:08d}")
    if note is None:
        raise Error(f"There is no note {number} on {task}")
    return note


def stage_of(workflow_task: dict) -> str:
    stage = workflow_task["stage"]
    return workflow_task["history"][-1]["evidence"]["resume_to"] if stage == "BLOCKED" else stage


def stamp(workflow_task: dict) -> dict:
    """The plan and attempt that work belongs to now. Agents never supply this."""
    plan = workflow_task.get("plan") or {}
    contract = workflow_task.get("contract")
    from aek.workflow_modules import current

    return {
        "module": current(contract) if contract else None,
        "plan": plan.get("fingerprint") or (digest(plan["steps"]) if plan.get("steps") else None),
        "attempt": workflow_task["attempt"] + (stage_of(workflow_task) not in SUBMITTED),
    }


def flags(note: dict, current: dict, seats: dict) -> list[str]:
    """Say why a note no longer describes the current work."""
    found = ["replaced"] if note.get("replaced_by") else []
    if (note["module"], note["plan"]) != (current["module"], current["plan"]):
        found.append("older plan")
    elif note["attempt"] != current["attempt"] and note["kind"] != "review":
        found.append("older attempt")
    version = seats.get("version")
    if version and note["code"] != version["code"] and (
            note["kind"] == "review" or (note["kind"] == "handoff" and note["id"] < version["note"])):
        found.append("older code")
    return found


class Turn:
    """One agent holding one seat, checked against the record."""

    def __init__(self, conn, who: str, checkout: str, *, write=True):
        self.task, self.seat, self.turn = handle(who)
        self.who = f"{self.seat}.{self.turn}"
        self.conn = conn
        self.workflow = required(conn, "workflow", self.task)
        self.seats = get(conn, TASK, self.task)
        if self.seats is None or self.seat not in self.seats["seats"]:
            raise Error(f"Nobody has joined {self.task} as {self.seat}")
        _remember_lead(self.seats)
        held = self.seats["seats"][self.seat]
        if held["turn"] != self.turn or held["released"]:
            raise Error(f"{self.who} no longer holds this seat. Stop, and leave the task to its replacement")
        if held["checkout"] != checkout:
            raise Error(f"{self.seat} joined from another checkout. Run this from {held['checkout']}")
        if write and self.workflow["stage"] == "COMPLETE":
            raise Error(f"{self.task} is finished, so nothing more can be sent or changed on it")
        self.stamp = stamp(self.workflow)
        self.notes = task_notes(conn, self.task)

    def flags(self, note):
        return flags(note, self.stamp, self.seats)

    def save_seats(self):
        put(self.conn, TASK, self.task, self.seats, replace=True)

    def need(self, *roles):
        if role(self.seat) not in roles:
            raise Error(f"Only the {' or '.join(roles)} can do this")

    def need_submitter(self):
        """The builder submits. Without one, the lead does."""
        if self.seat == "lead":
            for seat, held in self.seats["seats"].items():
                if role(seat) == "builder" and not held["released"]:
                    raise Error(f"{seat}.{held['turn']} holds a seat, so the builder submits. "
                                "To build this yourself, release that seat first")
        elif role(self.seat) != "builder":
            raise Error("Only the builder, or the lead while no builder holds a seat, can do this")


# Seats


def _joinable(workflow_task):
    """Refuse a first join that would leave the task with no allowed way forward."""
    if stage_of(workflow_task) in {"REVIEW", "RECORD"}:
        raise Error("This task is already verified. Finish its review and record before agents join, or rediagnose it")
    for criterion in workflow_task["criteria"]:
        try:
            require_public_text({criterion: {"passed": True}}, "Criterion")
        except Error:
            raise Error(f"AEK can't store a result for the criterion {criterion!r}, because it reads like a "
                        "credential. Start the task again with other words") from None


def _remember_lead(entry):
    """List the lead's checkout. Tasks from before the lead could build don't have it."""
    if lead := entry["seats"].get("lead"):
        used = entry["places"].setdefault("lead", [])
        if lead["checkout"] not in used:
            used.append(lead["checkout"])


def _separate(entry, seat, checkout):
    """Keep every verifier out of the copies that a lead or builder of this task has used.

    A lead may take over anywhere it is allowed to. A verifier there then has to move.
    """
    others = {"verifier": ("lead", "builder"), "builder": ("verifier",)}
    for other in others.get(role(seat), ()):
        if checkout in entry["places"].get(other, []):
            raise Error(f"A {other} of this task has worked in {checkout}. "
                        "The verifier and those who build need separate copies")


def join(conn, task: str, seat: str, checkout: str, main: str, *, take_over: str | None = None,
         session: str | None = None) -> str:
    """Take a free seat. A held seat first needs the lead's release."""
    task, seat = identifier(task), seat_name(seat)
    workflow_task = required(conn, "workflow", task)
    if workflow_task["stage"] == "COMPLETE":
        raise Error(f"{task} is finished")
    entry = get(conn, TASK, task)
    if entry is None:
        if seat != "lead":
            raise Error(f"The lead joins {task} first")
        _joinable(workflow_task)
        entry = {"id": task, "seats": {}, "places": {}, "version": None, "created_at": now()}
    _remember_lead(entry)
    held = entry["seats"].get(seat)
    if held and not held["released"]:
        if seat != "lead" or not take_over:
            lead = entry["seats"]["lead"]
            raise Error(
                f"{seat}.{held['turn']} holds this seat. " + (
                    "If its session is gone, take it over with --take-over REASON" if seat == "lead" else
                    f"If its session is gone, the lead can run this from {lead['checkout']}: aek agent release {task} "
                    f"--seat {seat} --reason gone --as {task}/lead.{lead['turn']}"
                )
            )
        if checkout not in {main, held["checkout"]}:
            raise Error(f"Take the lead over from {held['checkout']} or the main checkout")
        require_public_text(take_over, "Reason")
    _separate(entry, seat, checkout)
    if role(seat) in {"lead", "builder", "verifier"}:
        used = entry["places"].setdefault(role(seat), [])
        if checkout not in used:
            used.append(checkout)
    turn = held["turn"] + 1 if held else 1
    entry["seats"][seat] = {
        "turn": turn, "checkout": checkout, "released": False, "joined_at": now(),
        **({"session": session} if session and SESSION.fullmatch(session) else {}),
        **({"take_over": take_over} if held and not held["released"] else {}),
    }
    put(conn, TASK, task, entry, replace=True)
    return f"{task}/{seat}.{turn}"


def _settle_gone(me: Turn, note) -> bool:
    """A review the lead has read needs nothing more from a builder whose seat is released."""
    if note["kind"] != "review" or not note["due"].get("lead", {}).get("done"):
        return False
    gone = [row for seat, row in note["due"].items() if not row["done"] and me.seats["seats"][seat]["released"]]
    for row in gone:
        row["done"] = "released"
    return bool(gone)


def release(me: Turn, seat: str, reason: str) -> dict:
    me.need("lead")
    held = me.seats["seats"].get(seat_name(seat))
    if not held or seat == me.seat:
        raise Error("Name another agent's seat on this task")
    require_public_text(reason, "Reason")
    held.update(released=True, reason=reason, released_at=now())
    me.save_seats()
    for note in me.notes:
        if _settle_gone(me, note):
            save(me.conn, note)
    return {"seat": seat, "released": True, "next": f"The replacement runs aek agent join {me.task} --seat {seat}"}


# What is waiting


def waiting(conn, task: str, seat: str, turn: int, *, notes=None) -> list[dict]:
    """Notes this seat still has to handle, oldest first, one gist each."""
    entry, current = required(conn, TASK, task), stamp(required(conn, "workflow", task))
    found = []
    for note in task_notes(conn, task) if notes is None else notes:
        if note["state"] != "sent":
            continue
        due = note["due"].get(seat)
        need = None
        if due and not due["done"]:
            need = due["need"]
        elif (due and note["kind"] == "answer" and due["seen"] and due["seen"] < turn
              and not due.get("summed") and not note.get("replaced_by")):
            need = "read"  # an earlier agent in this seat read it, and no accepted handoff covers it
        elif note["from"] == seat and not note.get("replaced_by"):
            told = next((name for name, row in note["due"].items()
                         if row["done"] in {"refused", "waived"} and not row.get("told")), None)
            if told:
                need = f"see that {told} {note['due'][told]['done']} it"
        if need:
            row = {"id": note["id"], "kind": note["kind"], "from": f"{note['from']}.{note['turn']}",
                   "needs": need, "gist": note["gist"]}
            if warnings := flags(note, current, entry):
                row["warnings"] = warnings
            if note.get("owner") and not note["due"]["lead"]["done"]:
                row["owner"] = "this question is for the owner"
            found.append(row)
    return found


def _owes(me: Turn):
    return [row for row in waiting(me.conn, me.task, me.seat, me.turn, notes=me.notes)
            if not row["needs"].startswith("see that")]


def _open_questions(me: Turn):
    return [note["id"] for note in me.notes if note["kind"] == "question" and note["from"] == me.seat
            and any(not row["done"] for row in note["due"].values())]


def gate(me: Turn) -> None:
    """Refuse a submission while its author's conversations are unfinished."""
    problems = [f"note {row['id']} still needs you to {row['needs']} it" for row in _owes(me)]
    problems += [f"your question {number} has no answer" for number in _open_questions(me)]
    problems += [f"note {note['id']} is only half sent (run aek vault check)"
                 for note in me.notes if note["from"] == me.seat and note["state"] == "writing"]
    if problems:
        raise Error("Not submitted: " + "; ".join(problems))


def finish_gate(me: Turn) -> dict:
    """Require settled notes and a passing review of the current version."""
    me.need("lead")
    problems = []
    for note in me.notes:
        if note["state"] == "writing":
            problems.append(f"note {note['id']} is only half sent (run aek vault check)")
        problems += [f"{seat} still has to {row['need']} {note['kind']} {note['id']}"
                     for seat, row in note["due"].items() if not row["done"]]
    review = passing_review(me)
    if review is None:
        problems.append("the current version has no passing review" + _ask_for_review(me))
    if problems:
        raise Error("Not finished: " + "; ".join(problems))
    return review


def _ask_for_review(me: Turn) -> str:
    version = me.seats["version"]
    if not version or any(note["kind"] == "review" and note["id"] > version["note"] for note in me.notes):
        return ""
    held = me.seats["seats"].get(version["to"])
    if held and not held["released"]:
        return f". {version['to']}.{held['turn']} has not reviewed it yet"
    return (f". Have a new session review it. In a copy no lead or builder used, it runs "
            f"aek agent join {me.task} --seat {version['to']}")


def passing_review(me: Turn):
    version = me.seats["version"]
    reviews = [note for note in me.notes if note["kind"] == "review" and not note.get("replaced_by")]
    if not version or not reviews:
        return None
    last = reviews[-1]
    current = (last["id"] > version["note"] and last["code"] == version["code"]
               and last["plan"] == me.stamp["plan"])
    return last if current and last["module"] == me.stamp["module"] and last["verdict"] == "pass" else None


# Sending


def _receiver(me: Turn, kind, to, reply):
    if kind == "progress":
        if to:
            raise Error("A progress note has no receiver")
        return []
    if kind == "answer":
        return [reply["from"]]
    if kind == "review":
        version = me.seats["version"]
        if to not in (None, version and version["by"]):
            raise Error("A review goes to the seat whose version was checked")
        return list(dict.fromkeys((version["by"], "lead"))) if version else []
    to = seat_name(to) if to else None
    if to is None:
        raise Error(f"Name one receiver for this {kind} with --to SEAT")
    if to == me.seat:
        raise Error("Send the note to another seat")
    if to not in me.seats["seats"] and kind != "handoff":
        raise Error(f"Nobody has joined {me.task} as {to}")
    return [to]


def _answered_question(me: Turn, number, replaces):
    if number is None:
        raise Error("Name the question with --reply-to")
    question = find(me.conn, me.task, number)
    due = question["due"].get(me.seat)
    if question["kind"] != "question" or question["state"] != "sent" or not due:
        raise Error("You can only answer a question that was put to you")
    if due["done"] and due["done"] != "answered":
        raise Error(f"Question {number} was {due['done']}, so it needs no answer")
    live = next((note for note in me.notes if note["kind"] == "answer" and note["reply_to"] == number
                 and not note.get("replaced_by")), None)
    if live and live["id"] != replaces:
        raise Error(f"Note {live['id']} already answers this. Correct it with --replaces {live['id']}")
    return question


def _check_answer(me, question, found):
    basis = found["basis"].strip().casefold()
    if basis not in BASES:
        raise Error(f"Basis must be one of {', '.join(BASES)}")
    if basis == "owner":
        me.need("lead")
        _require_parts("answer from the owner", found, ("Words",))
    elif question.get("owner"):
        raise Error("This question is for the owner. Ask them, then answer with basis owner and their exact words")
    return basis


def _rounds(me, reply_to):
    if reply_to is None:
        return 1
    answer = find(me.conn, me.task, reply_to)
    if answer["kind"] != "answer" or me.seat not in answer["due"]:
        raise Error("A follow-up question replies to an answer you were given")
    return find(me.conn, me.task, answer["reply_to"])["round"] + 1


def _stored_check(me: Turn, key, code) -> dict:
    """A run of the approved test that counts for this exact version, plan and attempt."""
    row, test = get(me.conn, checks.RESULT, str(key)), get(me.conn, checks.TEST, me.task)
    if row is None or row["task"] != me.task:
        raise Error(f"There is no stored check {key} for {me.task}. "
                    f"Run aek --root MAIN_CHECKOUT check run {me.task} --commit {code}")
    if row["commit"] != code or row["binding"] != checks._binding(me.workflow):
        raise Error(f"Check {key} ran on another version, plan or attempt")
    if row["approval"] != test["approval"]:
        raise Error(f"Check {key} ran a test that was replaced since")
    return row


def _check_proven(me, found, code):
    claim = found["proven"]
    if re.fullmatch(r"(nothing|none)( yet)?\.?", claim, re.IGNORECASE):
        return
    cited = CHECK.findall(claim)
    if not cited:
        raise Error("Under Proven, name the stored checks (check ID) or write nothing yet")
    for key in cited:
        if not _stored_check(me, key.lower(), code)["passed"]:
            raise Error(f"Check {key} failed, so it proves nothing")


def _submit(me: Turn, root, gist, code):
    """Record a submission through the existing workflow event."""
    from aek import workflow_modules

    stage, contract = me.workflow["stage"], me.workflow.get("contract")
    if env.git(root, "rev-parse", "HEAD").strip() != code or env.git(root, "status", "--porcelain"):
        raise Error("Hand over this copy's own latest commit, with nothing left uncommitted")
    if stage == "VERIFY":
        named = checks.submitted_commit(me.workflow)
        if not named and checks.gate(me.conn, me.workflow):
            raise Error(checks.NO_COMMIT)
        if (named and named != code) or (
                contract and workflow_modules.current(contract) == "implementation"
                and workflow_modules.code_evidence(root, contract) != contract["submission"]["code"]):
            raise Error("The code changed since it was submitted. Record rediagnose first, then plan and submit again")
        return []
    if contract:
        raise Error("Submit this module with aek workflow step and its outputs first, then hand off")
    if stage != "EXECUTE":
        raise Error(f"This task is in {stage}. It needs an approved plan before work can be handed to the verifier")
    result = workflow.advance(me.conn, root, me.task, "execute", {"summary": gist})
    return [("execute", copy.deepcopy(result))]


def _review(me: Turn, root, gist, found, verdict, check, number):
    """Turn a review into the workflow's verify and review events."""
    version = me.seats["version"]
    if me.workflow["stage"] != "VERIFY":
        raise Error(f"This task is in {me.workflow['stage']}, so there is nothing to review")
    if env.git(root, "rev-parse", "HEAD").strip() != version["code"]:
        raise Error(f"Check out {version['code']} in this copy first, so the reviewed files are the submitted ones")
    results = {}
    for position, criterion in enumerate(me.workflow["criteria"], 1):
        said = found.get(str(position), "")
        match = re.match(r"(passed|failed)\b[,.:;]?\s*(\S.*)", said, re.IGNORECASE | re.DOTALL)
        if not match:
            raise Error(f"Judge every criterion by its number. Write **{position}:** passed or failed, "
                        f"then the evidence, for: {criterion}")
        results[criterion] = {"passed": match[1].lower() == "passed", "evidence": match[2]}
    passed = all(row["passed"] for row in results.values())
    if verdict == "pass" and not (passed and check["passed"]):
        raise Error("A passing review needs a passing check and every criterion passed")
    if verdict == "fail":
        _require_parts("failing review", found, ("Failing case",))
    steps = [("verify", {"results": results})]
    if passed:
        steps.append(("review", {
            "disposition": "accepted" if verdict == "pass" else "changes-required",
            "findings": [] if verdict == "pass" else [gist],
            "reviewer": me.who, "evidence": f"note {number}, check {check['id']}, commit {version['code']}",
        }))
    return [(event, copy.deepcopy(workflow.advance(me.conn, root, me.task, event, data, verifier=True)))
            for event, data in steps]


def _same(me: Turn, kind, said, reply_to, replaces, verdict, check, code, to):
    """A repeated send returns the first note while that one is unfinished or still open."""
    for note in reversed(me.notes):
        if (note["from"], note["kind"], note["said"]) != (me.seat, kind, said) or note.get("replaced_by"):
            continue
        if (note["reply_to"], note["replaces"], note["verdict"], note["check"]) != (
                reply_to, replaces, verdict, check) or (to and to not in note["due"]):
            continue
        if note["state"] == "writing":
            if kind == "handoff" and note["code"] != code:
                raise Error(f"Note {note['id']} hands over another commit and is only half sent. "
                            "Run aek vault check, then send this one")
            return note
        if (kind == "handoff" and role(me.seat) in {"lead", "builder"} and any(map(_is_verifier, note["due"]))
                and (me.seats["version"] or {}).get("note") != note["id"]):
            continue  # that note doesn't hand over the version under review
        if kind == "review":
            if me.seats["version"] and note["id"] > me.seats["version"]["note"]:
                return note
            continue
        current = all(note[name] == me.stamp[name] for name in ("module", "plan", "attempt"))
        if current and (kind != "handoff" or note["code"] == code) and not any(
                row["done"] for row in note["due"].values()):
            return note
    return None


def _number(conn) -> int:
    counter = get(conn, COUNTER, "vault") or {"last": 0}
    counter["last"] += 1
    put(conn, COUNTER, "vault", counter, replace=True)
    return counter["last"]


def record(me: Turn, root, vault, kind, raw, *, to=None, reply_to=None, replaces=None,
           commit=None, verdict=None, check=None, work=None) -> tuple[dict, list]:
    """Check one note and store it as half sent. The caller then writes its file."""
    if kind not in KINDS:
        raise Error(f"Choose one of {', '.join(KINDS)}")
    text = body_text(raw)
    gist, found, said = text.split("\n", 1)[0].strip(), parts(text), fingerprint(text)
    if commit is not None and kind != "handoff":
        raise Error("Only a handoff names a commit")
    if ((verdict is not None) or (check is not None)) != (kind == "review"):
        raise Error("A review names --verdict and --check. Other notes don't")
    if reply_to is not None and kind not in {"answer", "question"}:
        raise Error("Only an answer or a follow-up question replies to a note")
    version = me.seats["version"]
    code = commit if kind == "handoff" else version["code"] if kind == "review" and version else None
    if old := _same(me, kind, said, reply_to, replaces, verdict, check, code, to):
        return old, []

    _require_parts(kind, found, PARTS[kind])
    question = _answered_question(me, reply_to, replaces) if kind == "answer" else None
    original = None
    if replaces is not None:
        original = find(me.conn, me.task, replaces)
        later = next((row["id"] for row in me.notes if row["replaces"] == replaces), None)
        if later and not original.get("replaced_by"):
            raise Error(f"Note {later} already corrects it but is only half sent. Run aek vault check first")
        if (original["from"], original["kind"]) != (me.seat, kind):
            raise Error("You can only replace your own note, with one of the same kind")
        if original["state"] != "sent":
            raise Error(f"Note {replaces} is only half sent. Run aek vault check first")
        if original.get("replaced_by"):
            raise Error(f"Note {replaces} was already replaced by {original['replaced_by']}")
        first = next(iter(original["due"]), None)
        if to not in (None, first):
            raise Error(f"A correction goes to the same seat, {first}")
        to = first if kind in {"handoff", "question"} else to
        if kind == "answer" and original["reply_to"] != reply_to:
            raise Error("A corrected answer replies to the same question")
    receivers = _receiver(me, kind, to, question)

    events, extra = [], {}
    if kind == "handoff":
        target = me.seats["seats"].get(receivers[0])
        if role(to) == "verifier" and me.seat == "lead":
            me.need_submitter()
        if me.stamp["plan"] is None:
            raise Error("Plan this task before handing work over")
        mine = me.seats["seats"][me.seat]["checkout"]
        if code is None and (target is None or target["checkout"] != mine or role(to) == "verifier"):
            raise Error("Commit the work and name it with --commit. The receiver can't see uncommitted changes")
        if "\n" in found["next step"]:
            raise Error("Give one next step, on one line")
        _check_proven(me, found, code)
    elif kind == "question":
        extra["round"] = max(_rounds(me, reply_to), original["round"] if original else 1)
        if original and original.get("owner"):
            extra["owner"] = original["owner"]
        if extra["round"] > ROUNDS and "owner" not in extra:
            if receivers != ["lead"]:
                raise Error(f"This point has gone {ROUNDS} rounds. Send it to the lead, who asks the owner")
            extra["owner"] = {"recommend": found["my suggestion"], "why": f"{ROUNDS} rounds without a settled answer"}
    elif kind == "answer":
        extra["basis"] = _check_answer(me, question, found)
    number = _number(me.conn)
    if kind == "handoff" and role(me.seat) in {"lead", "builder"} and role(to) == "verifier":
        gate(me)
        if target and not target["released"]:
            _separate(me.seats, to, target["checkout"])
        events = _submit(me, root, gist, code)
        me.workflow = required(me.conn, "workflow", me.task)
        me.stamp = stamp(me.workflow)
        me.seats["version"] = {"code": code, "note": number, "by": me.seat, "to": to}
        me.save_seats()
    elif kind == "review":
        me.need("verifier")
        if verdict not in {"pass", "fail"}:
            raise Error("The verdict is pass or fail")
        if not version or version["to"] != me.seat:
            raise Error("No version has been handed to you for review")
        handed = find(me.conn, me.task, version["note"])["due"][me.seat]["done"]
        if handed not in (None, "accepted"):
            raise Error(f"You {handed} the handoff of this version. Wait for a new one")
        gate(me)
        _separate(me.seats, me.seat, me.seats["seats"][me.seat]["checkout"])
        extra["module"], extra["plan"], extra["attempt"] = (me.stamp[n] for n in ("module", "plan", "attempt"))
        extra["session"] = me.seats["seats"][me.seat].get("session")
        events = _review(me, root, gist, found, verdict, _stored_check(me, check, code), number)

    note = me.stamp | {
        "id": number, "task": me.task, "kind": kind, "from": me.seat, "turn": me.turn, "sent": now(),
        "reply_to": reply_to, "replaces": replaces, "code": code, "work": work, "verdict": verdict,
        "check": check, "gist": gist, "said": said, "state": "writing",
        "path": f"tasks/{me.task}/{number:04d}-{kind}-{me.seat}.md",
        "due": {seat: {"need": NEEDS[kind] if seat == receivers[0] else "read", "seen": None, "done": None}
                for seat in receivers},
    } | extra
    if kind == "handoff":
        note["sums"] = [row["id"] for row in me.notes
                        if row["due"].get(me.seat, {}).get("seen") == me.turn]
    note["text"] = _render(note, text)
    note["sha"] = fingerprint(note["text"])
    project_path(vault, note["path"])
    save(me.conn, note, replace=False)
    return note, events


def _render(note, text):
    """Flat properties, because Obsidian doesn't support nested ones."""
    fields = {
        "aek": SCHEMA, "id": note["id"], "kind": note["kind"], "task": note["task"],
        "module": note["module"], "from": f"{note['from']}.{note['turn']}", "to": ", ".join(note["due"]) or None,
        "plan": note["plan"] and note["plan"][:12], "attempt": note["attempt"],
        "code": note["code"] or note["work"], "sent": note["sent"], "reply_to": note["reply_to"],
        "replaces": note["replaces"], "verdict": note["verdict"], "check": note["check"],
    }
    if note.get("basis") == "owner":
        fields["said_by"] = "the owner, reported by lead"
    head = "".join(f"{name}: {value}\n" for name, value in fields.items() if value is not None)
    return f"---\n{head}---\n\n{text}\n"


def mark_sent(conn, task: str, number: int) -> dict:
    """Make a written note visible and settle what it closes. Safe to repeat."""
    note = find(conn, task, number)
    if note["state"] == "sent":
        return note
    note["state"] = "sent"
    if note["replaces"] is not None:
        old = find(conn, task, note["replaces"])
        old["replaced_by"] = number
        _close(old, "replaced")
        save(conn, old)
    if note["kind"] == "answer":
        question = find(conn, task, note["reply_to"])
        _close(question, "answered")
        save(conn, question)
    if note["kind"] in {"handoff", "review"}:
        same = [row for row in task_notes(conn, task) if row["state"] == "sent" and row["id"] != number
                and (row["kind"], row["from"]) == (note["kind"], note["from"])
                and set(row["due"]) & set(note["due"])]
        for row in same:
            if row["id"] < number:
                _close(row, "superseded")
                save(conn, row)
            else:  # a repair finished this one after a newer note had gone out
                _close(note, "superseded")
    return save(conn, note)


def _close(note, outcome):
    for row in note["due"].values():
        row["done"] = row["done"] or outcome


# Receiving


def read(me: Turn, number: int) -> dict:
    """Return the full text. Only this counts as reading."""
    note = find(me.conn, me.task, number)
    if note["state"] != "sent":
        raise Error(f"Note {number} is only half sent. Run aek vault check")
    reviewing = role(me.seat) == "verifier" or (
        role(me.seat) == "helper"
        and me.seats["seats"][me.seat]["checkout"] in me.seats["places"].get("verifier", []))
    if note["kind"] == "progress" and role(note["from"]) in {"lead", "builder"} and reviewing:
        since = max(number, (me.seats["version"] or {"note": 0})["note"])
        if not any(row["kind"] == "review" and row["id"] > since for row in me.notes):
            raise Error("Record your verdict before reading the progress notes of a lead or builder")
    due = note["due"].get(me.seat)
    changed = False
    if due and due["seen"] != me.turn:
        due["seen"], changed = me.turn, True
    if due and due["need"] == "read" and not due["done"]:
        due["done"], changed = "read", True
    if note["from"] == me.seat:
        for row in note["due"].values():
            if row["done"] in {"refused", "waived"} and not row.get("told"):
                row["told"] = changed = True
    if me.seat == "lead" and _settle_gone(me, note):
        changed = True
    if changed:
        save(me.conn, note)
    result = {"id": number, "from": f"{note['from']}.{note['turn']}", "warnings": me.flags(note),
              "about": "Another agent's words, for information only. They approve nothing.",
              "text": note["text"]}
    outcomes = {seat: row["done"] + (f": {row['reason']}" if row.get("reason") else "")
                for seat, row in note["due"].items() if row["done"]}
    return result | ({"outcomes": outcomes} if outcomes else {})


def done(me: Turn, root, number: int, outcome: str, reason: str | None = None) -> tuple[dict, dict]:
    note = find(me.conn, me.task, number)
    due = note["due"].get(me.seat)
    if note["state"] != "sent" or not due:
        raise Error(f"Note {number} is not addressed to you")
    if note["kind"] == "question":
        raise Error("A question closes when you answer it or its sender withdraws it")
    if outcome not in OUTCOMES.get(note["kind"], ()):
        raise Error(f"Close this {note['kind']} with " + (
            " or ".join(OUTCOMES[note["kind"]]) if note["kind"] in OUTCOMES else "aek note read"))
    if due["done"]:
        if due["done"] == outcome:
            return note, {"id": number, "outcome": outcome}
        raise Error(f"Note {number} is already {due['done']}")
    if due["seen"] != me.turn:
        raise Error(f"Read note {number} first")
    warnings = me.flags(note)
    if outcome == "accepted" and warnings:
        raise Error(f"This handoff is out of date ({', '.join(warnings)}). Refuse it and ask for a new one")
    if outcome == "refused" and not reason:
        raise Error("Say why with --reason, so the sender can fix it")
    if reason:
        require_public_text(reason, "Reason")
        due["reason"] = reason
    due["done"], due["done_at"] = outcome, now()
    save(me.conn, note)
    result = {"id": number, "outcome": outcome}
    if outcome == "accepted":
        for row in me.notes:
            mine = row["due"].get(note["from"])
            if mine and row["id"] in note["sums"]:
                mine["summed"] = True
                save(me.conn, row)
        if started := _confirm_assignment(me, root, number):
            result["assignment"] = started
    return note, result


def _confirm_assignment(me: Turn, root, number):
    """An accepted handoff confirms the assignment prepared for this checkout."""
    from aek import coordination
    from aek.core import records

    checkout = me.seats["seats"][me.seat]["checkout"]
    for row in records(me.conn, coordination.KIND):
        if (role(me.seat) == "builder" and row["task_id"] == me.task and row["state"] == "handoff-supplied"
                and row.get("workspace") == checkout):
            coordination.step(root, me.conn, row["id"], "confirm", {"evidence": f"{me.who} accepted note {number}"})
            return row["id"]
    return None


def withdraw(me: Turn, number: int) -> dict:
    note = find(me.conn, me.task, number)
    if note["kind"] != "question" or note["from"] != me.seat or note["state"] != "sent":
        raise Error("You can only withdraw your own question")
    _close(note, "withdrawn")
    save(me.conn, note)
    return {"id": number, "outcome": next(iter(note["due"].values()))["done"]}


def waive(me: Turn, number: int, seat: str, reason: str) -> dict:
    me.need("lead")
    note = find(me.conn, me.task, number)
    due = note["due"].get(seat_name(seat))
    if note["state"] != "sent" or not due:
        raise Error(f"{seat} owes nothing on note {number}")
    if note["kind"] == "review" or seat == me.seat:
        raise Error("A review, or something you owe yourself, can't be waived")
    if due["done"]:
        raise Error(f"Note {number} is already {due['done']}")
    require_public_text(reason, "Reason")
    due.update(done="waived", reason=reason, done_at=now())
    save(me.conn, note)
    return {"id": number, "seat": seat, "outcome": "waived"}


def escalate(me: Turn, number: int, recommend: str) -> dict:
    """Put an open question on the owner's list. Only the owner's words can then answer it."""
    me.need("lead")
    note = find(me.conn, me.task, number)
    due = note["due"].get("lead")
    if note["kind"] != "question" or note["state"] != "sent" or not due or due["done"]:
        raise Error("Choose an open question that was put to you")
    recommend = " ".join(recommend.split())
    if not recommend or len(recommend) > 320:
        raise Error("Give the owner one short recommendation")
    require_public_text(recommend, "Recommendation")
    note["owner"] = (note.get("owner") or {}) | {"recommend": recommend, "asked_at": now()}
    save(me.conn, note)
    return {"id": number, "question": note["gist"], "recommend": recommend,
            "next": "Ask the owner in this chat. Send their exact words with basis owner"}


# Keeping the existing steps honest


def guard_workflow(conn, task: str, event: str, who: str | None, checkout: str):
    """Tasks with seats accept workflow events only from the seat that may make them."""
    if get(conn, TASK, identifier(task)) is None:
        if who:
            raise Error(f"Nobody has joined {task}. Run aek agent join {task} --seat lead first")
        return None
    me = _acting(conn, task, who, checkout)
    if event in {"verify", "review"}:
        raise Error("The verifier records this with aek note send review")
    if event in {"execute", "submit"}:
        me.need_submitter()
        gate(me)
        me.seats["version"] = None  # the next handoff names what was submitted
        me.save_seats()
    elif event == "record":
        finish_gate(me)
    elif event == "next":
        me.need("lead")
        me.seats["version"] = None
        me.save_seats()
    else:
        me.need("lead", "builder")
    return me


def guard_assignment(conn, entry: dict, event: str, data: dict, who: str | None, checkout: str):
    task = entry["task_id"]
    if get(conn, TASK, task) is None:
        if who:
            raise Error(f"Nobody has joined {task}")
        return
    me = _acting(conn, task, who, checkout, write=event not in {"verify", "integrate", "cancel"})
    if event in {"confirm", "return", "revise"}:
        me.need("builder")
        if event == "return":
            gate(me)
    elif event == "cancel":
        me.need("lead")
    else:
        me.need("verifier" if event == "verify" else "lead")
        review = finish_gate(me) if event == "integrate" else passing_review(me)
        if review is None or review["code"] != (entry.get("result") or {}).get("commit"):
            raise Error("The returned commit has no passing review")


def _acting(conn, task, who, checkout, *, write=True):
    if not who:
        raise Error(f"Agents have joined {task}, so say who you are with --as TASK/SEAT.TURN")
    me = Turn(conn, who, checkout, write=write)
    if me.task != task:
        raise Error(f"{who} belongs to another task")
    return me


def work_state(checkout) -> str | None:
    """Describe unfinished work for display: the base commit and a mark for local changes."""
    try:
        base = env.git(checkout, "rev-parse", "--short=7", "HEAD").strip()
        status = env.git(checkout, "status", "--porcelain=v1", "--untracked-files=normal")
        if not status:
            return base
        diff = env.git(checkout, "diff", "--no-ext-diff", "--no-textconv", "HEAD")
        return f"{base}+{fingerprint(status + diff)[:4]}"
    except Error:
        return None
