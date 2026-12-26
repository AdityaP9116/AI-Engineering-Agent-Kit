"""Merge one reviewed commit into main, after the owner's yes to exactly that merge.

AEK makes the commit that main would get, runs the test on its files and shows one card. The yes covers
that card and works once. The merge is written down before anything moves, so a cut-off one can be finished.
"""

from __future__ import annotations

import os
import re
import shlex
import signal
import subprocess
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from aek import checks, notes, plan_yes, protect
from aek.core import (
    Error,
    Store,
    get,
    line,
    now,
    put,
    records,
    redact,
    require_public_text,
    trusted_command,
)
from aek.environment_registry import git
from aek.workspace import digest

MERGE = "merge"
CARD = "merge-card"
TEST = "merge-test"
LANDED = {"landed", "done"}
FINISHED = {"RECORD", "MODULE_COMPLETE", "COMPLETE"}
OWNER_READS = "none, your yes replaces it"
# Variables that would point Git at another repository. Sign-in settings stay, because a push needs them.
ELSEWHERE = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE",
             "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX"}
MARKUP = re.compile(r"[\\`*_\[\]<>#|~$=%]")
SIGN_IN = re.compile(r"(?<=://)[^/\s]+@")


# Git


def _commit(root, name):
    return git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{name}^{{commit}}", accepted=(0, 1, 128)).strip()


def _contains(root, newer, older):
    return git(root, "rev-list", "-1", older, f"^{newer}") == ""


def _online(root, *args):
    """Run a Git command that may talk to the remote. Returns its status, output and complaint. No status: no answer."""
    program = trusted_command("git", root)
    if not program:
        raise Error("A trusted native Git executable is required")
    environment = {name: value for name, value in os.environ.items() if name.upper() not in ELSEWHERE}
    try:
        result = subprocess.run(
            [program, "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "protocol.ext.allow=never", *args],
            cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=300, check=False,
            env=environment | {"GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1", "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return None, "", "Git did not finish"
    said = SIGN_IN.sub("", redact(result.stderr.decode("utf-8", "replace")))
    return result.returncode, result.stdout.decode("utf-8", "replace"), " ".join(said.split())[-600:]


def _fetch(root, branch):
    code, _, said = _online(root, "fetch", "--quiet", "--no-tags", "--no-recurse-submodules", "origin",
                            f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
    if code != 0:
        raise Error(f"Git could not fetch {branch} from origin, so nothing was merged. {said}")


def _push_address(root):
    """Where a push goes. Only one place, because AEK has to tell afterwards whether it arrived."""
    found = [git(root, "remote", "get-url", *more, "--all", "origin").split() for more in ((), ("--push",))]
    if len(found[1]) != 1:
        raise Error("origin pushes to more than one address, so AEK couldn't tell which of them has a merge. Leave one")
    return "origin" if found[0] == found[1] else found[1][0]


def _remote_tip(root, branch):
    code, out, said = _online(root, "ls-remote", _push_address(root), f"refs/heads/{branch}")
    if code != 0:
        raise Error(f"AEK can't see what {branch} is on origin now. {said}")
    rows = [row.split("\t", 1) for row in out.splitlines()]
    return next((row[0] for row in rows if row[1:] == [f"refs/heads/{branch}"]), "")


def _push(root, record):
    """Push this commit only if main there is still exactly the one on the card."""
    ref = f"refs/heads/{record['branch']}"
    return _online(root, "-c", "push.followTags=false", "push", "--porcelain", "--recurse-submodules=no",
                   f"--force-with-lease={ref}:{record['base']}", "origin", f"{record['result']}:{ref}")


def _checkout_of(root, branch):
    """The folder that has this branch checked out, if any."""
    folder = None
    for row in git(root, "worktree", "list", "--porcelain", "-z").split("\0"):
        if row.startswith("worktree "):
            folder = Path(row[9:])
        elif row == f"branch refs/heads/{branch}" and folder and folder.is_dir():
            return folder
    return None


def _ready(root, branch, tree):
    """Refuse before anything moves if the checkout of main holds work that the merge could touch."""
    local, folder = _commit(root, f"refs/heads/{branch}"), _checkout_of(root, branch)
    if not local or folder is None:
        return
    busy = [name for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
            if Path(git(folder, "rev-parse", "--path-format=absolute", "--git-path", name).strip()).exists()]
    # A merge leaves a submodule's own folder alone, so its state does not matter here.
    if busy or git(folder, "status", "--porcelain", "--untracked-files=no", "--ignore-submodules=all", timeout=60):
        raise Error(f"{folder} has {branch} checked out with unfinished edits. Commit them on another branch or undo them, "
                    f"then run aek merge again. Nothing was changed")
    known = {}
    for path in checks.check_sources.tree(folder, local):
        known.setdefault(path.casefold(), []).append(path)
    for path, (old, *_) in plan_yes.changes(root, local, tree).items():
        if old == "000000" and (found := _in_the_way(folder, path, known)):
            raise Error(f"{folder} has {found}, which Git does not track, and the merge would overwrite it. "
                        "Move it away, then run aek merge again. Nothing was changed")


def _in_the_way(folder, path, known):
    """An untracked or ignored file where the merge would write. Git overwrites ignored ones without asking."""
    def tracked(name):
        """Whether Git tracks this very file, perhaps under a spelling that this disk treats as the same."""
        return any(name == other or os.path.lexists(folder / other) and os.path.samestat(
            (folder / name).lstat(), (folder / other).lstat()) for other in known.get(name.casefold(), ()))

    parts = path.split("/")
    for depth in range(1, len(parts) + 1):
        name = "/".join(parts[:depth])
        place = folder / name
        if not os.path.lexists(place):
            return None
        if place.is_dir() and not place.is_symlink():
            if depth == len(parts):
                inside = [file.relative_to(folder).as_posix() for file in place.rglob("*") if not file.is_dir()]
                return next((file for file in inside if not tracked(file)), None)
        elif not tracked(name):
            return name
    return None


def _already_there(folder, commit):
    """A merge that was cut off after it wrote the files, and before it moved the branch."""
    try:
        return (git(folder, "write-tree").strip() == checks.tree_of(folder, commit)
                and not git(folder, "diff-files", "--name-only", "--ignore-submodules=all", timeout=60))
    except Error:
        return False


def _move_local(root, branch, commit):
    local = _commit(root, f"refs/heads/{branch}")
    if not local or _contains(root, local, commit):
        return
    if not _contains(root, commit, local):
        raise Error(f"Local {branch} has commits that this merge does not have")
    folder = _checkout_of(root, branch)
    if folder and not _already_there(folder, commit):
        _ready(root, branch, commit)
        # These flags win over the owner's Git settings, which could otherwise stop or change this one move.
        git(folder, "-c", "merge.autoStash=false", "-c", "submodule.recurse=false", "merge", "--quiet", "--ff-only",
            "--commit", "--no-squash", "--no-verify-signatures", commit, timeout=300)
    else:
        git(root, "update-ref", f"refs/heads/{branch}", commit, local)
    if _commit(root, f"refs/heads/{branch}") != commit:
        raise Error(f"Local {branch} did not move")


def _make(root, tree, parents, message, when):
    """Write a commit. The same content always gives the same ID, so the yes and the merge name the same one."""
    def setting(name, otherwise):
        return git(root, "config", "--get", name, accepted=(0, 1)).strip() or otherwise

    name, email = setting("user.name", "AEK"), setting("user.email", "aek@localhost")
    identity = {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER")
                for what, value in (("NAME", name), ("EMAIL", email), ("DATE", f"@{when} +0000"))}
    above = [part for parent in parents for part in ("-p", parent)]
    return git(root, "-c", "i18n.commitEncoding=UTF-8", "commit-tree", tree, *above, "-m", message, env=identity).strip()


# What would be merged


def _base(root):
    """Fetch, and return the branch, its newest commit, the owner's settings and where a merge is pushed."""
    ref, _, cfg = plan_yes.main_branch(root)
    if ref is None:
        raise Error("AEK can't tell which branch is main. Run git remote set-head origin --auto, or commit to main first")
    branch = plan_yes.short(ref)
    origin = git(root, "config", "--get", "remote.origin.url", accepted=(0, 1)).strip()
    if not (cfg["github"] and origin):
        tip = _commit(root, f"refs/heads/{branch}")
        if not tip:
            raise Error(f"There is no local branch {branch}")
        return branch, tip, plan_yes.settings(root, tip), None
    _fetch(root, branch)
    tip = _commit(root, f"refs/remotes/origin/{branch}")
    cfg = plan_yes.settings(root, tip)
    if not cfg["github"] or cfg["branch"] not in (None, branch):
        raise Error(f"{plan_yes.SETTINGS} just changed on origin. Run aek merge again")
    local = _commit(root, f"refs/heads/{branch}")
    if local and not _contains(root, tip, local):
        raise Error(f"Local {branch} has work that GitHub doesn't. Move it to a branch of its own and merge it from there. "
                    f"git branch NAME {branch} keeps it")
    address = _push_address(root)
    if address != "origin" and _remote_tip(root, branch) != tip:
        raise Error(f"origin fetches from one address and pushes to another, and {branch} differs between them")
    return branch, tip, cfg, SIGN_IN.sub("", origin if address == "origin" else address)


def _proof(conn, task, commit):
    """The passing review by a verifier of exactly this commit, under the current plan."""
    entry = get(conn, notes.TASK, task["id"])
    if entry is None:
        return None
    note = notes.passing_review(SimpleNamespace(
        seats=entry, stamp=notes.stamp(task), notes=notes.task_notes(conn, task["id"])))
    if note is None or note["code"] != commit:
        return None
    return {"note": note["id"], "by": f"{note['from']}.{note['turn']}", "check": note["check"],
            "session": note.get("session") or "not reported",
            "builder_session": entry["seats"].get(entry["version"]["by"], {}).get("session") or "not reported"}


def _submitted(conn, task):
    commit = checks.submitted_commit(task)
    entry = get(conn, notes.TASK, task["id"])
    if not commit and entry and entry["version"]:
        commit = entry["version"]["code"]
    if not commit:
        raise Error(f"{task['id']} names no commit that was submitted. Submit the work first. If it was submitted without an "
                    "approved test, merge it with aek merge --commit ID --override REASON")
    return commit


def _merged_files(root, base, head, going_back):
    """The files that main would get, how far main moved, and the files that both sides changed."""
    if going_back:
        return git(root, "rev-parse", f"{head}^{{tree}}").strip(), 0, []
    start = git(root, "merge-base", base, head, accepted=(0, 1)).strip()
    if not start:
        raise Error("This work and main share no history")
    if start == base:
        return git(root, "rev-parse", f"{head}^{{tree}}").strip(), 0, []
    try:
        tree = git(root, "merge-tree", "--write-tree", "--no-messages", "--name-only", "-z", base, head, accepted=(0, 1),
                   timeout=120, errors="surrogateescape").split("\0")
    except Error:
        raise Error("Git could not try the merge. AEK needs Git 2.38 or newer for this") from None
    names = [name.encode("utf-8", "backslashreplace").decode() for name in tree[1:] if name]
    if names:
        raise Error(f"This work and main conflict in {', '.join(names[:5])}. Bring main into the branch, "
                    "then submit, test and review it again")
    ours, theirs = ({plan_yes._plain(path): path for path in plan_yes.changes(root, start, side)} for side in (head, base))
    differs = {plan_yes._plain(path) for path in plan_yes.changes(root, base, head)}
    both = sorted(ours[path].encode("utf-8", "backslashreplace").decode() for path in ours.keys() & theirs.keys() & differs)
    return tree[0], int(git(root, "rev-list", "--count", f"{start}..{base}")), both


def _task_result(root, conn, task, test, tree):
    """AEK's newest run of the approved test on exactly these files, for this plan and attempt."""
    binding = checks._binding(task)
    for row in reversed(checks._results(conn, task["id"])):
        if (row["approval"] == test["approval"] and row["binding"] == binding
                and (row.get("tree") or checks.tree_of(root, row["commit"])) == tree):
            return row
    return None


def _failed(root, conn, task, test, tree):
    return sum(not row["passed"] and row["approval"] == test["approval"]
               and (row.get("tree") or checks.tree_of(root, row["commit"])) == tree
               for row in checks._results(conn, task["id"]))


def _project_result(root, store, test, commit, tree, run):
    """The project-wide test on these files. It is run once, and the result is kept."""
    key = digest([test, tree])[:16]
    with store.transaction(write=False) as conn:
        row = get(conn, TEST, key)
    if run and (row is None or not row["passed"]):
        failed = row["failed_runs"] if row else 0
        files = checks.check_sources.tree(root, commit)
        started = now()
        _, result = checks.perform(root, commit, test, files, files)
        with store.transaction() as conn:
            row = put(conn, TEST, key, {"id": key, "commit": commit, "tree": tree, "command": test["command"],
                                        "expect": test["expect"], **result,
                                        "failed_runs": failed + (not result["passed"]), "started_at": started, "finished_at": now()},
                      replace=True)
    return row


def _waiting(conn):
    row = next((row for row in records(conn, MERGE) if row["state"] in {"pending", "landed"}), None)
    if row:
        raise Error(f"The merge of {row['title']} is not finished. Run aek merge --continue first")


def _own_code(root):
    """AEK must not come from the checkout it judges, or a branch could change its own check."""
    here = Path(__file__).resolve()
    for folder in checks._checkouts(root):
        if here.is_relative_to(folder) and git(folder, "ls-files", "--", here.relative_to(folder).as_posix()):
            raise Error("This AEK runs from the project it would merge. Use an installed copy of AEK for aek merge")


def _one_line(text, label):
    text = " ".join(line(text, label).split())
    if len(text) > 500 or not text.isprintable():
        raise Error(f"Keep the {label.lower()} under 500 plain characters")
    require_public_text(text, label)
    return text


def _changed_since():
    return Error("Something changed since that card, or it was never shown. Run aek merge again and show the owner the new card")


def _build(root, store, project, key, revision, override, *, run):
    """Work out one merge and everything it rests on. With run=False nothing is tested, for checking a yes."""
    _own_code(root)
    with store.transaction(write=False) as conn:
        _waiting(conn)
        number = max((int(row["id"]) for row in records(conn, MERGE)), default=0) + 1
        task = checks._task(conn, project, key) if key else None
        head = _submitted(conn, task) if task else _commit(root, revision)
    if not head or not _commit(root, head):
        raise Error("That commit is not in this repository")
    branch, base, cfg, pushes = _base(root)
    going_back = _contains(root, base, head)
    if going_back and task:
        raise Error(f"The submitted commit {head[:12]} is already on {branch}")
    tree, gained, both = _merged_files(root, base, head, going_back)
    if tree == git(root, "rev-parse", f"{base}^{{tree}}").strip():
        raise Error(f"{branch} already has exactly these files")
    _ready(root, branch, tree)
    changed = plan_yes.changes(root, base, tree)
    lines, too_big = plan_yes.reasons(root, base, tree, cfg["small_lines"], cfg["verifier_paths"])
    card = {
        "merge": number, "task": key, "submitted": head, "base": base, "branch": branch, "style": cfg["style"],
        "files": len(changed), "changed_lines": lines, "main_gained": gained, "pushes_to": pushes,
        "going_back": going_back, "plan": None, "test": None, "project_test": None, "review": None,
    }
    missing = []
    if both:
        missing.append(f"Main also changed {', '.join(both[:5])} since this work began. Bring main into the branch, then submit, "
                       "test and review it again")
    test = None
    if task:
        missing += _task_facts(store, task, card, too_big)
        with store.transaction(write=False) as conn:
            test = get(conn, checks.TEST, key)
        if not test:
            missing.append("No test was approved for this task")
    else:
        missing.append("This commit has no AEK task, so nothing checked its plan, test or review")
    if missing and not override:
        raise _refusal(missing)

    when = max(int(git(root, "show", "-s", "--no-show-signature", "--format=%ct", commit)) for commit in (base, head))
    parents = [base] if going_back or cfg["style"] == "squash" else [base, head]
    trial = _make(root, tree, parents, f"AEK test of {key or head}", when)
    if test:
        missing += _test_facts(root, store, project, task, test, tree, trial, card, run, override, base)
    if cfg["test"]:
        row = _project_result(root, store, cfg["test"], trial, tree, run)
        if row is None:
            raise _changed_since()
        card["project_test"] = {name: row[name] for name in ("passed", "expect", "outcome", "finished_at")} | {
            "failed_runs_on_these_files": row["failed_runs"]}
        if not row["passed"]:
            missing.append(f"The project-wide test did not pass on the merged files ({row['outcome']})")
    if missing and not override:
        raise _refusal(missing)
    if override and not missing:
        raise Error("Nothing is missing, so leave out --override")
    with store.transaction(write=False) as conn:
        card["last_small_merges"] = [
            {name: row[name] for name in ("task", "changed_lines", "approved_at")} for row in _landed(conn)
            if row["review"] == OWNER_READS][-3:]
    card |= {"missing": missing, "override": override}
    title = f"{'Go back to' if going_back else 'Merge'} {key or f'commit {head[:12]}'}"
    card["title"] = title.partition(" ")[2] if not going_back else title
    card["result"] = _make(root, tree, parents, _message(title, task, card, cfg["message_suffix"]), when)
    require_public_text(card, "Merge")
    return card | {"digest": digest(card)}


def _refusal(missing):
    return Error(f"Not merged: {'; '.join(missing)}. To merge anyway, the owner can give a reason with --override")


def _task_facts(store, task, card, too_big):
    missing = []
    with store.transaction(write=False) as conn:
        if task["stage"] not in FINISHED:
            missing.append(f"The task is in {task['stage']}, not in RECORD")
        if found := plan_yes.problem(conn, task):
            missing.append(found)
        else:
            given = get(conn, plan_yes.YES, task["id"])
            card["plan"] = {name: given[name] for name in ("approved_by", "approved_at", "approval")}
        approved = get(conn, "plan", task["change"]) if task["change"] else None
        if approved and approved["fingerprint"] != (task.get("plan") or {}).get("fingerprint"):
            missing.append("The OpenSpec plan was approved again since this work was planned")
        given = get(conn, plan_yes.YES, task["id"]) or {}
        card["review"] = _proof(conn, task, card["submitted"])
    if card["review"] is None:
        if task.get("small_job") and not too_big and not given.get("asked_for_reviewer"):
            card["review"] = OWNER_READS
        else:
            why = f". It is no small job: {'. '.join(too_big)}" if task.get("small_job") and too_big else ""
            missing.append(f"No verifier passed commit {card['submitted'][:12]} from a separate copy. A typed review does not "
                           f"count{why}")
    return missing


def _test_facts(root, store, project, task, test, tree, trial, card, run, override, base):
    with store.transaction(write=False) as conn:
        row = _task_result(root, conn, task, test, tree)
    if row is None and run:
        try:
            checks.run(store.path.parents[2], project, task["id"], trial, main=base)
        except Error as exc:
            if not override:
                raise Error(f"AEK could not run the approved test on the merged files. {exc}. If main brought that file, "
                            "bring main into the branch first") from None
    with store.transaction(write=False) as conn:
        row = _task_result(root, conn, task, test, tree)
        failed = _failed(root, conn, task, test, tree)
    if row is None:
        if not override:
            raise _changed_since()
        return ["AEK has no result of the approved test on the merged files"]
    card["test"] = {"check": row["id"], "passed": row["passed"], "expect": test["expect"],
                    "failed_runs_on_these_files": failed,
                    "not_covered": [name for name in task["criteria"] if name not in test["criteria"]]}
    if row["passed"]:
        return []
    return [(f"The approved test did not pass on the merged files (check {row['id']}, {row['outcome']}). "
            f"aek check run {task['id']} --commit {trial[:12]} runs it again")]


def _message(title, task, card, suffix):
    subject = f"{title}: {_shorten(task['objective'])}" if task else title
    review = card["review"]
    rows = [
        ("Task", card["task"] or "none"), ("Commit", card["submitted"]),
        ("Check", f"{card['test']['check']} ({'passed' if card['test']['passed'] else 'failed'})" if card["test"] else "none"),
        ("Review", f"note {review['note']} by {review['by']}" if isinstance(review, dict) else review or "none"),
        ("Override", card["override"]), ("Missing", "; ".join(card["missing"])),
    ]
    return f"{subject} {suffix}".strip() + "\n\n" + "\n".join(f"AEK-{name}: {' '.join(str(value).split())}" for name, value in rows if value)


def _shorten(text):
    text = " ".join(text.split())
    return text if len(text) <= 80 else text[:77] + "..."


def _words(card):
    """The card as the owner reads it."""
    def time(value):
        return datetime.fromisoformat(value).astimezone().strftime("%B %d at %H:%M")

    said = [f"{card['title']}?" if card["going_back"] else f"Merge {card['title']} into {card['branch']}?",
            f"{card['files']} file{'s' * (card['files'] != 1)}, {card['changed_lines']} changed lines."]
    if card["override"]:
        said.append(f"MISSING: {'; '.join(card['missing'])}.")
    if card["plan"]:
        said.append(f"{card['plan']['approved_by']} approved the plan on {time(card['plan']['approved_at'])}.")
    if (test := card["test"]) and test["passed"]:
        said.append(f"The approved test passed on the merged files (check {test['check']}, \"{test['expect']}\").")
        if test["not_covered"]:
            said.append(f"It does not cover: {'; '.join(test['not_covered'])}.")
    if test and test["failed_runs_on_these_files"]:
        said.append(f"It failed {test['failed_runs_on_these_files']} time(s) on these same files.")
    if card["project_test"] and card["project_test"]["passed"]:
        said.append("The project-wide test passed on them too.")
        if card["project_test"]["failed_runs_on_these_files"]:
            said.append(f"That one failed {card['project_test']['failed_runs_on_these_files']} time(s) on them before.")
    if isinstance(card["review"], dict):
        review = card["review"]
        said.append(f"{review['by']} passed commit {card['submitted'][:12]} (note {review['note']}, session {review['session']}, "
                    f"built in session {review['builder_session']}).")
    elif card["review"]:
        said.append("Nobody else reviewed this small job, so read the change yourself.")
        if card["last_small_merges"]:
            earlier = ", ".join(f"{row['task']} ({row['changed_lines']} lines)" for row in card["last_small_merges"])
            said.append(f"The last small merges were {earlier}.")
    if card["main_gained"]:
        said.append(f"Main gained {card['main_gained']} commit(s) since this work began.")
    said.append(f"This also pushes to {card['pushes_to']}." if card["pushes_to"] else "Nothing is pushed.")
    if card["override"]:
        said.append("The reason for merging anyway, in the words of whoever asked: \"" + card["override"].replace('"', "'") + '"')
    return " ".join(" ".join(said).split())


# The merge step


def _save(store, record, **change):
    """Move a merge on. If another aek merge moved it on first, that one's result stands."""
    with store.transaction() as conn:
        current = get(conn, MERGE, record["id"])
        if current["state"] != record["state"]:
            return current
        return put(conn, MERGE, record["id"], record | change, replace=True)


def _approve(root, store, project, key, revision, override, approval, approver):
    approver = _one_line(approver, "Approver")
    with store.transaction(write=False) as conn:
        used = next((row for row in records(conn, MERGE) if row["approval"] == approval), None)
    if used:
        if used["task"] != key or used["state"] == "cancelled":
            raise Error("That yes was used for a merge that was cancelled. Run aek merge again for a new card"
                        if used["state"] == "cancelled" else "That yes was for another merge")
        if used["state"] == "done":
            return used | {"already_merged": True}
    card = _build(root, store, project, key, revision, override, run=False)
    if card.pop("digest") != approval:
        raise _changed_since()
    record = card | {"id": str(card["merge"]), "approval": approval, "approved_by": approver, "approved_at": now(),
                     "state": "pending"}
    with store.transaction() as conn:
        _waiting(conn)
        put(conn, MERGE, record["id"], record)  # a second use of the same yes fails here
        conn.execute("DELETE FROM records WHERE kind=? AND id=?", (CARD, key or "commit"))
    return _finish(root, store, record)


def _finish(root, store, record, *, again=False):
    """Carry out an approved merge, or the rest of one that was cut off."""
    branch, result = record["branch"], record["result"]
    how = "Run aek merge --continue to finish or cancel it"
    if record["state"] == "pending":
        try:
            git(root, "update-ref", f"refs/aek/{record['task'] or 'commit'}/{record['submitted'][:12]}", record["submitted"])
            refused = _land(root, record, again=again)
        except Error as exc:
            raise Error(f"The merge stopped before AEK could tell whether {branch} moved. {exc}. {how}") from None
        if refused:
            record = _save(store, record, state="cancelled", ended_at=now(), reason=refused)
        if refused and record["state"] == "cancelled":
            raise Error(f"The merge was cancelled and {branch} is unchanged by it. {refused}. Run aek merge again for a new card")
        if not refused:
            record = _save(store, record, state="landed")
    if record["state"] == "done":
        return record
    if record["pushes_to"]:
        try:
            seen = f"refs/remotes/origin/{branch}"
            if not _commit(root, seen) or not _contains(root, seen, result):
                git(root, "update-ref", seen, result)
            _move_local(root, branch, result)
        except Error as exc:
            raise Error(f"The merge is pushed. Only local {branch} on this computer did not follow. {exc}. "
                        "Then run aek merge --continue") from None
    return _save(store, record, state="done", ended_at=now())


def _land(root, record, *, again=False):
    """Move main where it counts. Returns why it did not move, or None. An error means nobody knows."""
    branch, result, base = record["branch"], record["result"], record["base"]
    if not record["pushes_to"]:
        try:
            _move_local(root, branch, result)
        except Error as exc:
            tip = _commit(root, f"refs/heads/{branch}")
            if tip and _contains(root, tip, result):
                return None
            return str(exc)
        return None
    said = None
    if _remote_tip(root, branch) == base:
        code, out, said = _push(root, record)
        if code == 0:
            return None
        clear = any(row.startswith("!") and ("[rejected]" in row or "[remote rejected]" in row) for row in out.splitlines())
        if _remote_tip(root, branch) == base and (code is None or not (clear or again)):
            # The server may still be working on it, so this is no refusal yet.
            raise Error(f"The push got no clear answer: {said}")
    tip = _remote_tip(root, branch)
    if tip == result:
        return None
    if tip != base and tip:
        _fetch(root, branch)
        if _contains(root, f"refs/remotes/origin/{branch}", result):
            return None
        return f"{branch} moved on origin"
    return f"origin refused the push: {said}" if tip else f"{branch} is gone from origin"


def _resume(root, store, key):
    with store.transaction(write=False) as conn:
        record = next((row for row in records(conn, MERGE) if row["state"] in {"pending", "landed"}), None)
    if record is None or key not in (None, record["task"]):
        raise Error("No merge is waiting to be finished")
    return _finish(root, store, record, again=True)


# Afterwards


def _landed(conn):
    return sorted((row for row in records(conn, MERGE) if row["state"] in LANDED), key=lambda row: int(row["id"]))


def made_from(conn, key, commit):
    """The submitted commit that this task's merge commit was made from, if AEK made it."""
    return next((row["submitted"] for row in records(conn, MERGE) if (row["task"], row["result"]) == (key, commit)), None)


def history(root, store):
    """Compare main with AEK's merges since the first one."""
    ref, _, cfg = plan_yes.main_branch(root)
    with store.transaction(write=False) as conn:
        rows = sorted(records(conn, MERGE), key=lambda row: int(row["id"]))
        protected = get(conn, protect.PROTECT, "main")
    branch = plan_yes.short(ref) if ref else "main"
    names = [f"refs/heads/{branch}", *([f"refs/remotes/origin/{branch}"] if cfg and cfg["github"] else [])]
    tips = [tip for tip in (_commit(root, name) for name in names) if tip]

    def on_main(row):
        return bool(_commit(root, row["result"])) and any(_contains(root, tip, row["result"]) for tip in tips)

    # A push that seemed to fail can still arrive later, so main has the last word.
    merges = [row for row in rows if row["state"] in LANDED or on_main(row)]
    cancelled = len([row for row in rows if row["state"] == "cancelled" and row not in merges])
    starts = protected["starts"] if protected else [row["base"] for row in merges[:1]]
    found = {"since": starts[0] if starts else None, "merges": [], "overrides": sum(bool(row["override"]) for row in merges),
             "cancelled": cancelled, "not_through_aek": [], "no_longer_on_main": []}
    if protected and protected["earlier"]:
        found["restarts"] = len(protected["earlier"])
    if protected:
        gone = [code for code in starts if not any(_contains(root, tip, code) for tip in tips if _commit(root, code))]
        if gone:
            found["start_no_longer_on_main"] = gone
    if not starts:
        return found | {"note": "AEK has not merged anything here yet"}
    for row in merges:
        shown = {name: row[name] for name in ("task", "result", "submitted", "approved_by", "approved_at", "override", "missing")}
        found["merges"].append(shown)
        if not on_main(row):
            found["no_longer_on_main"].append(shown)
    known = {row["result"] for row in merges}
    for row in merges:
        if not row["going_back"] and _commit(root, row["submitted"]) and _commit(root, row["base"]):
            known |= set(git(root, "rev-list", row["submitted"], f"^{row['base']}", limit=5_000_000).split())
    start = [f"^{code}" for code in starts if _commit(root, code)]
    log = tips and git(root, "log", "--no-show-signature", "--format=%H%x09%cI%x09%s", *tips, *start, "--", limit=20_000_000, timeout=60, errors="replace")
    around = [row.split("\t", 2) for row in log.split("\n") if row and row[:row.index("\t")] not in known]
    found["not_through_aek"] = [{"commit": code, "when": when, "subject": redact(subject)[:200]}
                                for code, when, subject in around[:50]]
    found["merges"] = found["merges"][:-21:-1]
    if len(around) > 50:
        found["and_more"] = len(around) - 50
    return found


def _escaped(card):
    return MARKUP.sub(lambda match: f"\\{match[0]}", card["card"])


def waiting_cards(conn):
    """Rows for the board, so that the owner can compare the card with what an agent says."""
    return [f"- **code {card['code']}** {_escaped(card)}" for card in records(conn, CARD)]


# Command line


def add_parser(commands):
    start = commands.add_parser("merge", help="Show the owner one merge into main, and carry it out after their yes")
    start.add_argument("key", nargs="?", metavar="TASK|history|protect",
                       help="Task to merge, history to compare main with AEK's merges, or protect to refuse other ways into main")
    start.add_argument("--commit", metavar="ID", help="Merge a commit without a task, or go back to an earlier one. Needs --override")
    start.add_argument("--override", metavar="REASON", help="Merge although something is missing")
    start.add_argument("--approve", metavar="DIGEST")
    start.add_argument("--approved-by")
    start.add_argument("--continue", dest="resume", action="store_true", help="Finish or cancel a merge that was cut off")
    start.add_argument("--off", action="store_true", help="With protect: remove the hook")
    start.add_argument("--restart", action="store_true", help="With protect: let the history start from here")


def command(root, project, args):
    from aek import notes_vault

    store, _ = notes_vault.open_store(root)
    given = [args.commit, args.override, args.approve, args.approved_by]
    if args.key == "protect":
        if args.resume or any(value is not None for value in given) or (args.off and args.restart):
            raise Error("protect takes --off or --restart, and no other option")
        return protect.protect(root, store, off=args.off, restart=args.restart)
    if args.off or args.restart:
        raise Error("--off and --restart go with aek merge protect")
    if args.key == "history" or args.resume:
        if any(value is not None for value in given) or (args.key == "history" and args.resume):
            raise Error("history and --continue take no other options")
        if args.key == "history":
            return history(root, store)
        return _after(store, _resume(root, store, args.key))
    if (args.key is None) == (args.commit is None):
        raise Error("Name one task, or one commit with --commit")
    if args.commit is not None and args.override is None:
        raise Error("This commit has no AEK task, so nothing checked it. Give the owner's reason with --override")
    if args.approved_by is not None and args.approve is None:
        raise Error("--approved-by goes with --approve")
    override = None if args.override is None else _one_line(args.override, "Reason")
    if args.approve is not None:
        return _after(store, _approve(root, store, project, args.key, args.commit, override, args.approve, args.approved_by))
    signal.signal(signal.SIGTERM, checks._terminated)
    card = _build(root, store, project, args.key, args.commit, override, run=True)
    target = shlex.quote(args.key) if args.key else f"--commit {card['submitted']}"
    reason = f" --override {shlex.quote(override)}" if override else ""
    shown = {"card": _words(card), "code": card["digest"][:8]}
    with store.transaction() as conn:
        put(conn, CARD, args.key or "commit", shown | {"id": args.key or "commit", "at": now()}, replace=True)
    if warning := protect.open_main(root):
        shown["warning"] = warning
    return shown | card | {"to_approve": f"aek merge {target}{reason} --approve {card['digest']} --approved-by NAME"} | _board(store)


def _after(store, record):
    then = {"next": f"Record {record['task']} with aek workflow step"} if record["task"] else {}
    return record | then | _board(store)


def _board(store: Store):
    from aek import notes_vault

    with store.transaction(write=False) as conn:
        if get(conn, notes_vault.KIND, "vault") is None:
            return {}
        try:
            folder = notes_vault.folder(conn)
        except Error as exc:
            return {"problems": [str(exc)]}
    return notes_vault.refresh(store, folder)
