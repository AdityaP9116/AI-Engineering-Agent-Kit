"""A Git hook that lets main move only through aek merge, on this copy of the project."""

from __future__ import annotations

import hashlib
import os
import shlex
import uuid
from pathlib import Path

from aek import plan_yes
from aek.core import Error, Store, get, now, put
from aek.environment_registry import git

PROTECT = "merge-protect"
HOOK = "reference-transaction"
SEAL = "# AEK merge check "
START, BODY = "#!/bin/sh\n", r"""# Main only moves through "aek merge". Turn this off with: aek merge protect --off
# This starts no AEK and no Python. Git runs it before it moves a branch, and stops if it says no.
[ "$1" = prepared ] || exit 0
main=MAIN; origin=ORIGIN
while read -r old new ref; do
  case $ref in PATTERN) ;; *) continue ;; esac
  now=$(git rev-parse --verify -q "$main") || now=
  [ -n "$now" ] && [ "$new" = "$now" ] && continue
  # git gc deletes the loose file of a branch that it has just packed
  case $new in *[!0]*) ;; *) grep -qFx "$old $main" "$(git rev-parse --git-common-dir)/packed-refs" 2>/dev/null && continue ;; esac
  # catching up with what GitHub already has: only forward, or a copy that had no main yet
  forward=; if [ -z "$now" ] || git merge-base --is-ancestor "$now" "$new" 2>/dev/null; then forward=1; fi
  if [ -n "$forward" ] && [ -n "$origin" ] && git merge-base --is-ancestor "$new" "$origin" 2>/dev/null; then continue; fi
  {
    echo "aek: ${main#refs/heads/} only moves through \"aek merge\". It has not moved."
    has() { [ -e "$(git rev-parse --git-path "$1")" ]; }
    if has rebase-apply/applying; then half=am
    elif has rebase-merge || has rebase-apply; then half=rebase
    elif has MERGE_HEAD; then half=merge
    elif has CHERRY_PICK_HEAD; then half=cherry-pick
    elif has REVERT_HEAD; then half=revert
    else half=; fi
    lost=
    case $new in *[!0]*) ;; *)
      # A refused git branch -M has already dropped the old name. Git keeps that branch's log here.
      log=$(git rev-parse --git-common-dir)/logs/refs/.tmp-renamed-log
      [ -f "$log" ] && lost=$(tail -n 1 "$log" | cut -d ' ' -f 2)
      [ "$lost" = "$now" ] && lost= ;;
    esac
    if [ -n "$lost" ]; then
      name=$(git symbolic-ref -q --short HEAD) && git rev-parse --verify -q HEAD >/dev/null && name=
      echo "aek: If a branch name is gone now, bring it back before anything else: git branch ${name:-NAME} $lost"
    elif [ -n "$half" ]; then echo "aek: To undo the half-done step: git $half --abort"
    else
      echo "aek: The command may have changed files already. See git status."
      echo "aek: To keep changes, take them to a branch: git switch -c task/NAME"
      echo "aek: To drop every change that is not committed: git reset --hard"
    fi
    [ -n "$forward" ] && [ -n "$origin" ] && echo "aek: If this only catches up with GitHub, run git fetch origin first and try again."
    case $new in *[!0]*) echo "aek: The refused commit still exists. To give it a name: git branch NAME $new" ;; esac
  } >&2
  exit 1
done
exit 0
"""


def sealed(start, body):
    """The seal shows later that nobody edited the hook, so AEK may replace or delete it."""
    return f"{start}{SEAL}{hashlib.sha256(body.encode()).hexdigest()}\n{body}".encode()


def _ours(raw):
    start, mark, rest = raw.partition(SEAL.encode())
    seal, _, body = rest.partition(b"\n")
    return bool(mark) and start == START.encode() and hashlib.sha256(body).hexdigest() == seal.decode("ascii", "replace")


def _hook(ref, cfg):
    branch = plan_yes.short(ref)
    pattern = "".join(f"[{char.upper()}{char.lower()}]" if char.isascii() and char.isalpha()
                      else char if char.isalnum() or char == "/" else f"\\{char}" for char in f"refs/heads/{branch}")
    values = {"MAIN": shlex.quote(f"refs/heads/{branch}"), "PATTERN": pattern,
              "ORIGIN": shlex.quote(f"refs/remotes/origin/{branch}" if cfg["github"] else "")}
    body = BODY.replace("main=MAIN; origin=ORIGIN", f"main={values['MAIN']}; origin={values['ORIGIN']}", 1)
    return sealed(START, body.replace("in PATTERN)", f"in {values['PATTERN']})", 1))


def _place(root):
    """Where Git looks for hooks, and the setting that sends it elsewhere, if there is one."""
    folder = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()) / "hooks"
    rows = git(root, "config", "--show-scope", "--get-all", "core.hooksPath", accepted=(0, 1)).splitlines()
    # AEK's own Git calls turn hooks off on the command line. That one says nothing about this project.
    elsewhere = [value for scope, _, value in (row.partition("\t") for row in rows) if scope != "command"]
    if elsewhere and elsewhere[-1] and (root / Path(elsewhere[-1]).expanduser()).resolve() != folder.resolve():
        return folder / HOOK, elsewhere[-1]
    return folder / HOOK, "nowhere" if elsewhere and not elsewhere[-1] else None


def _read(path):
    if path.parent.is_symlink() or (path.parent.exists() and not path.parent.is_dir()):
        raise Error(f"{path.parent} is a link or a file, not this project's own folder. AEK leaves it alone")
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise Error(f"{path} is a link or a folder. AEK leaves it alone")
    return path.read_bytes() if path.exists() else None


def _missing(root, ref, cfg):
    """Why Git would not run AEK's hook here, or None."""
    path, elsewhere = _place(root)
    if elsewhere is not None:
        return f"core.hooksPath sends Git to {elsewhere} for its hooks"
    try:
        raw = _read(path)
    except (Error, OSError):
        return "another hook is in its place"
    if raw is None:
        return "the hook is not installed"
    if raw != _hook(ref, cfg):
        return "the hook is an older one or for other settings" if _ours(raw) else "another hook is in its place"
    return "the hook is not executable" if os.name != "nt" and not os.access(path, os.X_OK) else None


def _state(store):
    if not store.path.is_file():
        return None
    with store.transaction(write=False) as conn:
        return get(conn, PROTECT, "main")


def open_main(root):
    """Why main can move without aek merge here, or None. The merge card always says so."""
    ref, _, cfg = plan_yes.main_branch(root)
    reason = _missing(root, ref, cfg) if ref else None
    return reason and (f"{plan_yes.short(ref)} is not protected in this copy of the project: {reason}. "
                       "aek merge protect installs it or says what is in the way")


def problem(root):
    """The same, but only where protection was turned on, here or in the project's settings."""
    state = _state(Store(root))
    ref, _, cfg = plan_yes.main_branch(root)
    if not ref or (state and not state["on"]) or not (state or cfg["protect"]):
        return None
    return open_main(root)


def check(root):
    """The warning for validate, which must not fail in a project without Git."""
    try:
        return problem(root)
    except Error as exc:
        return _unknown(Store(root), exc)


def _unknown(store, exc):
    """Most projects without Git or without a commit end here. Only one that turned this on needs to hear of it."""
    state = _state(store)
    return f"AEK could not check main: {exc}" if state and state["on"] else None


def look(root, store):
    """What context brief shows about main. Nothing where all is well or nobody uses this."""
    from aek import merge
    from aek.notes_vault import main_checkout

    try:
        main = main_checkout(root)
        found = {"warning": problem(main)}
        history = merge.history(main, store)
        found["not_through_aek"] = len(history["not_through_aek"]) + history.get("and_more", 0)
        found["no_longer_on_main"] = len(history["no_longer_on_main"]) + len(history.get("start_no_longer_on_main", []))
    except Error as exc:
        found = {"warning": _unknown(store, exc)}
    found = {name: value for name, value in found.items() if value}
    if len(found) > ("warning" in found):
        found["see"] = "aek merge history"
    return {"merge_check": found} if found else {}


def _tip(root, ref):
    return git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", accepted=(0, 1, 128)).strip()


def protect(root, store, *, off=False, restart=False):
    ref, tip, cfg = plan_yes.main_branch(root)
    if ref is None:
        raise Error("There is no main branch with a commit yet. Commit once, then protect it")
    path, elsewhere = _place(root)
    raw = _read(path)
    if raw is not None and not _ours(raw):
        raise Error(f"There is already a hook at {path}, and AEK never replaces or deletes one it didn't write. "
                    "Move it away first, or leave main unprotected here")
    branch = plan_yes.short(ref)
    if off:
        path.unlink(missing_ok=True)
        with store.transaction() as conn:
            state = get(conn, PROTECT, "main")
            if state:
                state = put(conn, PROTECT, "main", state | {"on": False, "off_at": now()}, replace=True)
        return {"branch": branch, "on": False, "since": state["starts"][0] if state else None}
    if elsewhere is not None:
        raise Error(f"core.hooksPath is set to {elsewhere}, so Git takes its hooks from there, as with husky. "
                    "AEK doesn't change that folder. Main stays unprotected in this copy")
    local = _tip(root, f"refs/heads/{branch}")
    seen = _tip(root, f"refs/remotes/origin/{branch}") if cfg["github"] else ""
    if local and seen and git(root, "rev-list", "-1", local, f"^{seen}"):
        raise Error(f"Local {branch} has commits that origin doesn't have, and protection would lock them in. "
                    f"Push them, or take them to a branch and run git reset --hard origin/{branch}. Then protect it")
    draft = path.with_name(f"{HOOK}.{uuid.uuid4().hex}.part")
    try:
        path.parent.mkdir(exist_ok=True)
        draft.write_bytes(_hook(ref, cfg))
        draft.chmod(0o755)
        os.replace(draft, path)
    except OSError as exc:
        raise Error(f"The hook could not be written to {path} ({exc.strerror or type(exc).__name__})") from None
    finally:
        draft.unlink(missing_ok=True)
    with store.transaction() as conn:
        state = get(conn, PROTECT, "main")
        if state is None or restart:
            earlier = state["earlier"] + [{"starts": state["starts"], "at": state["at"]}] if state else []
            state = {"id": "main", "starts": list(dict.fromkeys(filter(None, (local, tip)))), "at": now(),
                     "earlier": earlier}
        state = put(conn, PROTECT, "main", state | {"branch": branch, "on": True}, replace=True)
    return {"branch": branch, "on": True, "hook": str(path), "since": state["starts"][0],
            "covers": "This copy of the project on this computer only, with its worktrees. A git push to the branch on GitHub, "
                      "GitHub's merge button and other copies are not covered"}
