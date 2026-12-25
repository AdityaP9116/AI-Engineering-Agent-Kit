"""Commands for agent seats, notes and the vault."""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

from aek import environment_registry as env
from aek import knowledge, notes
from aek import notes_vault as vault
from aek.core import LOCAL, Error, Store, project_path, records, redact, required, settings
from aek.workspace import commit as commit_id

COMMANDS = ("agent", "note", "vault")
WAIT_LIMIT = 600


def add_parsers(commands):
    def group(name, purpose):
        return commands.add_parser(name, help=purpose).add_subparsers(dest="action", required=True)

    def item(parent, action, purpose, *, who=True, number=False):
        parser = parent.add_parser(action, help=purpose)
        if number:
            parser.add_argument("id", type=int)
        if who:
            parser.add_argument("--as", dest="agent", required=True, metavar="TASK/SEAT.TURN")
        return parser

    agents = group("agent", "Join a task as one of its agents")
    join = item(agents, "join", "Take a seat and see what is waiting", who=False)
    join.add_argument("task")
    join.add_argument("--seat", required=True, help="lead, builder-1, verifier or helper-1")
    join.add_argument("--take-over", metavar="REASON", help="Replace a lead whose session is gone")
    release = item(agents, "release", "Lead only. Free the seat of an agent that is gone")
    release.add_argument("task")
    release.add_argument("--seat", required=True)
    release.add_argument("--reason", required=True)

    note = group("note", "Send and handle notes between agents")
    send = item(note, "send", "Send one note from a file or standard input")
    send.formatter_class = argparse.RawDescriptionHelpFormatter
    send.epilog = "Start with one plain sentence. Then give each part its own line, such as **Goal:** text\n" + "\n".join(
        f"  {kind}: {', '.join(names)}" for kind, names in notes.PARTS.items() if names
    ) + "\n  review: **1:** passed, then the evidence, for each criterion number. A fail adds Failing case"
    send.add_argument("kind", choices=notes.KINDS)
    send.add_argument("--to", metavar="SEAT")
    send.add_argument("--file", default="-", help="Project-relative text file, or - for standard input")
    send.add_argument("--reply-to", type=int, metavar="ID")
    send.add_argument("--replaces", type=int, metavar="ID")
    send.add_argument("--commit", help="The commit a handoff passes on, or HEAD")
    send.add_argument("--verdict", choices=("pass", "fail"))
    send.add_argument("--check", metavar="ID", help="The stored check a review rests on")
    item(note, "list", "Show waiting notes, one line each")
    item(note, "read", "Show one note in full and record that you read it", number=True)
    done = item(note, "done", "Accept or refuse a handoff, or confirm a review", number=True)
    done.add_argument("--outcome", required=True, choices=("accepted", "refused", "confirmed"))
    done.add_argument("--reason")
    item(note, "withdraw", "Take back your own question", number=True)
    wait = item(note, "wait", "Wait for the answer to your question", number=True)
    wait.add_argument("--for", dest="seconds", type=int, default=300, metavar="SECONDS")
    escalate = item(note, "escalate", "Lead only. Put a question on the owner's list", number=True)
    escalate.add_argument("--recommend", required=True)
    waive = item(note, "waive", "Lead only. Drop what a missing agent owes", number=True)
    waive.add_argument("--seat", required=True)
    waive.add_argument("--reason", required=True)

    folder = group("vault", "Choose and check the folder that holds agent notes")
    item(folder, "set", "Choose a private folder outside the repository", who=False).add_argument("path")
    item(folder, "check", "Finish cut-off notes, restore files and list foreign ones", who=False)


def _text(root, source):
    if source == "-":
        if sys.stdin.isatty():
            raise Error("Pipe the note in, or name a file with --file")
        raw = sys.stdin.buffer.read(65_537)
    else:
        with knowledge.evidence_path(root, source).open("rb") as handle:
            raw = handle.read(65_537)
    if len(raw) > 65_536:
        raise Error(f"Keep a note under {notes.BODY_LIMIT} characters")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Error("The note must be UTF-8 text") from None


def _commit(root, value):
    if value is None:
        return None
    if value != "HEAD":
        commit_id(value)
    found = env.git(root, "rev-parse", "--verify", "--quiet", f"{value}^{{commit}}", accepted=(0, 1, 128)).strip()
    if not found or value not in ("HEAD", found):
        raise Error("That commit isn't in this repository")
    return found


def run(root: Path, args) -> dict:
    if args.command == "vault":
        return vault.choose(root, args.path) if args.action == "set" else vault.check(root)
    place = vault.checkout(root)
    store, main = vault.open_store(root)
    cfg = settings(main)
    if args.command == "agent" and args.action == "join":
        return _join(root, store, args, str(place), str(main))
    task, seat, turn = notes.handle(args.agent)
    if args.command == "agent":
        if task != args.task:
            raise Error(f"{args.agent} belongs to another task")
        with store.transaction() as conn:
            result = notes.release(notes.Turn(conn, args.agent, str(place)), args.seat, args.reason)
            folder = vault.folder(conn)
        return result | vault.refresh(store, folder)
    if args.action == "send":
        result = _send(root, place, cfg, store, args)
    elif args.action == "list":
        with store.transaction(write=False) as conn:
            me = notes.Turn(conn, args.agent, str(place), write=False)
            rows = notes.waiting(conn, me.task, me.seat, me.turn, notes=me.notes)
        return {"you": args.agent, "waiting": len(rows), "notes": rows[:notes.LIST_LIMIT]}
    elif args.action == "wait":
        result = _wait(store, args, str(place))
    else:
        result = _handle(place, store, args)
    with store.transaction(write=False) as conn:
        result["waiting"] = len(notes.waiting(conn, task, seat, turn))
    return result


def _join(root, store, args, place, main):
    # The repair check runs first, so a new agent never starts from half a note.
    checked = vault.check(root)
    with store.transaction() as conn:
        who = notes.join(conn, args.task, args.seat, place, main, take_over=args.take_over,
                         session=os.environ.get("CLAUDE_CODE_SESSION_ID"))
        me = notes.Turn(conn, who, place)
        rows = notes.waiting(conn, me.task, me.seat, me.turn, notes=me.notes)
        sent = [note for note in me.notes if note["state"] == "sent" and not note.get("replaced_by")]

        def latest(kind, *, mine):
            return next((note["id"] for note in reversed(sent) if note["kind"] == kind and (
                note["from"] == me.seat if mine else me.seat in note["due"])), None)

        start = {"handoff": latest("handoff", mine=False), "last_progress": latest("progress", mine=True),
                 "last_handoff_sent": latest("handoff", mine=True), "last_review": latest("review", mine=False)}
        criteria = {str(number): text for number, text in enumerate(me.workflow["criteria"], 1)}
        folder = vault.folder(conn)
        stage = me.workflow["stage"]
    result = {
        "you": f"{me.task}/{me.who}", "stage": stage, "criteria": criteria, "main_checkout": main,
        **{name: number for name, number in start.items() if number},
        "waiting": len(rows), "notes": rows[:notes.LIST_LIMIT],
        "next": f"Add --as {me.task}/{me.who} to every note command. aek note send --help lists the parts each note needs",
    }
    problems = checked["problems"] + vault.refresh(store, folder).get("problems", [])
    return result | ({"problems": problems} if problems else {})


def _send(root, place, cfg, store, args):
    raw, commit = _text(root, args.file), _commit(root, args.commit)
    work = notes.work_state(place) if args.kind in {"question", "progress"} else None
    with store.transaction() as conn:
        folder = vault.folder(conn)
        note, events = notes.record(
            notes.Turn(conn, args.agent, str(place)), place, folder, args.kind, raw, to=args.to,
            reply_to=args.reply_to, replaces=args.replaces, commit=commit, verdict=args.verdict,
            check=args.check, work=work,
        )
    _capture(place, cfg, store, events)
    note = vault.publish(store, folder, note["task"], note["id"])
    result = {"id": note["id"], "file": note["path"], "state": note["state"], "to": list(note["due"])}
    if events:
        result["stage"] = events[-1][1]["stage"]
    return result | vault.refresh(store, folder)


def _capture(root, cfg, store, events):
    from aek.memory import capture_workflow

    for event, result in events:
        capture_workflow(root, cfg, store, event, result)


def _handle(place, store, args):
    save = None
    with store.transaction() as conn:
        folder = vault.folder(conn)
        me = notes.Turn(conn, args.agent, str(place), write=args.action != "read")
        if args.action == "read":
            return notes.read(me, args.id)
        if args.action == "done":
            note, result = notes.done(me, place, args.id, args.outcome, args.reason)
            if note["kind"] == "handoff" and args.outcome == "accepted":
                save = f"Accept handoff {note['id']} on {note['task']}"
        elif args.action == "withdraw":
            result = notes.withdraw(me, args.id)
        elif args.action == "escalate":
            result = notes.escalate(me, args.id, args.recommend)
        else:
            result = notes.waive(me, args.id, args.seat, args.reason)
    return result | vault.refresh(store, folder, save=save)


def _wait(store, args, place):
    if not 1 <= args.seconds <= WAIT_LIMIT:
        raise Error(f"Wait between 1 and {WAIT_LIMIT} seconds")
    limit = time.monotonic() + args.seconds
    while True:
        with store.transaction(write=False) as conn:
            me = notes.Turn(conn, args.agent, place, write=False)
            note = notes.find(conn, me.task, args.id)
            if note["kind"] != "question" or note["from"] != me.seat:
                raise Error("Wait for the answer to one of your own questions")
            outcome = next((row["done"] for row in note["due"].values() if row["done"]), None)
            answer = next((row["id"] for row in reversed(me.notes) if row["kind"] == "answer"
                           and row["reply_to"] == args.id and row["state"] == "sent"
                           and not row.get("replaced_by")), None)
        if outcome or time.monotonic() >= limit:
            break
        time.sleep(1)
    if not outcome:
        return {"id": args.id, "outcome": "no answer yet", "next": (
            "Carry on with work that doesn't depend on it, or leave a progress note and stop")}
    return {"id": args.id, "outcome": outcome, "answer": answer}


def _main_from_files(root: Path) -> Path | None:
    """Find the main checkout without starting Git, because some commands promise to start nothing."""
    link = root / ".git"
    if link.is_dir():
        return root
    if not link.is_file():
        return None
    own = (root / link.read_text(encoding="utf-8").removeprefix("gitdir:").strip()).resolve()
    common = (own / (own / "commondir").read_text(encoding="utf-8").strip()).resolve()
    return common.parent if common.name == ".git" else None


def reminder(root: Path) -> list[str]:
    """One line for each seat in this checkout that has notes waiting."""
    root = root.resolve()
    main = _main_from_files(root)
    if main is None or not project_path(main, f"{LOCAL}/state.sqlite3").is_file():
        return []
    store, place, found = Store(main), str(root), []
    with store.transaction(write=False) as conn:
        for entry in records(conn, notes.TASK):
            if required(conn, "workflow", entry["id"])["stage"] == "COMPLETE":
                continue
            for seat, held in entry["seats"].items():
                if held["checkout"] != place or held["released"]:
                    continue
                count = len(notes.waiting(conn, entry["id"], seat, held["turn"]))
                if count:
                    who = f"{entry['id']}/{seat}.{held['turn']}"
                    found.append(f"{count} note{'s' * (count != 1)} waiting for {who}. "
                                 f"Run aek note list --as {who}")
    return found


def remind(args) -> None:
    """Every AEK command ends this way. It must never change a command's result."""
    if args.command in COMMANDS:
        return
    try:
        for row in reminder(getattr(args, "root", Path(".")))[:5]:
            print(f"aek: {redact(row)}", file=sys.stderr)
    except Exception:  # noqa: BLE001 - a reminder is optional, the command's own outcome is not
        return


def acting_store(root: Path):
    """The record for a workflow step taken by a seated agent, also from a separate copy."""
    return vault.open_store(root)[0], str(vault.checkout(root))


def before_finish(root: Path) -> None:
    """Finish cut-off notes first, so the finish sees every note."""
    problems = vault.check(root)["problems"]
    if problems:
        raise Error("Not finished: " + "; ".join(problems))


def after_step(store, task: dict, event: str) -> dict:
    """Show the new stage on the board. The step is already recorded, so report problems only."""
    try:
        with store.transaction(write=False) as conn:
            folder = vault.folder(conn)
    except Error as exc:
        return {"problems": [str(exc)]}
    return vault.refresh(store, folder, save=f"Finish {task['id']}" if event == "record" else None)
