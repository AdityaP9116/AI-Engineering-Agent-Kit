"""The vault folder: note files, the board, the repair check and local Git saves.

Files are copies of the record. Losing or changing one never changes who owes what.
"""

from __future__ import annotations

import os
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from aek import environment_registry as env
from aek import notes
from aek.core import LOCAL, Error, Store, get, now, project_path, put, records, required
from aek.workspace import _checkout_config

KIND = "note-vault"
MARKER = ".aek-vault"
TEMP = ".aek-tmp"
BOARD = "Board.md"
FOLDERS = ("tasks", "handoffs", "decisions", "experiments", "archive")
STALE = 600
AUTHOR = ("-c", "user.name=AEK", "-c", "user.email=aek@localhost", "-c", "commit.gpgsign=false",
          "-c", "core.autocrlf=false")


# Finding things


def main_checkout(root: Path) -> Path:
    """Find the checkout that holds the record, also from a linked worktree."""
    common = Path(env.git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()).resolve()
    if common.name != ".git":
        raise Error("Agent notes need a normal Git checkout with its own .git folder")
    return common.parent


def checkout(root: Path) -> Path:
    return Path(env.git(root, "rev-parse", "--show-toplevel").strip()).resolve()


def open_store(root: Path) -> tuple[Store, Path]:
    main = main_checkout(root)
    if not project_path(main, f"{LOCAL}/state.sqlite3").is_file():
        where = "this checkout" if main == checkout(root) else f"the main checkout at {main}"
        raise Error(f"AEK has no record yet. Run aek init in {where}")
    return Store(main), main


def folder(conn) -> Path:
    entry = get(conn, KIND, "vault")
    if entry is None:
        raise Error("Choose where notes live with aek vault set PATH")
    path = Path(entry["path"])
    marker = path / MARKER
    if not path.is_dir() or not marker.is_file() or marker.is_symlink():
        raise Error(f"The vault at {path} is missing. Restore the folder or choose it again with aek vault set PATH")
    if marker.read_text(encoding="utf-8").strip() != entry["id"]:
        raise Error(f"The vault at {path} belongs to another AEK record")
    return path


def choose(root: Path, value: str) -> dict:
    """Remember the vault's place locally and prepare it. It stays outside every checkout."""
    store, main = open_store(root)
    path = env.safe_path(Path(value).expanduser().resolve())
    trees = [Path(row[9:]).resolve() for row in
             env.git(main, "worktree", "list", "--porcelain").splitlines() if row.startswith("worktree ")]
    for tree in {main, *trees}:
        if path.is_relative_to(tree) or tree.is_relative_to(path):
            raise Error("Keep the vault outside the repository, and the repository outside the vault")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not (path / ".git").exists():
        inside = env.git(path, "rev-parse", "--is-inside-work-tree", accepted=(0, 128)).strip()
        if inside == "true":
            raise Error("That folder is inside another Git repository. Choose a folder of its own")
    with store.transaction() as conn:
        entry = get(conn, KIND, "vault") or {"id": uuid.uuid4().hex, "created_at": now()}
        marker = project_path(path, MARKER)
        if marker.is_file():
            if marker.read_text(encoding="utf-8").strip() != entry["id"]:
                raise Error(f"This vault belongs to another AEK record. Use a new folder for {main.name}")
        else:
            _write(path, MARKER, entry["id"] + "\n")
        entry["path"] = str(path)
        put(conn, KIND, "vault", entry, replace=True)
        used = [int(match[1]) for name in ("tasks", "archive") for file in (path / name).rglob("*.md")
                if (match := re.match(r"(\d+)-", file.name))]
        counter = get(conn, notes.COUNTER, "vault") or {"last": 0}
        counter["last"] = max([counter["last"], *used])
        put(conn, notes.COUNTER, "vault", counter, replace=True)
    for name in FOLDERS:
        project_path(path, name).mkdir(exist_ok=True)
    if not (path / ".git").exists():
        env.git(path, "init", "--quiet")
    return {"vault": str(path), "record": str(main)} | refresh(store, path, save="Prepare the vault")


# Files


def _write(vault: Path, relative: str, text: str) -> Path:
    """Write beside the destination, flush, then move into place in one step."""
    target = project_path(vault, relative)
    temp = project_path(vault, TEMP)
    temp.mkdir(exist_ok=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = temp / f"{uuid.uuid4().hex}.part"
    try:
        with draft.open("xb") as handle:
            handle.write(text.encode())
            handle.flush()
            os.fsync(handle.fileno())
        _replace(draft, target)
    finally:
        draft.unlink(missing_ok=True)
    return target


def _replace(source: Path, target: Path) -> None:
    """Windows refuses a move while an editor or indexer has the file open for a moment."""
    for attempt in range(6):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if os.name != "nt" or attempt == 5:
                raise
            time.sleep(0.05 * 2 ** attempt)


def _place(vault: Path, note: dict) -> list[str]:
    """Make the note's file match the record, keeping any other content found there."""
    path, found = project_path(vault, note["path"]), []
    if path.exists():
        if not path.is_file():
            raise Error(f"{note['path']} is not a file")
        if notes.fingerprint(path.read_bytes()) == note["sha"]:
            return found
        aside = path.with_name(f"{path.stem}.changed-{time.time_ns()}.txt")
        _replace(path, aside)
        found.append(f"kept a changed copy as {aside.name}")
    _write(vault, note["path"], note["text"])
    return [*found, f"wrote {path.name}"]


def publish(store: Store, vault: Path, task: str, number: int) -> dict:
    """Finish a recorded note: write its file, then show it to its receivers."""
    with store.transaction(write=False) as conn:
        note = notes.find(conn, task, number)
    if note["state"] == "writing":
        try:
            _place(vault, note)
        except OSError as exc:
            raise Error(
                f"Note {number} is recorded but not delivered, because the vault can't be written "
                f"({exc.strerror or type(exc).__name__}). Fix that, then run aek vault check"
            ) from None
        with store.transaction() as conn:
            note = notes.mark_sent(conn, task, number)
    return note


# One process at a time


@contextmanager
def locked(store: Store, seconds: float = 30):
    """A lock that the operating system drops if this process dies."""
    conn = sqlite3.connect(store.path.with_name("vault-lock.sqlite3"), timeout=seconds, isolation_level=None)
    try:
        conn.execute("BEGIN EXCLUSIVE")
        yield
    finally:
        conn.close()


def refresh(store: Store, vault: Path, *, save: str | None = None) -> dict:
    """Rewrite the board and optionally save. A problem here is reported and never loses a note."""
    problems = []
    try:
        with locked(store):
            with store.transaction(write=False) as conn:
                text = board(conn)
            try:
                _write(vault, BOARD, text)
            except (OSError, Error) as exc:
                problems.append(f"The board was not updated ({_why(exc)})")
            if save:
                try:
                    _commit(vault, save)
                except (OSError, Error) as exc:
                    problems.append(f"The vault was not saved to Git ({_why(exc)})")
    except sqlite3.Error:
        problems.append("Another AEK command is using the vault, so the board was not updated")
    return {"problems": problems} if problems else {}


def _why(exc):
    return exc.strerror or type(exc).__name__ if isinstance(exc, OSError) else str(exc)


def _commit(vault: Path, message: str) -> None:
    try:
        _save_to_git(vault, message)
    except Error:
        raise Error("Git refused. Look at the vault with git status, for example for a leftover index.lock") from None


def _save_to_git(vault: Path, message: str) -> None:
    if Path(env.git(vault, "rev-parse", "--show-toplevel").strip()).resolve() != vault:
        raise Error("The vault is not its own Git repository")
    filters = _checkout_config(vault)
    names = [name for name in (*FOLDERS, BOARD, MARKER) if (vault / name).exists()]
    env.git(vault, *AUTHOR, *filters, "add", "--all", "--", *names, timeout=60)
    staged = env.git(vault, "diff", "--cached", "--name-only", "-z", "--", *names, timeout=60)
    if staged:
        tracked = sorted({row.split("/", 1)[0] for row in staged.split("\0") if row})
        env.git(vault, *AUTHOR, *filters, "commit", "--quiet", "--no-verify", "-m", message, "--", *tracked, timeout=60)


# The board


def _plain(text):
    return " ".join(str(text).split())


def board(conn) -> str:
    from aek import merge

    rows = ["# Board", "", "AEK writes this page from its own record. Changing it here changes nothing.", ""]
    owner, open_notes, tasks = merge.waiting_cards(conn), [], []
    for entry in records(conn, notes.TASK):
        task = required(conn, "workflow", entry["id"])
        found = notes.task_notes(conn, entry["id"])
        for note in found:
            link = f"[[{Path(note['path']).stem}]]"
            if note["state"] == "writing":
                open_notes.append(f"- {link} is only half sent. Run `aek vault check`.")
                continue
            if note.get("owner") and any(not row["done"] for row in note["due"].values()):
                owner.append(f"- {link} {_plain(note['gist'])} The lead suggests: {_plain(note['owner']['recommend'])}")
            for seat, row in note["due"].items():
                if not row["done"]:
                    open_notes.append(f"- {link} {seat} has to {row['need']} it, from {note['from']}: {_plain(note['gist'])}")
        seats = ", ".join(f"{seat}.{row['turn']}{' (released)' if row['released'] else ''}"
                          for seat, row in entry["seats"].items())
        version = entry["version"]["code"][:12] if entry["version"] else "none yet"
        tasks.append(f"- **{entry['id']}:** {task['stage']}, version {version}, seats {seats}")
    for title, body in (("Needs you", owner), ("Open notes", open_notes), ("Tasks", tasks)):
        rows += [f"## {title}", "", *(body or ["Nothing."]), ""]
    return "\n".join(rows)


# Repair


def check(root: Path) -> dict:
    """Finish cut-off sends, restore files, and list what didn't come through AEK."""
    store, _ = open_store(root)
    with store.transaction(write=False) as conn:
        vault = folder(conn)
    found, problems = [], []
    try:
        with locked(store):
            with store.transaction(write=False) as conn:
                known = records(conn, notes.NOTE)
            for note in known:
                try:
                    if note["state"] == "writing":
                        publish(store, vault, note["task"], note["id"])
                        found.append({"note": note["id"], "did": "finished sending it"})
                    else:
                        found += [{"note": note["id"], "did": did} for did in _place(vault, note)]
                except (OSError, Error) as exc:
                    problems.append(f"Note {note['id']}: {_why(exc)}")
            with store.transaction(write=False) as conn:
                paths = {note["path"] for note in records(conn, notes.NOTE)}
            foreign = _foreign(vault, paths)
            _clear_temporary(vault)
    except sqlite3.Error:
        raise Error("Another AEK command is using the vault. Try again in a moment") from None
    problems += refresh(store, vault).get("problems", [])
    return {"valid": not problems, "vault": str(vault), "notes": len(known), "repaired": found,
            "not_sent_through_aek": foreign, "problems": problems}


def _foreign(vault, paths):
    found = []
    for base, folders, files in os.walk(vault / "tasks", followlinks=False):
        for name in [*files, *(item for item in folders if (Path(base) / item).is_symlink())]:
            relative = (Path(base) / name).relative_to(vault).as_posix()
            if relative not in paths and not re.search(r"\.changed-\d+\.txt$", name):
                found.append(relative)
    return sorted(found)


def _clear_temporary(vault):
    temp = project_path(vault, TEMP)
    for draft in temp.glob("*.part") if temp.is_dir() else ():
        try:
            if time.time() - draft.stat().st_mtime >= STALE:
                draft.unlink()
        except FileNotFoundError:
            pass


