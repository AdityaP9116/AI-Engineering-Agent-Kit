"""Project paths, validated settings, and transactional local state."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import stat
import tomllib
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler


class Error(ValueError):
    """An actionable CLI error."""


class NoRedirect(HTTPRedirectHandler):
    """Keep authenticated requests within their configured endpoint."""

    def redirect_request(self, *args, **kwargs):
        return None


CONFIG = ".aek/project.toml"
LOCAL = ".aek/local"
MODES = {
    "economy": {"snapshot": 350, "focused": 1000, "specialists": 0},
    "balanced": {"snapshot": 500, "focused": 1600, "specialists": 1},
    "deep-research": {"snapshot": 600, "focused": 2000, "specialists": 2},
}
PROFILES = {
    "general": (),
    "ai-kernels": ("benchmark-kernel", "numerical-correctness"),
    "ml-research": ("ml-experiment", "numerical-correctness"),
    "robotics": ("robotics-validation",),
    "hardware-eda": ("rtl-verification",),
    "devops": ("infrastructure-review",),
    "full-stack": (),
}
SECRET = re.compile(
    r"(?i)(?:\b(?:sk-[a-z0-9_-]{8,}|ntn_[a-z0-9_-]{8,}|gh[pousr]_[a-z0-9_]{8,}"
    r"|github_pat_[a-z0-9_]{8,}|ctx7sk[a-z0-9_-]{8,}|AKIA[A-Z0-9]{16})\b"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/-]{8,}=*"
    r"|[a-z][a-z0-9+.-]*://[^/\s@]+:[^/\s@]+@"
    r"|(?:[\"']?(?:api[_-]?key|password|secret|(?:access[_-]?)?token)[\"']?)"
    r"\s*[:=]\s*['\"]?[^\s,;\"']+)"
)


PEM = re.compile(r"-----BEGIN ([A-Z ]*PRIVATE KEY)-----[\s\S]*?(?:-----END \1-----|\Z)")
WINDOWS_DEVICES = {"con", "prn", "aux", "nul", *(f"{kind}{i}" for kind in ("com", "lpt") for i in range(1, 10))}


def redact(text: str) -> str:
    return SECRET.sub("[REDACTED]", PEM.sub("[REDACTED PRIVATE KEY]", text))


def require_public_text(value, label: str) -> None:
    if SECRET.search(json.dumps(value, ensure_ascii=False)):
        raise Error(f"{label} contains a potential credential")
    if isinstance(value, str) and SECRET.search(value):
        raise Error(f"{label} contains a potential credential")
    if isinstance(value, dict):
        for item in value.values():
            require_public_text(item, label)
    elif isinstance(value, list):
        for item in value:
            require_public_text(item, label)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def identifier(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", value):
        raise Error("Use a lowercase identifier of up to 64 characters with letters, digits or hyphens")
    return value


def project_path(root: Path, relative: str) -> Path:
    """Reject escapes and link/reparse components, including dangling symlinks."""
    parts = PurePosixPath(relative).parts
    if (
        not parts or relative.startswith("/") or "\\" in relative or ":" in relative
        or any(
            part in {"", ".", ".."} or part.endswith((".", " "))
            or part.split(".", 1)[0].casefold() in WINDOWS_DEVICES
            or any(ord(char) < 32 for char in part)
            for part in relative.split("/")
        )
    ):
        raise Error("Use a safe project-relative path")
    cursor = root.resolve()
    for part in parts:
        cursor /= part
        try:
            info = cursor.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise Error("AEK paths cannot traverse symlinks or reparse points")
    return cursor


def trusted_command(name: str, root: Path) -> str | None:
    """Resolve a PATH tool without executing a binary supplied by the current project."""
    command = shutil.which(name)
    if command is None:
        return None
    found = Path(command)
    if not found.is_absolute() or found.resolve().is_relative_to(root.resolve()):
        return None
    return str(found)


def web_url(value: str, hosts: set[str] | None = None) -> str:
    if not isinstance(value, str) or any(char.isspace() or ord(char) < 32 for char in value):
        raise Error("Expected an HTTPS URL")
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
        or "\\" in value or (hosts is not None and parsed.netloc.lower() not in hosts)
    ):
        raise Error("Expected an HTTPS URL on the permitted host without credentials")
    return value


def line(value, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise Error(f"{label} must be a nonempty string")
    return value.strip()


def strings(values, label: str) -> list[str]:
    if not isinstance(values, list):
        raise Error(f"{label} must be a list")
    return [line(value, label) for value in values]


def main_with(root: Path, location: str) -> Path | None:
    """The main checkout, when this is a linked worktree of it and only the main checkout has this file."""
    from aek.notes_vault import checkout, main_checkout

    try:
        main = main_checkout(root)
        if (main != checkout(root) and not project_path(root, location).is_file()
                and project_path(main, location).is_file()):
            return main
    except Error:
        pass  # not a Git checkout, or one without its own .git folder
    return None


def missing(root: Path, location: str, otherwise: str) -> str:
    """Say where the project's files are when they are in the main checkout."""
    main = main_with(root, location)
    if main is None:
        return otherwise
    return ("This is a worktree, and AEK's record is in the main checkout. Don't run aek init here. "
            f'Put --root "{main}" right after aek and run the command again')


def settings(root: Path) -> dict:
    try:
        with project_path(root, CONFIG).open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError as exc:
        raise Error(missing(root, CONFIG, "Run aek init in this repository first")) from exc
    except tomllib.TOMLDecodeError as exc:
        raise Error(f"Invalid TOML in {CONFIG}. Correct the project configuration and retry") from exc
    if (set(data) - {"schema", "project", "context", "models", "api", "intelligence", "observability"}
            or type(data.get("schema")) is not int or data["schema"] != 1):
        raise Error("Unsupported project configuration schema or section")
    observability = data.get("observability", {})
    if (not isinstance(observability, dict) or set(observability) - {"task_utilization"}
            or type(observability.get("task_utilization", False)) is not bool):
        raise Error("Set observability.task_utilization to true or false")
    project = data.get("project")
    if not isinstance(project, dict) or set(project) - {"skills"} != {
            "id", "name", "profile", "mode", "providers", "notion_mcp"}:
        raise Error("Invalid [project] keys")
    identifier(project["id"])
    line(project["name"], "Project name")
    if line(project["mode"], "Mode") not in MODES or line(project["profile"], "Profile") not in PROFILES:
        raise Error("Unknown execution mode or engineering profile")
    providers = strings(project["providers"], "Providers")
    if not providers or len(set(providers)) != len(providers) or set(providers) - {"codex", "claude"}:
        raise Error("Configure codex, claude or both providers")
    if type(project["notion_mcp"]) is not bool:
        raise Error("notion_mcp must be true or false")
    from aek.installation import skill_names

    skill_names(strings(project.get("skills", []), "Skills"))
    context = data.get("context", {})
    if not isinstance(context, dict) or set(context) - {"snapshot", "focused"}:
        raise Error("Invalid [context] keys")
    for value in context.values():
        if type(value) is not int or not 100 <= value <= 100_000:
            raise Error("Context token targets must be integers between 100 and 100000")
    from aek.intelligence_source import settings as intelligence_settings
    from aek.model_api import policy
    from aek.routing import registry

    registry(data.get("models", []))
    policy(data.get("api", {}))
    intelligence_settings(data.get("intelligence", {}))
    require_public_text(data, "Configuration")
    return data


class Store:
    def __init__(self, root: Path, *, create: bool = False, location: str = f"{LOCAL}/state.sqlite3"):
        self.path = project_path(root, location)
        if create:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with self.transaction() as conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, data TEXT NOT NULL, "
                    "PRIMARY KEY(kind, id))"
                )
        elif not self.path.is_file():
            raise Error(missing(root, location, "Local state is missing. Run aek init to initialize this checkout"))

    @contextmanager
    def transaction(self, write: bool = True):
        conn = sqlite3.connect(self.path, timeout=10)
        try:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()


def get(conn, kind: str, key: str) -> dict | None:
    row = conn.execute("SELECT data FROM records WHERE kind=? AND id=?", (kind, key)).fetchone()
    return json.loads(row[0]) if row else None


def records(conn, kind: str) -> list[dict]:
    return [
        json.loads(row[0]) for row in
        conn.execute("SELECT data FROM records WHERE kind=? ORDER BY id", (kind,))
    ]


def put(conn, kind: str, key: str, value: dict, *, replace: bool = False) -> dict:
    require_public_text(value, "Record")
    if replace:
        conn.execute(
            "INSERT INTO records VALUES (?, ?, ?) ON CONFLICT(kind, id) DO UPDATE SET data=excluded.data",
            (kind, key, json.dumps(value, ensure_ascii=False)),
        )
    else:
        try:
            conn.execute("INSERT INTO records VALUES (?, ?, ?)", (kind, key, json.dumps(value)))
        except sqlite3.IntegrityError as exc:
            raise Error(f"{kind} record {key} already exists") from exc
    return value


def required(conn, kind: str, key: str) -> dict:
    value = get(conn, kind, key)
    if value is None:
        raise Error(f"Unknown {kind} record {key}")
    return value
