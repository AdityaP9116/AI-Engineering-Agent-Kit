"""Read-only Stage 2 pilot for handoffs from normal modular AEK workflows."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

KIND = "aek-normal-handoff-1"
DIGEST = r"[0-9a-f]{64}"
COMMIT = r"[0-9a-f]{40}"
KEY = r"[a-z0-9][a-z0-9_-]{0,63}"
NOTE_LIMIT = 8192


class Refused(ValueError):
    """The vault note is stale or the live AEK evidence is incomplete."""


def binding(result, task):
    """Project only evidence identifiers from the live, operator-selected CLI."""
    r = result["repository"]
    a = result["approval"]
    h = result["handoff"]
    c = h["continuity"]
    v = result["verification"]
    if (
        result["task"] != task or h["task_id"] != task
        or result["project"] != c["project"]
        or result["stage"] not in {"COMPLETE", "MODULE_COMPLETE"}
        or result["handoff_state"] != "captured" or result["checks_to_resolve"] != []
        or r["state"] != "observed" or r["since_handoff"] != "matches-observation"
        or {k: value for k, value in r.items() if k != "since_handoff"} != c["repository"]
        or (result.get("module") == "documentation"
            and result.get("reviewed_documentation_snapshot") != c["repository"])
        or a["state"] != "applicable" or a["source"] != "openspec"
        or not isinstance(result["plan"], dict)
        or result["plan"].get("fingerprint") != a["fingerprint"]
        or v["state"] != "passed"
        or type(c["attempt"]) is not int or c["attempt"] < 1
        or not isinstance(result["next_action"], str)
        or not result["next_action"].strip()
    ):
        raise Refused("missing, stale, or inapplicable AEK evidence")
    fields = {
        "schema": KIND, "project": result["project"], "task": task,
        "handoff": h["id"], "attempt": str(c["attempt"]), "revision": r["revision"],
        "checkout": r["checkout_identity"], "snapshot": r["fingerprint"],
        "approval": a["fingerprint"], "review": c["accepted_review"],
        "verification": hashlib.sha256(
            json.dumps(v, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }
    for k, value in fields.items():
        if k in {"project", "task", "handoff"}:
            pattern = KEY
        elif k == "revision":
            pattern = COMMIT
        elif k == "schema":
            pattern = KIND
        elif k == "attempt":
            pattern = r"[1-9][0-9]*"
        else:
            pattern = DIGEST
        if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
            raise Refused(f"invalid live binding: {k}")
    return fields


def parse_note(data):
    if len(data) > NOTE_LIMIT:
        raise Refused("vault note exceeds limit")
    lines = data.decode("utf-8").splitlines()
    if not lines or lines[0] != "---":
        raise Refused("missing vault metadata")
    fields = {}
    for line in lines[1:]:
        if line == "---":
            return fields
        name, sep, value = line.partition(": ")
        if not sep or name in fields or len(fields) >= 11:
            raise Refused("invalid or duplicate vault metadata")
        fields[name] = value
    raise Refused("unterminated vault metadata")


def run(argv, cwd):
    return subprocess.run(
        argv, cwd=cwd, check=True, capture_output=True, timeout=20,
    ).stdout


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("vault", "commit", "aek", "checkout", "task"):
        p.add_argument(name)
    p.add_argument("--emit-metadata", action="store_true")
    args = p.parse_args(argv)
    try:
        if re.fullmatch(COMMIT, args.commit) is None or re.fullmatch(KEY, args.task) is None:
            raise Refused("use a pinned Git commit and a simple task ID")
        executable = Path(args.aek)
        if not executable.is_absolute():
            raise Refused("AEK executable must be an operator-selected absolute path")
        if run(["git", "ls-files", "--others", "--exclude-standard", "-z"], args.checkout):
            raise Refused("fixture contains nonignored untracked files; their bytes are not bound")
        result = json.loads(run([str(executable), "workflow", "context", args.task, "--resume"], args.checkout))
        expected = binding(result, args.task)
        if args.emit_metadata:
            print("---")
            for key, value in expected.items():
                print(f"{key}: {value}")
            print("---")
            return 0
        if run(["git", "cat-file", "-t", args.commit], args.vault).strip() != b"commit":
            raise Refused("vault reference does not identify a commit")
        ref = f"{args.commit}:handoffs/{args.task}.md"
        if int(run(["git", "cat-file", "-s", ref], args.vault)) > NOTE_LIMIT:
            raise Refused("vault note exceeds limit")
        actual = parse_note(run(["git", "cat-file", "blob", ref], args.vault))
        if actual != expected:
            changed = sorted(k for k in expected if expected[k] != actual.get(k))
            raise Refused(f"vault binding mismatch: {', '.join(changed) or 'unexpected fields'}")
        print(json.dumps({"status": "current-handoff", "identity": expected, "next_action": result["next_action"]}))
        return 0
    except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, Refused) else "incomplete or unreadable live evidence"
        print(json.dumps({"status": "refused", "reason": reason}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
