"""Offline Git plumbing for reviewed starters and untrusted text patches."""

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from aek import eval_pilot_spec as spec
from aek.core import Error, project_path, trusted_command
from aek.environment_registry import safe_path
from aek.eval_manifest import MAX_ARTIFACT
from aek.intelligence_source import digest, tool_environment

MAX_PATCH = MAX_ARTIFACT
MAX_COMMIT = 8_192


def git(root, *args, data=None, max_output=2_000_000):
    binary = trusted_command("git", root)
    if not binary:
        raise Error("Git is required for pilot preparation and static replay")
    env = tool_environment() | {
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "file",
        "GIT_ATTR_NOSYSTEM": "1", "GIT_CONFIG_SYSTEM": os.devnull, "GIT_NO_REPLACE_OBJECTS": "1",
    }
    cmd = [binary, "-c", "core.fsmonitor=false", "-c", "core.hooksPath=.git/aek-disabled-hooks",
           "-c", "core.autocrlf=false", "-c", "core.attributesFile=" + os.devnull,
           "-c", "core.protectNTFS=true", "-c", "core.protectHFS=true", *args]
    try:
        result = subprocess.run(cmd, cwd=root, input=data if data is not None else b"",
                                capture_output=True, timeout=75, env=env, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise Error("Offline Git pilot operation could not run or timed out") from None
    if result.returncode or len(result.stdout) > max_output:
        raise Error(f"Offline Git {args[0]} failed. Check pinned source availability or patch format")
    return result.stdout


def distinct(first, second):
    return not (first.is_relative_to(second) or second.is_relative_to(first))


def local_path(value):
    path = Path(value)
    if not path.is_absolute():
        raise Error("Use an absolute local path for pilot inputs and checkouts")
    return safe_path(path)


def source_path(value, root):
    path = local_path(value)
    if not path.is_dir() or not distinct(path, root):
        raise Error("Use a separate local reviewed source repository")
    return path


def new_path(value, *protected):
    path = local_path(value)
    if not path.parent.is_dir() or path.exists() or any(not distinct(path, p) for p in protected):
        raise Error("Use a new disposable directory outside management, source and trial workspaces")
    path.mkdir(mode=0o700)
    return path


def discard_unpublished(root):
    # Git marks these files read-only on Windows. All entries are in a Git
    # directory created by us in the current operation, before agent access.
    if os.name == "nt":
        objects = root / ".git" / "objects"
        for path in objects.glob("*/*"):
            if not path.is_symlink() and path.is_file():
                path.chmod(stat.S_IWRITE | stat.S_IREAD)
    shutil.rmtree(safe_path(root))


def tree_paths(root, revision):
    raw = git(root, "ls-tree", "-r", "-z", revision)
    paths = {}
    for item in raw.split(b"\0")[:-1]:
        head, encoded = item.split(b"\t", 1)
        mode, kind, _ = head.split()
        name = encoded.decode("utf-8")
        project_path(root, name)
        folded = name.casefold()
        if (kind != b"blob" or mode not in {b"100644", b"100755"} or folded in paths
                or ".git" in folded.split("/")):
            raise Error("Reviewed starter contains unsupported Git entries or conflicting paths")
        paths[folded] = name
    return paths


def setup(root, source, task, *, checkout):
    revision = spec.sha(task["revision"], "starter commit", 40)
    git(root, "init", "--template=", "--object-format=sha1", "--initial-branch=aek-pilot")
    # Transfer only the exact commit and its tree closure. Git never sees a
    # network URL, and the trial receives no ancestor objects or remote refs.
    tree_id = git(source, "rev-parse", "--verify", revision + "^{tree}").strip()
    objects = git(source, "rev-list", "--objects", "--no-object-names", tree_id.decode())
    pack = git(source, "pack-objects", "--stdout", data=revision.encode() + b"\n" + objects,
               max_output=80_000_000)
    git(root, "index-pack", "--stdin", data=pack)
    (root / ".git" / "shallow").write_bytes(revision.encode() + b"\n")
    tree = tree_paths(root, revision)
    if any(tree.get(name.casefold()) != name for name in task["scope"]):
        raise Error("Pilot write scope must name existing starter files with exact casing")
    if checkout:
        git(root, "checkout", "--detach", revision)
    else:
        git(root, "read-tree", revision)
    return tree


def confined_starter(paths):
    blocked = {".agents", ".claude", ".codex", ".aek", ".mcp.json", "openspec", "pilot-task.md",
               "aek-pilot.md", "agents.override.md"}
    if any(set(name.split("/")) & blocked for name in paths):
        raise Error("Starter contains treatment paths. Review a clean pinned revision")


def bounded_file(path, maximum):
    if not path.is_file():
        raise Error("Missing pilot input artifact")
    with path.open("rb") as handle:
        data = handle.read(maximum + 1)
    if len(data) > maximum:
        raise Error("Pilot artifact exceeds the supported byte ceiling")
    return data


def patch_inputs(root, directory, paths, workspace):
    base = source_path(directory, root)
    if not distinct(base, workspace):
        raise Error("Keep submitted artifacts outside the trial checkout")
    return {name: bounded_file(project_path(base, name), limit) for name, limit in paths.items()}


def commit_tree(commit, initial):
    try:
        header, _ = commit.split(b"\n\n", 1)
        lines = header.split(b"\n")
        valid = (lines[0].startswith(b"tree ") and b"\0" not in commit
                 and [x for x in lines if x.startswith(b"parent ")] == [b"parent " + initial.encode()]
                 and len([x for x in lines if x.startswith(b"tree ")]) == 1)
        if valid:
            return spec.sha(lines[0][5:].decode("ascii"), "candidate tree", 40)
    except (ValueError, IndexError, UnicodeError):
        pass
    raise Error("Candidate must be a single Git commit with the exact starter as parent")


def reconstruct(root, source, task, patch, commit):
    if (not 0 < len(patch) <= MAX_PATCH or b"\0" in patch or b"\nGIT binary patch\n" in patch
            or not 0 < len(commit) <= MAX_COMMIT):
        raise Error("Use a bounded text patch and a single commit object")
    expected = commit_tree(commit, task["revision"])
    setup(root, source, task, checkout=False)
    git(root, "apply", "--cached", "--whitespace=nowarn", "-", data=patch)
    raw = git(root, "diff", "--cached", "--raw", "--no-renames", "-z", task["revision"], "--")
    values = raw.split(b"\0")[:-1]
    changed = []
    for state, encoded in zip(values[::2], values[1::2], strict=True):
        old, new, _, _, status = state[1:].split()
        name = encoded.decode("utf-8")
        if old != new or status != b"M" or name not in task["scope"]:
            raise Error("Candidate patch changes paths or file types outside the approved scope")
        changed.append(name)
    tree = git(root, "write-tree").decode().strip()
    if not changed or tree != expected:
        raise Error("Applied patch does not match the candidate commit tree")
    final = git(root, "hash-object", "-t", "commit", "--stdin", data=commit).decode().strip()
    if not re.fullmatch(r"[a-f0-9]{40}", final):
        raise Error("Could not determine candidate commit identity")
    return {"final_commit": final, "tree": tree, "changed_files": changed,
            "patch_sha256": digest(patch), "commit_sha256": digest(commit)}


def replay(source, task, patch, commit):
    with TemporaryDirectory(prefix="aek-pilot-review-") as folder:
        return reconstruct(Path(folder), source, task, patch, commit)
