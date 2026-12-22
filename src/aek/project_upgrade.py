"""Ownership inventory, approved adapter changes and project-local recovery."""

from __future__ import annotations

import base64
import re
from importlib.metadata import PackageNotFoundError, version
from pathlib import PurePosixPath

from aek import environment_registry as env
from aek import installation
from aek.core import CONFIG, LOCAL, Error, Store, get, now, project_path, put, records, settings
from aek.intelligence_source import digest as hash_bytes
from aek.user_config import approval, environment
from aek.workspace import digest

MANIFEST = "framework-manifest"
OPERATIONS = "framework-operation"
SCHEMA = 1
MAX_FILE = 128_000
MAX_HISTORY = 12


def release():
    try:
        return version("ai-engineering-agent-kit")
    except PackageNotFoundError:
        return "source-checkout"


def framework():
    assets = {path: hash_bytes(text.encode()) for path, text in installation.adapter_files(
        {"profile": "general", "providers": ["codex", "claude"], "notion_mcp": True},
    ).items()}
    from aek.core import PROFILES

    for profile in PROFILES:
        extra = installation.adapter_files({"profile": profile, "providers": ["codex"], "notion_mcp": False})
        assets.update({f"profile/{profile}/{path}": hash_bytes(text.encode()) for path, text in extra.items()
                       if path == ".aek/PROFILE.md" or path not in assets})
    return {"version": release(), "templates": digest(assets), "project_schemas": [1], "user_schemas": [1],
            "manifest_schema": SCHEMA, "python": ">=3.11"}


def manifest(conn):
    value = get(conn, MANIFEST, "current") or {"schema": SCHEMA, "files": {}, "last": None}
    if type(value.get("schema")) is not int or value["schema"] != SCHEMA:
        raise Error("Unsupported managed-file manifest schema. Use a compatible AEK version")
    return value


def managed_name(name):
    return name in {"AGENTS.md", "CLAUDE.md", f"{LOCAL}/.gitignore", ".aek/PROFILE.md",
                    ".aek/SPECIALISTS.md", ".codex/config.toml", ".mcp.json"} or bool(
        re.fullmatch(r"\.(agents|claude)/skills/aek-[a-z0-9-]+/SKILL\.md", name)
    )


def target(root, name):
    if not managed_name(name):
        raise Error("Path is outside the framework adapter inventory")
    path = project_path(root, name)
    parent = root
    for part in PurePosixPath(name).parts:
        if parent.exists():
            if not parent.is_dir():
                raise Error("An adapter parent is not a directory")
            if any(child.name != part and child.name.casefold() == part.casefold() for child in parent.iterdir()):
                raise Error("Adapter path has a case-folding collision")
        parent /= part
    return path


def bytes_at(root, name):
    path = target(root, name)
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > MAX_FILE:
        raise Error("Expected a bounded regular adapter file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise Error("Expected a bounded regular adapter file")
    return raw


def checksum(raw):
    return hash_bytes(raw) if raw is not None else None


def from_legacy(name, raw):
    if name == "AGENTS.md":
        # Only the exact generated release template, never an appended/custom file.
        return hash_bytes(raw.replace(b"\r\n", b"\n")) == (
            "5ad74c5d9eab45f423c182f853daf0f1910038b339c21c0b5ebd1a35ede673f5"
        )
    if not name.endswith("/SKILL.md"):
        return False
    key = name.split("/")[-2]
    return hash_bytes(raw.replace(b"\r\n", b"\n")) in installation.recognized_skill_hashes(key)


def pending(conn):
    rows = records(conn, OPERATIONS)
    if any(type(row.get("schema")) is not int or row["schema"] != SCHEMA for row in rows):
        raise Error("Unsupported framework operation journal schema. Use a compatible AEK version")
    outstanding = [row for row in rows if row["state"] == "pending"]
    if len(outstanding) > 1:
        raise Error("Multiple upgrade journals require manual review")
    return outstanding[0] if outstanding else None


def inventory(root, cfg, conn):
    known = manifest(conn)["files"]
    templates = installation.adapter_files(cfg["project"])
    from aek.skill_registry import INSTALL

    external = {f"{row['target']}/{child}": row["provider"] for row in records(conn, INSTALL)
                for child in row["files"] if row["state"] == "installed"}
    result = []
    optional = {"CLAUDE.md", ".codex/config.toml", ".mcp.json"}
    for name in sorted(set(templates) | set(known) | set(external) | optional):
        if name in external:
            result.append({"path": name, "state": "externally-managed", "provider": external[name]})
            continue
        desired = templates[name].encode() if name in templates else None
        prior = known.get(name)
        detail = {"path": name, "desired_hash": checksum(desired), "managed": prior,
                  "provider": "codex" if name.startswith((".agents/", ".codex/")) else
                  "claude" if name.startswith(".claude/") or name in {"CLAUDE.md", ".mcp.json"} else None}
        try:
            raw = bytes_at(root, name)
        except (Error, OSError) as exc:
            result.append(detail | {"state": "conflict", "observed_hash": None, "reason": str(exc)
                                    if isinstance(exc, Error) else "Adapter could not be read"})
            continue
        observed = checksum(raw)
        if raw is None:
            if desired is None and prior is None:
                continue
            state = "missing"
        elif prior:
            state = "modified" if observed != prior["hash"] else "obsolete" if desired is None else (
                "unchanged" if raw.replace(b"\r\n", b"\n") == desired else "outdated"
            )
        elif raw.replace(b"\r\n", b"\n") == desired:
            state = "legacy-exact"
        elif desired is not None and from_legacy(name, raw):
            state = "legacy-outdated"
        else:
            state = "user-owned"
        result.append(detail | {"state": state, "observed_hash": observed})
    result.append({"path": CONFIG, "state": "user-owned", "provider": None})
    return result


def context(root, cfg, conn):
    return {"root": str(root), "project": cfg["project"]["id"],
            "config_hash": hash_bytes(project_path(root, CONFIG).read_bytes()), "environment": environment(),
            "settings_digest": digest(cfg),
            "previous": manifest(conn)["last"]}


def _record(asset_hash, template_hash, operation):
    return {"hash": asset_hash, "template": template_hash, "version": release(), "operation": operation}


def record_install(root, conn, outcomes, paths):
    state = manifest(conn)
    changed = False
    for name, text in paths.items():
        if not managed_name(name) or outcomes[name] != "created":
            continue
        wanted = hash_bytes(text.encode())
        if checksum(bytes_at(root, name)) != wanted:
            raise Error("Generated adapter changed during installation")
        state["files"][name] = _record(wanted, wanted, "init")
        changed = True
    if changed:
        put(conn, MANIFEST, "current", state, replace=True)


def upgrade_plan(root, cfg, conn):
    items = inventory(root, cfg, conn)
    changes, adopts = {}, {}
    for row in items:
        if row["state"] == "legacy-exact":
            adopts[row["path"]] = row["observed_hash"]
        elif row.get("desired_hash") and row["state"] in {"missing", "legacy-outdated", "outdated"}:
            changes[row["path"]] = {"before": row["observed_hash"], "after": row["desired_hash"]}
    return context(root, cfg, conn) | {
        "action": "upgrade", "framework": framework(), "changes": changes, "adopt": adopts, "inventory": items,
    }


def rollback_plan(root, cfg, conn, operation):
    if not re.fullmatch(r"[0-9a-f]{64}", operation):
        raise Error("Use an upgrade ID from upgrade history")
    prior = get(conn, OPERATIONS, operation)
    if not prior or prior["state"] != "applied" or prior["plan"]["action"] != "upgrade":
        raise Error("Select a completed upgrade from upgrade history")
    if manifest(conn)["last"] != operation:
        raise Error("Rollback applies to the latest completed upgrade")
    changes = {name: {"before": states["after"], "after": states["before"]}
               for name, states in prior["plan"]["changes"].items()}
    blockers = []
    # Verify adopted assets too, as rollback returns them to unowned status.
    for name, before in (prior["plan"]["adopt"] | {name: row["before"] for name, row in changes.items()}).items():
        try:
            if checksum(bytes_at(root, name)) != before:
                blockers.append(name)
        except (Error, OSError):
            blockers.append(name)
    return context(root, cfg, conn) | {"action": "rollback", "of": operation, "framework": framework(),
                                       "changes": changes, "adopt": {}, "blocked": blockers}


def encode(raw):
    return base64.b64encode(raw).decode("ascii") if raw is not None else None


def decode(text):
    return base64.b64decode(text, validate=True) if text is not None else None


def _prepare(root, cfg, conn, plan, approved):
    changes = {}
    canon = installation.adapter_files(cfg["project"])
    prior = get(conn, OPERATIONS, plan["of"]) if plan["action"] == "rollback" else None
    before = manifest(conn)
    target_manifest = prior["before_manifest"] if prior else {
        "schema": SCHEMA, "files": before["files"].copy(), "last": None,
    }
    for name, change in plan["changes"].items():
        raw = bytes_at(root, name)
        replacement = decode(prior["bytes"][name]["before"]) if prior else canon[name].encode()
        if (checksum(raw), checksum(replacement)) != (change["before"], change["after"]):
            raise Error(f"Adapter changed since preview: {name}")
        changes[name] = {"before": encode(raw), "after": encode(replacement)}
        if not prior:
            target_manifest["files"][name] = _record(change["after"], change["after"], approved)
    for name, observed in plan["adopt"].items():
        if checksum(bytes_at(root, name)) != observed:
            raise Error(f"Legacy adapter changed since preview: {name}")
        target_manifest["files"][name] = _record(observed, hash_bytes(canon[name].encode()), approved)
    target_manifest = target_manifest | {"last": approved}
    row = {"id": approved, "schema": SCHEMA, "state": "pending", "plan": plan, "bytes": changes,
           "before_manifest": before, "target_manifest": target_manifest, "started_at": now()}
    put(conn, OPERATIONS, approved, row)
    return row


def _apply(root, conn, row):
    plan = row["plan"]
    if digest(plan) != row["id"] or context(root, settings(root), conn) != {
        key: plan[key] for key in ("root", "project", "config_hash", "settings_digest", "environment", "previous")
    } or manifest(conn) != row["before_manifest"]:
        raise Error("Project identity, settings or inventory changed during this operation")
    observed = {}
    for name, change in plan["changes"].items():
        raw = bytes_at(root, name)
        observed[name] = checksum(raw)
        for key in ("before", "after"):
            if checksum(decode(row["bytes"][name][key])) != change[key]:
                raise Error("Upgrade journal bytes do not match the approved hashes")
        if observed[name] not in (change["before"], change["after"]):
            raise Error(f"Adapter changed since approval: {name}. Review the interrupted operation")
    for name, expected in plan["adopt"].items():
        if checksum(bytes_at(root, name)) != expected:
            raise Error(f"Legacy adapter changed since approval: {name}")
    for name, change in plan["changes"].items():
        if observed[name] != change["after"]:
            _publish(root, name, change, decode(row["bytes"][name]["after"]))
    for name, change in plan["changes"].items():
        if checksum(bytes_at(root, name)) != change["after"]:
            raise Error(f"Adapter failed post-apply verification: {name}")
    put(conn, MANIFEST, "current", row["target_manifest"], replace=True)
    row = row | {"state": "applied", "completed_at": now()}
    put(conn, OPERATIONS, row["id"], row, replace=True)
    conn.execute("DELETE FROM records WHERE kind=? AND id NOT IN (SELECT id FROM records WHERE kind=? "
                 "ORDER BY json_extract(data, '$.completed_at') DESC LIMIT ?)", (OPERATIONS, OPERATIONS, MAX_HISTORY))
    return summary(row)


def _publish(root, name, change, replacement):
    def recheck():
        if checksum(bytes_at(root, name)) != change["before"]:
            raise Error(f"Adapter changed before publication: {name}")
    path = target(root, name)
    if replacement is None:
        recheck()
        path.unlink()
    else:
        installation.publish_bytes(path, replacement, replace=change["before"] is not None, verify=recheck)


def summary(row):
    plan = row["plan"]
    return {key: row[key] for key in ("id", "state", "started_at", "completed_at") if key in row} | {
        "action": plan["action"], "changed": list(plan["changes"]), "adopted": list(plan["adopt"]),
        "target_version": plan["framework"]["version"], "rollback_of": plan.get("of"),
    }


def checkout(root):
    root = env.safe_path(root.absolute())
    if env.active_kind() == "wsl" and env.storage(root, "wsl") != "native":
        raise Error("Use a native Linux checkout for WSL upgrades")
    return root


def run(root, action, approved=None, operation=None):
    root = checkout(root)
    cfg = settings(root)
    installation.git_info(root)
    store = Store(root)
    if action == "history":
        with store.transaction(write=False) as conn:
            pending(conn)
            manifest(conn)
            return [summary(row) for row in sorted(records(conn, OPERATIONS),
                                                   key=lambda row: row["started_at"], reverse=True)]
    with store.transaction(write=approved is not None) as conn:
        outstanding = pending(conn)
        if outstanding:
            if outstanding["plan"]["action"] != action or outstanding["plan"].get("of") != operation:
                raise Error("Finish the interrupted framework operation first. See upgrade history")
            approval(outstanding["plan"], approved)
            if approved is None:
                return outstanding["plan"] | {"digest": outstanding["id"], "state": "pending"}
        else:
            prior = get(conn, OPERATIONS, approved) if approved else None
            recorded = prior and prior["state"] == "applied" and manifest(conn)["last"] == approved
            if recorded and prior["plan"]["action"] == action and prior["plan"].get("of") == operation:
                if all(checksum(bytes_at(root, name)) == result["after"]
                       for name, result in prior["plan"]["changes"].items()) and all(
                    checksum(bytes_at(root, name)) == value for name, value in prior["plan"]["adopt"].items()):
                    return summary(prior) | {"already_applied": True}
                raise Error("Previously installed outputs have changed. Review a fresh preview")
            plan = upgrade_plan(root, cfg, conn) if action == "upgrade" else rollback_plan(root, cfg, conn, operation)
            digest_value = approval(plan, approved)
            if approved is None:
                return plan | {"digest": digest_value, "state": "preview"}
            if plan.get("blocked"):
                raise Error("Rollback refused. Changed or inaccessible adapters: " + ", ".join(plan["blocked"]))
            if not plan["changes"] and not plan["adopt"] and action == "upgrade":
                return {"state": "unchanged", "changed": [], "adopted": []}
            _prepare(root, cfg, conn, plan, approved)
    # The committed journal survives a process exit or an error after any file publication.
    with store.transaction() as conn:
        row = get(conn, OPERATIONS, approved)
        if row and row["state"] == "applied" and manifest(conn)["last"] == approved:
            return summary(row) | {"already_applied": True}
        if not row or row["state"] != "pending":
            raise Error("Framework operation changed concurrently. Review upgrade history")
        try:
            return _apply(root, conn, row)
        except OSError as exc:
            raise Error(f"Upgrade interrupted ({type(exc).__name__}). Retry the same approved operation") from None
