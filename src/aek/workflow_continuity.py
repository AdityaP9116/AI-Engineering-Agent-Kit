"""Read-only resumption and exact evidence retrieval over project records."""

import hashlib

from aek import intelligence_source as git
from aek import knowledge, research
from aek import workflow_modules as modules
from aek.core import Error, get, identifier, redact, required
from aek.scientific_evidence import EvidenceReview
from aek.workspace import digest


def contract_for(project, task):
    contract = task.get("contract")
    if not contract or contract["project"] != project:
        raise Error("Select a modular task belonging to this project")
    return contract


def pins_for(contract):
    pins = modules.inputs(contract) + contract.get("submission", {}).get("outputs", [])
    return list({(pin["ref"], pin["sha256"]): pin for pin in pins}.values())


def verification(task, module):
    for entry in reversed(task["history"]):
        if entry.get("module") != module:
            continue
        if entry["event"] == "verify":
            return {"at": entry["at"], "state": "passed" if entry["to"] == "REVIEW" else "failed",
                    **entry["evidence"]}
        if entry["event"] in {"submit", "execute"}:
            break
    return {"state": "pending"}


def _repository(root):
    try:
        revision = git.revision(root)
        status = git._git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
        diff = ("diff", "--binary", "--no-ext-diff", "--no-textconv")
        staged = git._git(root, *diff, "--cached")
        unstaged = git._git(root, *diff)
    except (Error, OSError):
        return {"state": "unavailable"}
    return {"state": "observed", **revision, "dirty": bool(status),
            "fingerprint": digest([hashlib.sha256(raw).hexdigest() for raw in (status, staged, unstaged)])}


def capture(root, project, task):
    contract = contract_for(project, task)
    return {
        "project": project, "stage": task["stage"], "module": modules.current(contract),
        "recipe": contract["recipe"], "event_count": len(task["history"]),
        "repository": _repository(root),
    }


def _approval(root, conn, task):
    contract = task["contract"]
    if not task["change"] and modules.current(contract) != "implementation":
        from aek.workflow import requires_formal_plan

        if requires_formal_plan(task):
            return {"state": "review-required", "reason": "This task requires an approved OpenSpec change"}
        return {"state": "not-required"}
    try:
        applicable = modules.check_plan_binding(root, conn, task)
    except (Error, OSError) as exc:
        return {"state": "review-required", "change": task["change"], "reason": redact(str(exc))}
    return {"state": "applicable", **applicable}


def _pin_state(root, conn, pin, checked):
    try:
        observed = modules.artifact(root, conn, pin["ref"], _checked=checked)
    except (Error, OSError) as exc:
        return pin | {"state": "unavailable-or-stale", "reason": redact(str(exc))}
    return pin | {"state": "current" if observed == pin else "changed"}


def artifact(root, conn, project, reference, task_id=None):
    task = required(conn, "workflow", identifier(task_id)) if task_id is not None else None
    pins = [pin for pin in pins_for(contract_for(project, task)) if pin["ref"] == reference] if task else []
    if task and not pins:
        raise Error("Artifact is not linked to the selected task")
    kind, row = modules.artifact_record(conn, reference)
    result = {"project": project, "task": task_id, "ref": reference}
    checked = {}
    if pins:
        result["pins"] = [_pin_state(root, conn, pin, checked) for pin in pins]
    try:
        current = modules.artifact(root, conn, reference, _checked=checked)
    except (Error, OSError) as exc:
        result.update(state="historical-or-incomplete", reason=redact(str(exc)))
    else:
        result.update(state="changed" if any(current != pin for pin in pins) else "current", identity=current)
    if kind == "phase":
        review = EvidenceReview(root, conn, row["id"])
        cited = list(research.synthesis_references(row))
        result["cited_evidence"] = [
            review.annotate(item) if (item := review.record(key)) else {"id": key, "state": "missing"}
            for key in cited[:16]
        ]
        result["omitted_citations"] = max(0, len(cited) - 16)
        result["read_more"] = f"aek research show {row['id']}"
        row = {name: value for name, value in row.items() if name != "history"}
    elif kind == "workflow":
        contract = row.get("contract")
        if contract:
            contract_for(project, row)
            row = {key: row[key] for key in ("id", "stage", "objective", "criteria", "change")} | {
                "completed": contract["completed"], "files": contract["files"],
                "verification": {module: verification(row, module) for module in contract["modules"]},
            }
        result["read_more"] = f"aek workflow show {row['id']}"
    result["record"] = row
    result["trust"] = "Freshness checks identity and recorded dependencies. Review source and approval separately."
    return result


def resume(root, conn, project, task):
    contract = contract_for(project, task)
    repo = _repository(root)
    handoff = knowledge.latest_handoff(conn, task["id"])
    saved = handoff.get("continuity") if handoff else None
    if saved and saved["project"] != project:
        raise Error("Handoff belongs to a different project")
    comparison = "unknown"
    if saved and repo["state"] == saved["repository"]["state"] == "observed":
        comparison = "matches-observation" if repo == saved["repository"] else "changed"
    checked = {}
    pins = [_pin_state(root, conn, pin, checked) for pin in pins_for(contract)]
    dependencies = [{"task": key, "stage": (get(conn, "workflow", key) or {}).get("stage", "missing")}
                    for key in contract["dependencies"]]
    module = modules.current(contract)
    current_verification = verification(task, module)
    approval = _approval(root, conn, task)
    blockers = []
    if comparison == "changed":
        blockers.append("Inspect Git changes since the handoff")
    if repo["state"] == "unavailable" or (contract["base"] and not repo.get("revision")):
        blockers.append("Repository state could not be verified")
    if handoff is None:
        blockers.append("No task-bound handoff is available")
    elif saved is None:
        blockers.append("This handoff has no recorded repository observation")
    if any(pin["state"] != "current" for pin in pins):
        blockers.append("Review changed or unavailable artifacts")
    if any(dependency["stage"] != "COMPLETE" for dependency in dependencies):
        blockers.append("Resolve incomplete dependencies")
    if approval["state"] == "review-required":
        blockers.append("Resolve plan applicability before implementation")
    if current_verification["state"] == "failed":
        blockers.append("Diagnose the failed criteria")
    if task["stage"] == "BLOCKED":
        blocker = next(entry for entry in reversed(task["history"]) if entry["event"] == "block")
        blockers.append(blocker["evidence"]["reason"])
    next_action = "Resolve the recorded checks before continuing" if blockers else (
        "Select the next authorized task" if task["stage"] == "COMPLETE" else
        "Review the handoff and use workflow step next to continue" if task["stage"] == "MODULE_COMPLETE" else
        handoff["next_action"] if handoff else "Review the task contract and create a task-bound handoff"
    )
    return {
        "project": project, "task": task["id"], "objective": task["objective"], "criteria": task["criteria"],
        "module": module, "recipe": contract["recipe"], "stage": task["stage"],
        "completed_modules": [row["module"] for row in contract["completed"]],
        "scope": {name: contract[name] for name in ("files", "constraints", "non_goals", "deliverables", "verification")},
        "handoff": handoff, "handoff_state": ("captured" if saved else "legacy") if handoff else "missing",
        "new_workflow_events": len(task["history"]) - saved["event_count"] if saved else None,
        "repository": repo | {"since_handoff": comparison}, "dependencies": dependencies,
        "approval": approval, "plan": task.get("plan"), "verification": current_verification, "artifacts": pins,
        "checks_to_resolve": blockers, "next_action": next_action,
        "focused_context": f"aek context retrieve --workflow {task['id']} --intent history --level 2",
    }
