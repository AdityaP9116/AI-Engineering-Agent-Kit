"""Approved checkout references. Project databases remain in their checkout."""

from __future__ import annotations

import os
from pathlib import Path

from aek import environment_registry as env
from aek import installation, project_upgrade, user_config
from aek.core import Error, Store, get, identifier, now, put, records, require_public_text, settings

KIND = "project-checkout"
LIMIT = 256


def observe(path, cfg=None):
    root = env.safe_path(path.absolute())
    require_public_text(str(root), "Checkout path")
    if not root.is_dir():
        raise Error("Selected checkout is unavailable")
    env_kind = env.active_kind()
    storage = env.storage(root, env_kind)
    if env_kind == "wsl" and storage != "native":
        raise Error("Use a native Linux checkout for WSL management")
    cfg = settings(root) if cfg is None else cfg
    git = installation.git_info(root)
    project = cfg["project"]
    repo = env.repository(root, project["id"]) if git["checkout"] else {}
    return {"project_id": project["id"], "name": project["name"], "checkout": str(root),
            "repository": repo.get("identity"), "revision": repo.get("revision"),
            "profile": project["profile"], "mode": project["mode"], "providers": project["providers"],
            "project_schema": cfg["schema"], "cli_version": project_upgrade.release(),
            "storage": storage, "environment": user_config.environment()}


def inspect(path, candidate=None):
    observed = observe(path)
    if candidate is not None and candidate != observed:
        raise Error("Checkout changed since registration preview")
    validation = installation.validate(path)
    with Store(path).transaction(write=False) as conn:
        cfg = settings(path)
        inventory = project_upgrade.inventory(path, cfg, conn)
        outstanding = project_upgrade.pending(conn)
        last = project_upgrade.manifest(conn)["last"]
        history = get(conn, project_upgrade.OPERATIONS, last) if last else None
    counts = {}
    for entry in inventory:
        state = entry["state"]
        counts[state] = counts.get(state, 0) + 1
    return observed | {"validated": validation["valid"], "inventory": counts,
                       "interrupted": outstanding["id"] if outstanding else None,
                       "last_upgrade": project_upgrade.summary(history) if history else None}


def listing(conn):
    return records(conn, KIND) if conn is not None else []


def _get(conn, key):
    return get(conn, KIND, key) if conn is not None else None


def same_path(left, right):
    return os.path.normcase(left).casefold() == os.path.normcase(right).casefold()


def _check(rows, key, candidate):
    for row in rows:
        if row["id"] == key:
            continue
        if same_path(row["checkout"], candidate["checkout"]):
            raise Error("Checkout is already registered under another key")
        if candidate["repository"] and candidate["repository"] == row["repository"]:
            if candidate["project_id"] != row["project_id"]:
                raise Error("Repository identity is already registered under a different project ID")
        elif candidate["project_id"] == row["project_id"]:
            raise Error("Project ID maps to a different or unverified repository identity")


def _plan(conn, home, action, key, path, candidate=None):
    before = _get(conn, key) if key else None
    observed = None
    if action == "register":
        observed = observe(path) if candidate is None else candidate
        key = key or observed["project_id"]
        before = _get(conn, key)
        if before:
            raise Error("Registry key already exists. Use refresh or choose another key")
        if len(listing(conn)) >= LIMIT:
            raise Error("Registry is full. Unregister an unused checkout")
    elif before is None:
        raise Error("Unknown project registration")
    elif action == "move":
        if Path(before["checkout"]).exists():
            raise Error("Recorded checkout still exists. Register a separate checkout instead")
        observed = observe(path)
        if not before["repository"] or observed["repository"] != before["repository"]:
            raise Error("Moved checkout has a different or unverifiable repository identity")
    elif action == "refresh":
        observed = observe(Path(before["checkout"]))
    if observed:
        if before and (before["project_id"], before["repository"]) != (
            observed["project_id"], observed["repository"],
        ):
            raise Error("Project or repository identity changed. Review registration explicitly")
        _check(listing(conn), key, observed)
    return {"operation": action, "home": str(home), "id": key, "before": before, "checkout": observed}


def plan_registration(home, root, cfg):
    with user_config.transaction(home) as conn:
        return _plan(conn, home, "register", None, root, candidate=observe(root, cfg))


def mutate(home, action, key=None, path=None, approved=None):
    if key is not None:
        key = identifier(key)
    with user_config.transaction(home) as conn:
        plan = _plan(conn, home, action, key, path)
    token = user_config.approval(plan, approved)
    if approved is None:
        return plan | {"digest": token, "applied": False}
    with user_config.transaction(home, write=True) as conn:
        current = _plan(conn, home, action, key, path)
        user_config.approval(current, approved)
        key = current["id"]
        previous = current["before"] or {}
        observed = current["checkout"]
        if action == "unregister":
            conn.execute("DELETE FROM records WHERE kind=? AND id=?", (KIND, key))
            result = {"id": key, "status": "unregistered"}
        elif action == "unavailable":
            result = put_record(conn, previous | {"status": "unavailable"})
        else:
            evidence = inspect(Path(observed["checkout"]), observed)
            stamp = now()
            result = put_record(conn, evidence | {
                "id": key, "status": "active", "registered_at": previous.get("registered_at", stamp),
                "observed_at": stamp, "last_validated": stamp if evidence["validated"] else
                previous.get("last_validated"),
            })
        user_config.receipt(conn, action, approved, {"id": key, "status": result["status"]})
    return result | {"applied": True, "digest": token}


def put_record(conn, row):
    return put(conn, KIND, row["id"], row, replace=True)


def status(conn, key, live=False):
    row = _get(conn, identifier(key))
    if row is None:
        raise Error("Unknown project registration")
    response = {"recorded": row}
    if live:
        try:
            evidence = inspect(Path(row["checkout"]))
        except (Error, OSError):
            return response | {"observed": {"state": "unavailable-or-incompatible"}}
        if (row["project_id"], row["repository"]) != (evidence["project_id"], evidence["repository"]):
            return response | {"observed": {"state": "identity-mismatch"}}
        response["observed"] = evidence | {"state": "observed"}
    return response


def work_status(root, project, limit=12):
    """Summarize one verified checkout using references and recorded dispositions."""
    from aek import knowledge, workflow_continuity, workflow_modules

    cfg = settings(root)
    if cfg["project"]["id"] != project:
        raise Error("Project identity changed during status inspection")
    with Store(root).transaction(write=False) as conn:
        total = conn.execute("SELECT count(*) FROM records WHERE kind='workflow'").fetchone()[0]
        ids = conn.execute(
            """SELECT id FROM records WHERE kind='workflow'
               ORDER BY json_extract(data, '$.stage')='COMPLETE',
                        json_extract(data, '$.updated_at') DESC, id LIMIT ?""",
            (limit,),
        ).fetchall()
        tasks = []
        for (key,) in ids:
            task = get(conn, "workflow", key)
            contract = task.get("contract")
            if contract and contract["project"] != project:
                raise Error("Workflow record belongs to a different project")
            module = workflow_modules.current(contract) if contract else None
            verification = workflow_continuity.verification(task, module)["state"]
            handoff = knowledge.latest_handoff(conn, key)
            change = task.get("change")
            approval = "not-required"
            if change:
                approval = "recorded-check-applicability" if get(conn, "plan", change) else "required"
            elif module == "implementation":
                approval = "check-reviewed-plan"
            latest_block = None
            if task["stage"] == "BLOCKED":
                entry = next(event for event in reversed(task["history"]) if event["event"] == "block")
                latest_block = entry["evidence"]["reason"]
            elif verification == "failed":
                latest_block = "Verification failed. Return to diagnosis."
            dependencies = []
            for dependency in (contract or {}).get("dependencies", []):
                record = get(conn, "workflow", dependency)
                dependencies.append({"task": dependency, "stage": record["stage"] if record else "missing"})
            tasks.append({
                "id": key, "objective": task["objective"][:240], "stage": task["stage"], "module": module,
                "recipe": (contract or {}).get("recipe"), "capability_preference":
                (contract or {}).get("preferences", {}).get("capability"),
                "dependencies": dependencies, "blocker": latest_block, "verification": verification,
                "approval": {"state": approval, "change": change},
                "handoff": handoff["id"] if handoff else None,
                "artifacts": sorted({pin["ref"] for pin in workflow_continuity.pins_for(contract)})[:16]
                if contract else [],
            })
    return {"project": project, "tasks": tasks, "omitted_tasks": total - len(tasks),
            "capability_configuration": {"notion_mcp": cfg["project"]["notion_mcp"],
                                         "intelligence": cfg.get("intelligence", {})},
            "details": "Use aek workflow context TASK --resume to check exact evidence and current approval"}
