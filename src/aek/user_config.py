"""OS-local management preferences and metadata."""

from __future__ import annotations

import json
import os
import platform
import tempfile
import tomllib
from contextlib import contextmanager
from pathlib import Path

from aek import environment_registry as env
from aek.core import MODES, PROFILES, Error, Store, get, now, project_path, put, require_public_text
from aek.workspace import digest

CONFIG = "config.toml"
DATABASE = "registry.sqlite3"
SCHEMA = 1
FIELDS = ("profile", "mode", "providers", "snapshot", "focused")
BUILTINS = {"profile": "general", "mode": "balanced", "providers": ["codex", "claude"]}
META = "management-meta"


def environment():
    kind = env.active_kind()
    distribution = os.getenv("WSL_DISTRO_NAME") if kind == "wsl" else None
    if distribution:
        if not env.WSL_DISTRO.fullmatch(distribution):
            raise Error("Invalid WSL distribution identifier")
        require_public_text(distribution, "WSL distribution")
    return {"os": platform.system().casefold(), "kind": kind, "distribution": distribution}


def home():
    if (override := os.getenv("AEK_HOME")) is not None:
        selected = Path(override)
    elif os.name == "nt":
        selected = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData/Local") / "AEK"
    else:
        selected = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state") / "aek"
    path = env.safe_path(selected)
    require_public_text(str(path), "AEK home path")
    for parent in (path, *path.parents):
        if os.path.lexists(parent / ".git"):
            raise Error("AEK home must be outside Git checkouts")
        if os.path.lexists(parent / ".aek/project.toml"):
            raise Error("AEK home must be outside AEK projects")
    if env.active_kind() == "wsl" and env.storage(path, "wsl") != "native":
        raise Error("Use a native Linux AEK home for WSL")
    if path.exists() and not path.is_dir():
        raise Error("AEK home must be a directory")
    if os.name == "posix" and path.exists():
        info = path.stat()
        if info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise Error("AEK home must be owned by the current user and protected from other writers")
    return path


def validate(data):
    if not isinstance(data, dict) or set(data) != {"schema", "defaults"}:
        raise Error("User configuration requires schema and defaults")
    if type(data["schema"]) is not int or data["schema"] != SCHEMA:
        raise Error("Unsupported user configuration schema. Use a compatible AEK version")
    values = data["defaults"]
    if not isinstance(values, dict) or set(values) - set(FIELDS):
        raise Error("Unknown user preferences. Use documented non-security defaults")
    require_public_text(values, "User preferences")
    for key, choices in (("profile", PROFILES), ("mode", MODES)):
        if key in values and (not isinstance(values[key], str) or values[key] not in choices):
            raise Error(f"Unknown default {key}")
    if "providers" in values:
        providers = values["providers"]
        if (not isinstance(providers, list) or not providers or
            any(provider not in ("codex", "claude") for provider in providers) or
            len(set(providers)) != len(providers)):
            raise Error("Select Codex, Claude or both")
    for key in ("snapshot", "focused"):
        if key in values and (type(values[key]) is not int or not 100 <= values[key] <= 100_000):
            raise Error(f"{key} budget must be between 100 and 100000")
    return values


def read(home_dir):
    path = project_path(home_dir, CONFIG)
    if not path.exists():
        return {}, None
    if not path.is_file() or path.stat().st_size > 65_536:
        raise Error("User configuration must be a bounded TOML file")
    data = path.read_bytes()
    try:
        config = tomllib.loads(data.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise Error("Invalid user configuration TOML") from None
    from aek.intelligence_source import digest as hash_bytes

    return validate(config), hash_bytes(data)


@contextmanager
def transaction(home_dir, *, write=False):
    read(home_dir)
    db = project_path(home_dir, DATABASE)
    if not db.exists() and not write:
        yield None
        return
    if write:
        home_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            db.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
    identity = {"schema": SCHEMA, "home": os.path.normcase(str(home_dir)), "environment": environment()}
    with Store(home_dir, location=DATABASE, create=write).transaction(write=write) as conn:
        current = get(conn, META, "current")
        if current is None and write:
            put(conn, META, "current", identity)
        elif current != identity:
            raise Error("Central registry belongs to another home, environment or schema")
        yield conn


def approval(plan, supplied):
    token = digest(plan)
    if supplied is not None and supplied != token:
        raise Error("Approval differs from the current preview. Review a fresh preview")
    return token


def receipt(conn, kind, approved, result=None):
    stamp = now()
    put(conn, "management-receipt", stamp, {"at": stamp, "operation": kind, "digest": approved,
                                            "result": result})
    conn.execute("DELETE FROM records WHERE kind='management-receipt' AND id NOT IN "
                 "(SELECT id FROM records WHERE kind='management-receipt' ORDER BY id DESC LIMIT 64)")


def preferences(home_dir, changes, clears, imported, approved):
    if not approved:
        return preference_plan(home_dir, changes, clears, imported, approved)
    # Validate before creating a home for a stale or unsupported request.
    preference_plan(home_dir, changes, clears, imported, approved)
    with transaction(home_dir, write=True) as conn:
        plan = preference_plan(home_dir, changes, clears, imported, approved)
        content = f"schema = {SCHEMA}\n\n[defaults]\n" + "".join(
            f"{key} = {json.dumps(value)}\n" for key, value in sorted(plan["after"].items())
        )
        target = project_path(home_dir, CONFIG)
        with tempfile.NamedTemporaryFile(dir=home_dir, delete=False) as handle:
            stage = Path(handle.name)
            try:
                handle.write(content.encode())
                handle.flush()
                os.fsync(handle.fileno())
                handle.close()
                os.replace(stage, target)
            finally:
                stage.unlink(missing_ok=True)
        receipt(conn, "configure", approved)
    return plan | {"applied": True}


def preference_plan(home_dir, changes, clears, imported, approved):
    before, fingerprint = read(home_dir)
    after = dict(imported if imported is not None else before) | changes
    for key in clears:
        after.pop(key, None)
    validate({"schema": SCHEMA, "defaults": after})
    plan = {"operation": "configure", "home": str(home_dir), "before": before, "before_hash": fingerprint,
            "after": after}
    return plan | {"digest": approval(plan, approved), "applied": False}


def effective(prefs, explicit, cfg=None):
    """Existing schema 1 projects use their stored values and built-in mode budgets."""
    result = {}
    for key, default in BUILTINS.items():
        if explicit.get(key) is not None:
            value, origin = explicit[key], "cli"
        elif cfg:
            value, origin = cfg["project"][key], "project"
        elif key in prefs:
            value, origin = prefs[key], "user"
        else:
            value, origin = default, "built-in"
        result[key] = {"value": value, "source": origin}
    for key in ("snapshot", "focused"):
        if explicit.get(key) is not None:
            value, origin = explicit[key], "cli"
        elif cfg and key in cfg.get("context", {}):
            value, origin = cfg["context"][key], "project"
        elif not cfg and key in prefs:
            value, origin = prefs[key], "user"
        else:
            value, origin = MODES[result["mode"]["value"]][key], "mode-default"
        result[key] = {"value": value, "source": origin}
    result["notion_mcp"] = {"value": cfg["project"]["notion_mcp"] if cfg else False,
                            "source": "project" if cfg else "built-in"}
    return result
