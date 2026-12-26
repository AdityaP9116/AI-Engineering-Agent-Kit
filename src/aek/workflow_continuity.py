"""Read-only resumption and exact evidence retrieval over project records."""

import hashlib

from aek import checks, knowledge, plan_yes, research
from aek import intelligence_source as git
from aek import workflow_modules as modules
from aek.core import Error, get, identifier, redact, required
from aek.scientific_evidence import EvidenceReview
from aek.workspace import digest

STALE_NOTE = ("Written before the current task and Git state. Later changes may have overtaken it, "
              "so check next_action and summary before using them.")


def contract_for(project, task):
    contract = task.get("contract")
    if not contract or contract["project"] != project:
        raise Error("Select a modular task belonging to this project")
    return contract


def _binding(project, task):
    """Use the task contract, or an empty one for a plain task recorded in this project."""
    if task.get("contract"):
        return contract_for(project, task)
    if task.get("project", project) != project:
        raise Error("Select a task belonging to this project")
    return {"recipe": None, "modules": [None], "index": 0, "completed": [],
            "inputs": [], "dependencies": [], "base": None}


def pins_for(contract):
    pins = modules.inputs(contract) + contract.get("submission", {}).get("outputs", [])
    pins += [pin for row in contract["completed"] for pin in row.get("outputs", [])]
    return list({(pin["ref"], pin["sha256"]): pin for pin in pins}.values())


def verification(task, module):
    for entry in reversed(task["history"]):
        if entry.get("module") != module:
            continue
        if entry["event"] == "verify":
            # Records from before proof levels hold typed evidence only.
            reported = {name: {"level": checks.SELF_REPORTED} for name in entry["evidence"]["results"]}
            return {"at": entry["at"], "state": "passed" if entry["to"] == "REVIEW" else "failed",
                    "proof": reported, **entry["evidence"]}
        if entry["event"] in {"submit", "execute"}:
            break
    return {"state": "pending"}


def checkout_identity(root):
    common = git._git(root, "rev-parse", "--git-common-dir").decode("utf-8").strip()
    return digest([str(root.resolve()), str((root / common).resolve())])


def _repository(root):
    try:
        revision = git.revision(root)
        identity = checkout_identity(root)
        status = git._git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
        diff = ("diff", "--binary", "--no-ext-diff", "--no-textconv")
        staged = git._git(root, *diff, "--cached")
        unstaged = git._git(root, *diff)
    except (Error, OSError, UnicodeError):
        return {"state": "unavailable"}
    return {"state": "observed", **revision, "dirty": bool(status),
            "checkout_identity": identity,
            "fingerprint": digest([hashlib.sha256(raw).hexdigest() for raw in (status, staged, unstaged)])}


def documentation_snapshot(root):
    """Pin an observed tracked snapshot for an approved documentation submission."""
    if git._git(root, "ls-files", "--others", "--exclude-standard", "-z"):
        raise Error("Stage or remove nonignored untracked files before recording documentation evidence")
    repo = _repository(root)
    if repo["state"] != "observed" or not repo.get("revision"):
        raise Error("Documentation snapshot could not be observed")
    return repo


def capture(root, project, task, *, repository=None):
    contract = _binding(project, task)
    module = modules.current(contract)
    result = {
        "project": project, "stage": task["stage"], "module": module,
        "recipe": contract["recipe"], "event_count": len(task["history"]),
        "repository": _repository(root) if repository is None else repository,
    }
    if task["stage"] == "RECORD":
        review = next((row for row in reversed(task["history"]) if (
            row.get("module") == module and row["event"] == "review"
        )), None)
        if review and review["to"] == "RECORD" and review["evidence"].get("disposition") == "accepted":
            result["accepted_review"] = digest(review)
            result["plan"] = digest(task["plan"])
            result["attempt"] = task["attempt"]
    return result


def require_record_capture(root, project, task, handoff):
    current = capture(root, project, task)
    repo = current["repository"]
    if not current.get("accepted_review") or handoff.get("continuity") != current or (
        task["contract"]["base"] and not repo.get("revision")
    ):
        raise Error("Capture a fresh handoff in RECORD from the current workflow and repository")


def _approval(root, conn, task, contract):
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


def select_handoff(root, conn, project, task, *, repository=None):
    """Select the canonical completed handoff, or classify a task-bound draft."""
    completed = _binding(project, task)["completed"]
    recorded = None
    if task["stage"] in {"MODULE_COMPLETE", "COMPLETE"}:
        recorded = completed[-1]["handoff"] if completed else next(
            (entry["evidence"]["handoff"] for entry in reversed(task["history"])
             if entry["event"] == "record"), None)
    if recorded:
        handoff = get(conn, "handoff", recorded)
    else:
        handoff = knowledge.latest_handoff(conn, task["id"])
    if not handoff:
        return None, "missing"
    if handoff.get("task_id") != task["id"]:
        raise Error("Recorded handoff belongs to a different task")
    saved = handoff.get("continuity")
    if not saved:
        return handoff, "legacy"
    if saved["project"] != project:
        raise Error("Handoff belongs to a different project")
    if not recorded and saved != capture(root, project, task, repository=repository):
        return handoff, "stale-capture"
    # Modular tasks check this when recording. A plain task can record an earlier handoff.
    if recorded and not completed and saved["event_count"] != len(task["history"]) - 1:
        return handoff, "stale-capture"
    return handoff, "captured"


def resume(root, conn, project, task):
    contract = _binding(project, task)
    repo = _repository(root)
    handoff, handoff_state = select_handoff(root, conn, project, task, repository=repo)
    saved = handoff.get("continuity") if handoff else None
    comparison = "unknown"
    if saved and repo["state"] == saved["repository"]["state"] == "observed":
        original = saved["repository"]
        if "checkout_identity" in original:
            comparison = "matches-observation" if repo == original else "changed"
        elif any(repo.get(key) != value for key, value in original.items()):
            comparison = "changed"
    checked = {}
    pins = [_pin_state(root, conn, pin, checked) for pin in pins_for(contract)]
    dependencies = [{"task": key, "stage": (get(conn, "workflow", key) or {}).get("stage", "missing")}
                    for key in contract["dependencies"]]
    module = modules.current(contract)
    current_verification = verification(task, module)
    approval = _approval(root, conn, task, contract)
    approved_test = checks.summary(root, conn, task)
    blockers = []
    if handoff_state == "stale-capture":
        blockers.append(
            "The recorded handoff predates later workflow steps; review the task history"
            if task["stage"] == "COMPLETE" else
            "The draft handoff is stale; capture a fresh handoff for the current workflow")
    accepted_code = next((row["code"] for row in reversed(contract["completed"]) if row.get("code")), None)
    if task["stage"] in {"MODULE_COMPLETE", "COMPLETE"} and accepted_code:
        try:
            code_matches = modules.code_evidence(root, contract) == accepted_code
        except (Error, OSError, UnicodeError):
            code_matches = False
        if not code_matches:
            blockers.append("Reviewed implementation snapshot changed or could not be verified")
    completed = contract["completed"]
    reviewed_documentation = completed[-1].get("documentation_snapshot") if completed else None
    if task["stage"] in {"MODULE_COMPLETE", "COMPLETE"} and reviewed_documentation is not None:
        try:
            documentation_matches = documentation_snapshot(root) == reviewed_documentation
        except (Error, OSError, UnicodeError):
            documentation_matches = False
        if not documentation_matches:
            blockers.append("Reviewed documentation snapshot changed or could not be verified")
    if comparison == "changed":
        blockers.append("Inspect Git changes since the handoff")
    if repo["state"] == "unavailable" or (contract["base"] and not repo.get("revision")):
        blockers.append("Repository state could not be verified")
    if handoff is None:
        blockers.append("No task-bound handoff is available")
    elif saved is None or (not task.get("contract") and saved["repository"]["state"] != "observed"):
        blockers.append("This handoff has no recorded repository observation")
    if saved is None and not task.get("contract") and "project" not in task:
        blockers.append("This earlier task has no recorded project; confirm it belongs here")
    if any(pin["state"] != "current" for pin in pins):
        blockers.append("Review changed or unavailable artifacts")
    if any(dependency["stage"] != "COMPLETE" for dependency in dependencies):
        blockers.append("Resolve incomplete dependencies")
    if approval["state"] == "review-required":
        blockers.append("Resolve plan applicability before implementation")
    if task["stage"] == "EXECUTE" and module in {None, "implementation"} and (waiting := plan_yes.problem(conn, task)):
        blockers.append(waiting)
    if current_verification["state"] == "failed":
        blockers.append("Diagnose the failed criteria")
    if approved_test and approved_test["problem"] and task["stage"] in {"VERIFY", "REVIEW", "RECORD"}:
        blockers.append(approved_test["problem"])
    if task["stage"] == "BLOCKED":
        blocker = next(entry for entry in reversed(task["history"]) if entry["event"] == "block")
        blockers.append(blocker["evidence"]["reason"])
    next_action = "Resolve the recorded checks before continuing" if blockers else (
        "Select the next authorized task" if task["stage"] == "COMPLETE" else
        "Review the handoff and use workflow step next to continue" if task["stage"] == "MODULE_COMPLETE" else
        handoff["next_action"] if handoff else "Review the task contract and create a task-bound handoff"
    )
    scope = {name: contract[name] for name in ("files", "constraints", "non_goals", "deliverables", "verification")
             if name in contract}
    if handoff and handoff_state == "stale-capture":
        handoff = {"stale_note": STALE_NOTE} | handoff | {"stale_note": STALE_NOTE}
    return {
        "project": project, "task": task["id"], "objective": task["objective"], "criteria": task["criteria"],
        "module": module, "recipe": contract["recipe"], "stage": task["stage"],
        "completed_modules": [row["module"] for row in contract["completed"]],
        "scope": scope,
        "handoff": handoff, "handoff_state": handoff_state,
        "new_workflow_events": len(task["history"]) - saved["event_count"] if saved else None,
        "repository": repo | {"since_handoff": comparison}, "dependencies": dependencies,
        "approval": approval, "approved_test": approved_test, "plan": task.get("plan"), "verification": current_verification, "artifacts": pins,
        "checks_to_resolve": blockers, "next_action": next_action,
        "reviewed_documentation_snapshot": reviewed_documentation,
        "focused_context": f"aek context retrieve --workflow {task['id']} --intent history --level 2",
    }
