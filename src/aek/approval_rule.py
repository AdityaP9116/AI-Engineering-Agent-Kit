"""Have Claude Code ask the owner before an agent approves a test or a plan.

The rule goes into the project's shared Claude Code settings. It is a safeguard, not a lock:
Claude Code matches the text of a command, so one written differently is not caught.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path

from aek.core import Error, project_path
from aek.intelligence_source import digest

SETTINGS = ".claude/settings.json"
RULES = tuple(f"{shell}(* {command}*)" for command in ("check set *--approve", "workflow approve *--approve",
                                                        "merge *--approve", "merge *--override",
                                                        "merge protect *--off", "merge protect *--restart", "core.hooksPath")
              for shell in ("Bash", "PowerShell"))
MAX_FILE = 1_000_000


def _object(pairs):
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("repeated key")
    return dict(pairs)


def _constant(name):
    raise ValueError(f"{name} is not JSON")


def _number(text):
    value = float(text)
    if Decimal(repr(value)) != Decimal(text):
        raise ValueError("a number would change")
    return value


def _read(root: Path, *, follow: bool = False) -> bytes | None:
    path = root / SETTINGS if follow else project_path(root, SETTINGS)
    if path.parent.exists() and not path.parent.is_dir():
        raise ValueError("parent is not a folder")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > MAX_FILE:
        raise ValueError("not a regular settings file")
    return path.read_bytes()


def _present(data) -> bool:
    permissions = data.get("permissions") if isinstance(data, dict) else None
    ask = permissions.get("ask") if isinstance(permissions, dict) else None
    return isinstance(ask, list) and all(rule in ask for rule in RULES)


def _merge(raw: bytes | None) -> bytes:
    """Return the settings with the rules in them, and the same bytes when nothing is missing."""
    text = raw.decode("utf-8-sig") if raw is not None else "{}"
    if raw is not None and _present(json.loads(text, parse_constant=_constant)):
        return raw
    # Writing the file again needs a stricter reading: nothing may be dropped or rounded.
    data = json.loads(text, object_pairs_hook=_object, parse_constant=_constant, parse_float=_number)
    permissions = data.setdefault("permissions", {}) if isinstance(data, dict) else None
    ask = permissions.setdefault("ask", []) if isinstance(permissions, dict) else None
    if not isinstance(ask, list):
        raise json.JSONDecodeError("Unexpected settings layout", text, 0)
    ask.extend(rule for rule in RULES if rule not in ask)
    indent = re.search(r"\n([ \t]+)\"", text)
    result = json.dumps(data, indent=indent[1] if indent else 2, ensure_ascii=False) + "\n"
    bom = raw is not None and raw.startswith(b"\xef\xbb\xbf")
    return result.replace("\n", "\r\n" if "\r\n" in text else "\n").encode("utf-8-sig" if bom else "utf-8")


def plan(root: Path, project: dict) -> dict | None:
    """Work out the change without making it. A project without Claude Code gets none."""
    if "claude" not in project["providers"]:
        return None
    try:
        try:
            raw = _read(root)
            wanted = _merge(raw)
        except Error:  # a link: Claude Code follows it, AEK only looks and never writes through it
            raw = _read(root, follow=True)
            wanted = _merge(raw)
            if raw is None or raw != wanted:
                raise ValueError("linked settings") from None
    except (ValueError, ArithmeticError, OSError, RecursionError):
        return {"state": "conflict", "before": None, "after": None, "content": _merge(None)}
    state = "create" if raw is None else "unchanged" if raw == wanted else "update"
    return {"state": state, "before": digest(raw) if raw is not None else None, "after": digest(wanted),
            "content": wanted}


def refuse_conflict(change: dict | None) -> None:
    if change and change["state"] == "conflict":
        raise Error(f"AEK can't safely change {SETTINGS}, so nothing was installed. Correct the file and retry, or add "
                    f"these to its permissions.ask list: {', '.join(RULES)}")


def apply(root: Path, change: dict) -> str:
    from aek.installation import publish_bytes

    if change["state"] == "unchanged":
        return "unchanged"

    def observed():
        try:
            raw = _read(root)
        except (ValueError, OSError):
            return "unreadable"
        return digest(raw) if raw is not None else None

    def recheck():
        if observed() != change["before"]:
            raise Error(f"{SETTINGS} changed during installation. Preview again")

    try:
        publish_bytes(project_path(root, SETTINGS), change["content"], replace=change["before"] is not None,
                      verify=recheck)
    except (Error, FileExistsError):
        if observed() == change["after"]:
            return "unchanged"  # another setup of this project wrote the same rules first
        raise Error(f"{SETTINGS} changed during installation. Preview again") from None
    return "created" if change["state"] == "create" else "updated"


def installed(root: Path, project: dict) -> bool | None:
    change = plan(root, project)
    return change and change["state"] == "unchanged"
