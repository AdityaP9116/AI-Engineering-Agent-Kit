"""Offline patch receipt verification; this module neither applies nor executes patches."""
import hashlib
import hmac
import json
import os
import re
import secrets

from aek import intelligence_source as git
from aek.core import Error, identifier
from aek.workspace import digest

KEY_ENV = "AEK_PATCH_CONTROLLER_KEY"
HEX = re.compile(r"[a-f0-9]{64}")
PATH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")
HUNK = re.compile(r"@@ -([0-9]{1,10})(?:,([0-9]{1,10}))? \+([0-9]{1,10})(?:,([0-9]{1,10}))? @@(?: .*)?")
INDEX = re.compile(r"index [a-f0-9]{7,64}\.\.[a-f0-9]{7,64} 100644")


def _checkout(root):
    from aek.workflow_continuity import checkout_identity

    try:
        return checkout_identity(root), git.revision(root)["revision"]
    except (Error, OSError, UnicodeError) as exc:
        raise Error("Patch-only workflow requires its pinned clean Git worktree") from exc


def clean(root, policy):
    identity, revision = _checkout(root)
    if (identity != policy.get("checkout_identity") or revision != policy["base"]
            or git._git(root, "status", "--porcelain", "--untracked-files=all")):
        raise Error("Patch-only workflow requires its pinned clean Git worktree")


def create(root, attempt, paths):
    identity, base = _checkout(root)
    if not base or not paths or any(not PATH.fullmatch(p) for p in paths):
        raise Error("Patch output requires exact regular paths and a committed Git base")
    for path in paths:
        entry = git._git(root, "ls-tree", "-z", base, "--", path)
        if not (entry.startswith(b"100644 blob ") and entry.endswith(b"\t" + path.encode() + b"\0")
                and entry.count(b"\0") == 1):
            raise Error("Patch output must name existing non-executable files at the pinned base")
    policy = {"base": base, "checkout_identity": identity, "output_files": paths, "attempt": identifier(attempt),
              "nonce": secrets.token_hex(16)}
    clean(root, policy)
    return policy


def patch_paths(patch):
    if (not isinstance(patch, str) or not patch.endswith("\n")
            or "\x00" in patch or "\r" in patch):
        raise Error("Supply an LF-terminated unified Git patch")
    try:
        size = len(patch.encode())
    except UnicodeError as exc:
        raise Error("Patch must be UTF-8") from exc
    if size > 16384:
        raise Error("Patch exceeds 16 KiB")
    lines, paths, i = patch[:-1].split("\n"), [], 0
    while i < len(lines):
        parts = lines[i].split(" ")
        if len(parts) != 4 or parts[:2] != ["diff", "--git"] or not parts[2].startswith("a/"):
            raise Error("Expected a Git diff header")
        path = parts[2][2:]
        if not PATH.fullmatch(path) or parts[3] != "b/" + path or path in paths:
            raise Error("Unsupported or repeated patch path")
        paths.append(path)
        i += 1
        if i < len(lines) and INDEX.fullmatch(lines[i]):
            i += 1
        if lines[i:i+2] != ["--- a/" + path, "+++ b/" + path]:
            raise Error("Only in-place text edits are supported")
        i += 2
        hunks = 0
        while i < len(lines) and (match := HUNK.fullmatch(lines[i])):
            hunks += 1
            old, new = (int(match.group(n) or "1") for n in (2, 4))
            i += 1
            changed = False
            while old or new:
                if i == len(lines) or not lines[i] or lines[i][0] not in " +-":
                    raise Error("Malformed patch hunk")
                marker = lines[i][0]
                old -= marker != "+"
                new -= marker != "-"
                changed |= marker != " "
                if min(old, new) < 0:
                    raise Error("Malformed patch hunk count")
                i += 1
                if i < len(lines) and lines[i] == r"\ No newline at end of file":
                    i += 1
            if not changed:
                raise Error("Patch hunk has no changes")
        if not hunks:
            raise Error("Expected an in-place edit in each patch file")
    return sorted(paths)


def context(task, patch):
    contract = task["contract"]
    policy = contract["patch_only"]
    paths = patch_paths(patch)
    if set(paths) - set(policy["output_files"]):
        raise Error("Patch exceeds its output-file scope")
    return {"version": 1, "project": contract["project"], "task": task["id"],
            "base": policy["base"], "checkout_identity": policy.get("checkout_identity"),
            "nonce": policy["nonce"], "attempt": policy["attempt"],
            "sequence": task["attempt"] + 1, "plan_sha256": digest(task["plan"]),
            "patch_sha256": hashlib.sha256(patch.encode()).hexdigest(), "paths": paths,
            "output_files": sorted(policy["output_files"]),
            "criteria": sorted(task["criteria"])}


def accept(task, evidence):
    expected = context(task, evidence.get("patch"))
    receipt, signature = evidence.get("patch_receipt"), evidence.get("patch_signature")
    fields = {"grader", "grade_sha256", "reviewer", "review_sha256", "replay_passed"}
    if not isinstance(receipt, dict) or set(receipt) != set(expected) | fields:
        raise Error("Supply a complete signed patch replay and review receipt")
    if any(type(receipt[k]) is not type(v) or receipt[k] != v for k, v in expected.items()):
        raise Error("Patch receipt does not match the task, attempt, base, plan or diff")
    grader, reviewer = identifier(receipt["grader"]), identifier(receipt["reviewer"])
    if grader == reviewer or receipt["replay_passed"] is not True:
        raise Error("Require successful independent replay and separate human review")
    for key in ("grade_sha256", "review_sha256"):
        if not isinstance(receipt[key], str) or not HEX.fullmatch(receipt[key]):
            raise Error("Supply exact independent evidence digests")
    if receipt["grade_sha256"] == receipt["review_sha256"]:
        raise Error("Require separate grade and review artifacts")
    secret = os.environ.get(KEY_ENV, "")
    if not HEX.fullmatch(secret):
        raise Error("A trusted controller signing key is required")
    wire = json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    signed = hmac.new(bytes.fromhex(secret), b"aek:patch-receipt:v1\0" + wire, "sha256").hexdigest()
    if not isinstance(signature, str) or not HEX.fullmatch(signature) or not hmac.compare_digest(signed, signature):
        raise Error("Patch receipt signature did not authenticate")
    return receipt


def evidence_for(contract, module):
    if not contract or not contract.get("patch_only"):
        return None
    if module == "implementation":
        return contract.get("submission", {}).get("patch_receipt")
    if module == "verification":
        return next((row.get("patch_receipt") for row in contract["completed"]
                     if row["module"] == "implementation"), None)
    return None
