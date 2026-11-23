"""Independent, bounded inspection of a stopped pilot checkout."""

import hashlib
import os
import re
import stat
import zlib
from pathlib import Path

from aek import eval_manifest as manifest
from aek import eval_pilot_git as git
from aek.core import Error, project_path

VERSION = 1
MAX_ENTRIES = 20_000
MAX_FILE = 80_000_000
MAX_BYTES = 300_000_000
MAX_INDEX = 4_000_000
MAX_BOOKKEEPING = 1_000_000
TRIAL_STATE = ".aek/local/state.sqlite3"
MAX_TRIAL_STATE = 4_000_000
LOOSE = re.compile(r"objects/[a-f0-9]{2}/[a-f0-9]{38}\Z")
ORDINARY = {"HEAD", "index", "logs/HEAD", "COMMIT_EDITMSG"}


def identity(path):
    info = path.lstat()
    return [info.st_dev, info.st_ino]


def _stamp(info, *, cross_api=False):
    changed = None if cross_api and os.name == "nt" else info.st_ctime_ns
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, changed, info.st_mode


def _special(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def _file(path, ceiling, *, raw=False):
    before = path.lstat()
    if (_special(before) or not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
            or before.st_size > ceiling):
        raise Error("Final inspection found a linked, special, or oversized file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as handle:
        opened = os.fstat(handle.fileno())
        # Windows reports creation time and change time differently across stat APIs.
        if _stamp(opened, cross_api=True) != _stamp(before, cross_api=True):
            raise Error("A file changed while final inspection was reading it")
        if raw:
            value = handle.read(ceiling + 1)
        else:
            digest = hashlib.sha256()
            remaining = before.st_size
            while remaining:
                block = handle.read(min(remaining, 256 * 1024))
                if not block:
                    raise Error("A file changed while final inspection was reading it")
                digest.update(block)
                remaining -= len(block)
            value = digest.hexdigest()
        if handle.read(1) or _stamp(os.fstat(handle.fileno())) != _stamp(opened):
            raise Error("A file changed while final inspection was reading it")
    if _stamp(path.lstat()) != _stamp(before):
        raise Error("A file changed while final inspection was reading it")
    mode = stat.S_IMODE(before.st_mode) if os.name != "nt" else None
    return value if raw else [value, before.st_size, mode]


def _snapshot(root, *, skip_git=False):
    """Read every entry, including ignored paths. Never follow links or reparse points."""
    files, dirs, seen = {}, set(), set()
    stack = [(root, "")]
    total = 0
    while stack:
        folder, relative = stack.pop()
        before = folder.lstat()
        if _special(before) or not stat.S_ISDIR(before.st_mode):
            raise Error("Final inspection found an unsafe checkout directory")
        with os.scandir(folder) as entries:
            for entry in entries:
                name = f"{relative}/{entry.name}" if relative else entry.name
                if skip_git and name == ".git":
                    continue
                if name.casefold() in seen or len(seen) >= MAX_ENTRIES:
                    raise Error("Final inspection found case-conflicting paths or too many entries")
                seen.add(name.casefold())
                path = project_path(root, name)
                info = path.lstat()
                if _special(info):
                    raise Error("Final inspection found a symlink or reparse point")
                if stat.S_ISDIR(info.st_mode):
                    dirs.add(name)
                    stack.append((path, name))
                    continue
                total += info.st_size
                if total > MAX_BYTES:
                    raise Error("Final inspection exceeds its total file byte limit")
                files[name] = _file(path, MAX_FILE)
        if _stamp(folder.lstat()) != _stamp(before):
            raise Error("A directory changed during final inspection")
    return files, dirs


def _metadata(root):
    files, dirs = _snapshot(project_path(root, ".git"))
    fixed = {name: value for name, value in files.items() if name not in ORDINARY
             and not LOOSE.fullmatch(name)}
    # Git adds loose-object fanout directories and a detached HEAD reflog.
    fixed_dirs = sorted(name for name in dirs if name != "logs"
                        and not re.fullmatch(r"objects/[a-f0-9]{2}", name))
    if any(files[name][1] > MAX_BOOKKEEPING for name in (ORDINARY & files.keys()) - {"index"}):
        raise Error("Git bookkeeping exceeds the final inspection limit")
    loose = {name.removeprefix("objects/").replace("/", "") for name in files if LOOSE.fullmatch(name)}
    return manifest.fingerprint([fixed, fixed_dirs]), manifest.fingerprint([files, sorted(dirs)]), loose


def baseline(root, overlays):
    return {
        "identity": identity(root),
        "git_protected": _metadata(root)[0],
        "scaffold_modes": {name: _file(project_path(root, name), 64_000)[2] for name in overlays},
    }


def check_baseline(root, prepared):
    if (not prepared or identity(root) != prepared["identity"]
            or _metadata(root)[0] != prepared["git_protected"]):
        raise Error("Prepared Git metadata or checkout identity changed. Prepare a fresh trial")


def _tree_objects(root, tree):
    records = git.git(root, "ls-tree", "-r", "-t", "-z", tree).split(b"\0")[:-1]
    return {row.split(b"\t", 1)[0].split()[2].decode("ascii") for row in records} | {tree}


def _check_objects(root, expected, candidate, starter, commit, loose):
    original_tree = git.git(expected, "rev-parse", f"{starter}^{{tree}}").decode().strip()
    new_objects = _tree_objects(expected, candidate["tree"]) - _tree_objects(expected, original_tree)
    new_objects.add(candidate["final_commit"])
    total = 0
    for object_id in sorted(new_objects | loose):
        git_id = f".git/objects/{object_id[:2]}/{object_id[2:]}"
        try:
            packed = _file(project_path(root, git_id), MAX_FILE, raw=True)
            dec = zlib.decompressobj()
            body = dec.decompress(packed, min(MAX_FILE, MAX_BYTES - total) + 1)
            total += len(body)
            if (len(body) > MAX_FILE or total > MAX_BYTES or not dec.eof or dec.unused_data
                    or hashlib.sha1(body).hexdigest() != object_id):
                raise Error("The trial Git object does not match the independently replayed object")
        except (FileNotFoundError, zlib.error):
            raise Error("A required final Git object is missing or corrupt") from None
        if object_id == candidate["final_commit"]:
            header, data = body.split(b"\0", 1)
            if header != f"commit {len(commit)}".encode() or data != commit:
                raise Error("The trial Git commit bytes differ from the submitted candidate")


def runtime_state(prep):
    """This D-only SQLite file is trial data. Its bytes stay in the disposable checkout."""
    return TRIAL_STATE if prep["arm"] == "d" and TRIAL_STATE in prep["files"] else None


def inspect(expected, prep, candidate, commit):
    """Compare the actual checkout with the independently reconstructed index and files."""
    baseline_pins = prep.get("worktree_baseline")
    if not baseline_pins:
        raise Error("Final inspection requires a fresh preparation with Git metadata pins")
    root = git.local_path(prep["workspace"])
    if identity(root) != baseline_pins["identity"]:
        raise Error("The original trial checkout identity changed")
    protected, observed_metadata, loose = _metadata(root)
    if protected != baseline_pins["git_protected"]:
        raise Error("Unexpected Git metadata changes in the trial checkout")
    if _file(project_path(root, ".git/HEAD"), 128, raw=True) != (
        candidate["final_commit"] + "\n"
    ).encode():
        raise Error("The trial checkout HEAD is not the detached submitted commit")
    _check_objects(root, expected, candidate, prep["task"]["revision"], commit, loose)

    expected_index = git.git(expected, "ls-files", "--stage", "-z")
    git.git(expected, "checkout-index", "--all")
    expected_files, expected_dirs = _snapshot(expected, skip_git=True)
    # Read the original index as inert bytes under the clean replay repository.
    # Git never sees the original config, refs, hooks or object alternates.
    index = _file(project_path(root, ".git/index"), MAX_INDEX, raw=True)
    (expected / ".git/index").write_bytes(index)
    if git.git(expected, "ls-files", "--stage", "-z") != expected_index:
        raise Error("The trial index contains staged changes outside the submitted commit")
    if any(not entry.startswith(b"H ") for entry in
           git.git(expected, "ls-files", "-v", "-z").split(b"\0")[:-1]):
        raise Error("The trial index contains unexpected flags on tracked paths")

    actual, dirs = _snapshot(root, skip_git=True)
    overlay_hashes = prep["files"]
    names = expected_files.keys() | overlay_hashes.keys()
    expected_dirs |= {str(parent).replace("\\", "/") for name in overlay_hashes
                      for parent in Path(name).parents if str(parent) != "."}
    if actual.keys() - names or dirs - expected_dirs:
        raise Error("Unexpected untracked or ignored paths in the final trial checkout")
    runtime = runtime_state(prep)
    for name in overlay_hashes:
        state = actual.get(name, [None, None, None])
        if name == runtime and state[0] != overlay_hashes[name] and state[0] is not None:
            content = _file(project_path(root, name), MAX_TRIAL_STATE, raw=True)
            if not content.startswith(b"SQLite format 3\0") or hashlib.sha256(content).hexdigest() != state[0]:
                raise Error("Final trial-local AEK state has an invalid or unstable file format")
        elif state[0] != overlay_hashes[name]:
            raise Error("Protected scaffold files changed in the final trial checkout")
        if state[2] != baseline_pins["scaffold_modes"][name]:
            raise Error("Protected scaffold file modes changed in the final trial checkout")
    if any(actual.get(name) != value for name, value in expected_files.items()):
        raise Error("The final trial checkout has unstaged tracked changes or mode changes")

    # Catch metadata changes during the file inspection as well as across receipt/import.
    if _metadata(root)[1] != observed_metadata or identity(root) != baseline_pins["identity"]:
        raise Error("Trial Git metadata or workspace changed during final inspection")
    return {
        "index": "matches-candidate", "staged_changes": 0, "unstaged_changes": 0,
        "unexpected_untracked_or_ignored": 0, "protected_scaffold": len(overlay_hashes) - bool(runtime),
        "trial_local_state_sha256": actual[runtime][0] if runtime else None,
        "tracked_files": len(expected_files), "git_metadata_sha256": observed_metadata,
        "worktree_sha256": manifest.fingerprint([actual, sorted(dirs)]),
    }
