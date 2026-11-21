"""Approve and track task-owned native Git worktrees."""

from __future__ import annotations

import hashlib
import json
import platform
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

from aek.core import Error, get, identifier, now, put, required
from aek.environment_registry import GIT_REVISION, active_kind, git, repository, safe_path

KIND = "task-worktree"


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def commit(value):
    if not isinstance(value, str) or not GIT_REVISION.fullmatch(value):
        raise Error("Provide an exact Git commit ID")
    return value


def _loc(root, project, key):
    return safe_path(root.parent / f".aek-workspaces-{identifier(project)}" / identifier(key))


def location(project, key, destination):
    path_type = PureWindowsPath if destination["os"] == "windows" else PurePosixPath
    path = path_type(destination["repository"]["path"]).parent / f".aek-workspaces-{identifier(project)}" / identifier(key)
    return {"path": str(path), "branch": f"aek/{key}"}


def _native_context(root, assignment):
    current = repository(root, assignment["project"])
    destination = assignment["target"]
    expected = destination["repository"]
    if not (
        destination["os"] == platform.system().lower() and destination["kind"] == active_kind()
        and current["storage"] == "native" and current["identity"] == expected["identity"]
        and Path(current["path"]) == Path(expected["path"])
        and Path(current["git_common"]) == Path(expected["git_common"])
    ):
        raise Error("Run workspace management in the approved native target checkout")
    return current


def plan(root, assignment):
    if assignment["state"] != "approved" or not assignment["requirements"]["write"]:
        raise Error("Approve a writable assignment before preparing its worktree")
    current = _native_context(root, assignment)
    key = assignment["id"]
    base = commit(assignment["base"])
    if git(root, "rev-parse", "--verify", f"{base}^{{commit}}").strip() != base:
        raise Error("The approved Git base is unavailable")
    expected = location(assignment["project"], key, assignment["target"])
    branch = expected["branch"]
    path = _loc(root, assignment["project"], key)
    if assignment["workspace_plan"] != expected or path != Path(expected["path"]):
        raise Error("Workspace location differs from the approved assignment")
    if path.exists() or git(root, "for-each-ref", "--format=%(refname)", f"refs/heads/{branch}").strip():
        raise Error("Workspace path or branch already exists. Inspect it before proceeding")
    # A second Git checkout as the parent would hide task files inside that checkout.
    parent = path.parent
    if parent.exists() and git(parent, "rev-parse", "--show-toplevel", accepted=(0, 128)).strip():
        raise Error("Choose a target checkout whose managed workspace root is outside Git worktrees")
    if git(root.parent, "rev-parse", "--show-toplevel", accepted=(0, 128)).strip():
        raise Error("Nested target checkouts cannot create sibling worktrees")
    item = {
        "task": key, "project": assignment["project"], "assignment": assignment["approval"],
        "path": str(path), "branch": branch, "base": base, "git_common": current["git_common"],
        "repository": current["identity"], "environment": assignment["target"]["id"],
    }
    return item | {"digest": digest(item), "operation": "Create isolated Git worktree with hooks and filters disabled"}


def _checkout_config(root):
    # Git for Windows can configure LFS at system scope. Neutralize every configured external filter.
    keys = git(root, "config", "--name-only", "--get-regexp", r"^filter\.", accepted=(0, 1))
    names = set()
    for key in keys.splitlines():
        match = re.fullmatch(r"filter\.([a-zA-Z0-9._-]{1,80})\.(?:clean|smudge|process|required)", key)
        if not match:
            raise Error("Review unsupported external Git filter configuration before checkout")
        names.add(match[1])
    if len(names) > 20:
        raise Error("Too many Git filters are configured")
    return [arg for name in sorted(names) for suffix in ("process=", "smudge=", "clean=", "required=false")
            for arg in ("-c", f"filter.{name}.{suffix}")]


def inspect(root, record):
    path = safe_path(Path(record["path"]))
    if not path.is_dir():
        raise Error("Managed worktree path is missing")
    if Path(git(path, "rev-parse", "--show-toplevel").strip()).resolve() != path:
        raise Error("Managed path is outside the approved Git worktree")
    common = Path(git(path, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()).resolve()
    branch = git(path, "symbolic-ref", "-q", "--short", "HEAD", accepted=(0, 1)).strip()
    if common != Path(record["git_common"]) or branch != record["branch"]:
        raise Error("Worktree repository or branch ownership differs from the approved record")
    ref = git(root, "worktree", "list", "--porcelain", "-z").split("\0")
    if not any(line.startswith("worktree ") and Path(line[9:]).resolve() == path for line in ref):
        raise Error("Worktree is not registered with the approved Git repository")
    status = git(path, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored=matching")
    return record | {"head": git(path, "rev-parse", "HEAD").strip(), "dirty": bool(status)}


def create(store, root, assignment, approval=None):
    key = assignment["id"]
    with store.transaction() as conn:
        previous = get(conn, KIND, key)
        if previous and previous["state"] == "creating":
            _native_context(root, assignment)
            if not approval or approval != previous["digest"] or previous["assignment"] != assignment["approval"]:
                raise Error("An interrupted workspace requires the original approval and ownership check")
            observed = inspect(root, previous)
            if observed["head"] != previous["base"] or observed["dirty"]:
                raise Error("Interrupted workspace contains unexpected work. Preserve it for manual review")
            previous["state"] = "ready"
            return put(conn, KIND, key, previous, replace=True)
        if previous and previous["state"] == "ready" and assignment["state"] == "approved" and (
            previous["assignment"] == assignment["approval"] and previous["digest"] == approval
        ):
            _native_context(root, assignment)
            inspect(root, previous)
            return previous
        if previous:
            raise Error("A workspace receipt already exists for this assignment")
        preview = plan(root, assignment)
        if approval is None:
            return preview
        if approval != preview["digest"]:
            raise Error("Workspace approval must match the current preview digest")
        record = preview | {"state": "creating", "created_at": now()}
        put(conn, KIND, key, record)
    path = safe_path(Path(record["path"]))
    filters = _checkout_config(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        git(root, *filters, "worktree", "add", "-b", record["branch"], str(path), record["base"], timeout=45)
        observed = inspect(root, record)
        if observed["head"] != record["base"]:
            raise Error("Prepared worktree does not match the approved commit")
    except Error as exc:
        raise Error(f"{exc}. Preserve the workspace and inspect it before retrying") from None
    with store.transaction() as conn:
        record["state"] = "ready"
        return put(conn, KIND, key, record, replace=True)


def cleanup(store, root, key, approval=None):
    with store.transaction() as conn:
        entry = required(conn, KIND, identifier(key))
        if entry["state"] != "ready":
            raise Error("Only ready managed worktrees can be cleaned up")
        current = inspect(root, entry)
        if current["dirty"]:
            raise Error("Cleanup blocked by uncommitted, untracked or ignored worktree files")
        safe = {
            "task": key, "path": current["path"], "branch": current["branch"], "head": current["head"],
            "git_common": current["git_common"], "operation": "Remove clean worktree and retain branch",
        }
        token = digest(safe)
        if approval is None:
            return safe | {"digest": token}
        if approval != token:
            raise Error("Cleanup approval must match a fresh preview digest")
        git(root, "worktree", "remove", current["path"], timeout=45)
        entry["state"] = "removed"
        entry["removed_head"] = current["head"]
        entry["removed_at"] = now()
        return put(conn, KIND, key, entry, replace=True)


def changed(root, receipt, base, reported):
    state = inspect(root, receipt)
    if state["head"] != commit(reported) or state["dirty"]:
        raise Error("Result must match the clean, managed branch HEAD")
    return changed_commit(root, base, reported)


def retained_changes(root, receipt, assignment):
    """Validate the exact local branch left by an approved worktree cleanup."""
    current = _native_context(root, assignment)
    branch = assignment["workspace_plan"]["branch"]
    reviewed = commit(assignment["result"]["commit"])
    if (
        receipt["state"] != "removed" or receipt["task"] != assignment["id"]
        or receipt["assignment"] != assignment["approval"] or receipt["base"] != assignment["base"]
        or receipt["git_common"] != current["git_common"] or receipt["repository"] != current["identity"]
        or receipt["branch"] != branch or assignment["result"]["branch"] != branch
    ):
        raise Error("Cleanup receipt does not match the approved assignment and branch")
    if receipt.get("removed_head", reviewed) != reviewed:
        raise Error("Cleaned worktree HEAD differs from the reviewed commit")
    ref = f"refs/heads/{branch}"
    tip = git(root, "show-ref", "--verify", "--hash", ref, accepted=(0, 1, 128)).strip()
    if not tip:
        raise Error("Retained branch is missing from the approved Git repository")
    if git(root, "symbolic-ref", "--quiet", "--no-recurse", ref, accepted=(0, 1, 128)).strip():
        raise Error("Retained branch must be a direct branch reference")
    if tip != reviewed:
        raise Error("Retained branch no longer points to the reviewed commit")
    return changed_commit(root, assignment["base"], reviewed)


def changed_commit(root, base, reported):
    if git(root, "merge-base", commit(base), commit(reported)).strip() != base:
        raise Error("Result is not descended from the approved base")
    paths = git(root, "diff", "--no-ext-diff", "--no-textconv", "--no-renames",
                "--name-only", "-z", base, reported, "--")
    return [name for name in paths.split("\0") if name]
