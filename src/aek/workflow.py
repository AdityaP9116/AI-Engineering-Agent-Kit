"""Engineering workflow, evidence gates and versioned OpenSpec plan reuse."""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

from aek import checks, plan_yes
from aek import workflow_modules as modular
from aek.core import (
    Error,
    get,
    identifier,
    line,
    now,
    project_path,
    put,
    required,
    settings,
    strings,
    trusted_command,
)
from aek.routing import task_profile

STAGES = (
    "UNDERSTAND", "DIAGNOSE_OR_RESEARCH", "PLAN", "EXECUTE", "VERIFY",
    "REVIEW", "RECORD", "MODULE_COMPLETE", "COMPLETE", "BLOCKED",
)
RETRY_LIMIT = 2


def openspec_fingerprint(root: Path, change: str) -> str:
    identifier(change)
    base = f"openspec/changes/{change}"
    folder = project_path(root, base)
    specs = project_path(root, f"{base}/specs")
    files = [
        project_path(root, f"{base}/{name}.md") for name in ("proposal", "design", "tasks")
    ]
    files.extend(
        project_path(root, path.relative_to(root.resolve()).as_posix())
        for path in specs.glob("*/spec.md")
    )
    if len(files) < 4 or any(not path.is_file() for path in files):
        raise Error("OpenSpec change requires proposal.md, design.md, tasks.md and at least one specs/*/spec.md")
    digest = hashlib.sha256()
    for path in sorted(files):
        if path.stat().st_size > 2_000_000:
            raise Error("OpenSpec artifact exceeds 2 MB")
        content = path.read_bytes().replace(b"\r\n", b"\n")
        if path.name == "tasks.md":
            content = re.sub(rb"(?m)^(\s*[-*]\s+)\[[xX ]\]", rb"\1[ ]", content)
        if not content.strip():
            raise Error(f"Empty OpenSpec artifact {path.name}")
        digest.update(path.relative_to(folder).as_posix().encode())
        digest.update(b"\0" + hashlib.sha256(content).digest())
    return digest.hexdigest()


def check_openspec(root: Path, change: str) -> dict:
    fingerprint = openspec_fingerprint(root, change)
    command = trusted_command("openspec", root)
    if command is None:
        raise Error("OpenSpec CLI is missing. Install a supported 2.x release or validate artifacts locally")
    try:
        version = subprocess.run(
            [command, "--version"], cwd=root, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=10, check=False,
        )
        version_text = version.stdout.decode(errors="replace").strip()
        if version.returncode or not re.fullmatch(r"v?2\.\d+\.\d+(?:[-+][\w.+-]+)?", version_text):
            raise Error("AEK supports OpenSpec CLI 2.x for native validation")
        validated = subprocess.run(
            [command, "validate", change, "--strict"], cwd=root, stdin=subprocess.DEVNULL,
            capture_output=True, timeout=30, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Error("OpenSpec CLI could not complete validation") from exc
    if validated.returncode:
        raise Error("OpenSpec rejected this change. Run openspec validate <change> --strict for details")
    if openspec_fingerprint(root, change) != fingerprint:
        raise Error("OpenSpec artifacts changed during validation")
    return {"change": change, "fingerprint": fingerprint, "native_version": version_text}


def approve_plan(conn, root: Path, change: str, approver: str) -> dict:
    payload = {
        "id": identifier(change), "approved_by": line(approver, "Approver"),
        "fingerprint": openspec_fingerprint(root, change), "approved_at": now(),
    }
    return put(conn, "plan", change, payload, replace=True)


def create(conn, key: str, objective: str, criteria: list[str], task: dict, change=None, *, contract=None, project=None) -> dict:
    normalized = task_profile(task)
    criteria = strings(criteria, "Acceptance criteria")
    if not criteria or len(set(criteria)) != len(criteria):
        raise Error("Provide unique acceptance criteria")
    key = identifier(key)
    if change is not None:
        identifier(change)
    elif get(conn, "plan", key):
        change = key
    value = {
        "id": identifier(key), "objective": line(objective, "Objective"),
        "criteria": criteria, "task": normalized, "task_declared": sorted(task), "change": change,
        "stage": "UNDERSTAND", "history": [], "failures": {}, "attempt": 0,
        "created_at": now(), "updated_at": now(),
        "workflow": ("small", "moderate", "major")[max(normalized["complexity"], normalized["risk"]) - 1],
    }
    if contract is not None:
        value["contract"] = contract
    elif project is not None:
        value["project"] = project
    return put(conn, "workflow", key, value)


def create_small(conn, root: Path, key: str, objective: str, criteria: list[str], steps: list[str], task: dict, *,
                 project=None) -> dict:
    """Start a small job with its plan, so that the owner's yes comes next."""
    profile = task_profile({"complexity": 1} | task)
    steps = strings(steps, "Implementation steps")
    if len(criteria) != 1 or not 1 <= len(steps) <= plan_yes.SMALL_STEPS or max(profile["complexity"], profile["risk"]) > 1:
        raise Error(f"A small job has one criterion, one to {plan_yes.SMALL_STEPS} steps, and complexity and risk 1. "
                    "Start this one without --small")
    checks.version(root)
    value = create(conn, key, objective, criteria, {"complexity": 1} | task, project=project)
    if value["change"]:
        raise Error("This task has an approved OpenSpec change. Start it without --small")
    plan = {"steps": steps}
    value |= {
        "small_job": True, "stage": "EXECUTE", "plan": plan, "diagnosis": {"hypothesis": "The planned steps are enough"},
        "history": [{"event": "plan", "from": "UNDERSTAND", "to": "EXECUTE", "evidence": plan, "at": now()}],
    }
    return put(conn, "workflow", value["id"], value, replace=True)


def _all_passed(evidence):
    results = evidence.get("results")
    return isinstance(results, dict) and all(isinstance(row, dict) and row.get("passed") is True for row in results.values())


def _same_hypothesis(first: str, second: str) -> bool:
    return " ".join(first.casefold().split()) == " ".join(second.casefold().split())


def requires_formal_plan(task):
    contract = task.get("contract")
    documentary = contract and modular.current(contract) in {"research", "planning", "verification"}
    return bool(task["change"] or (
        task["workflow"] == "major" and (not documentary or task["task"]["risk"] == 3)
    ))


def _plan(conn, root, task, evidence):
    change = task["change"]
    if change:
        approved = required(conn, "plan", change)
        if openspec_fingerprint(root, change) != approved["fingerprint"]:
            raise Error("OpenSpec artifacts changed since approval")
        payload = {"change": change, "fingerprint": approved["fingerprint"]}
    else:
        if requires_formal_plan(task):
            raise Error("This task requires an approved OpenSpec change")
        payload = {"steps": strings(evidence.get("steps"), "Implementation steps")}
        if not payload["steps"]:
            raise Error("Supply at least one implementation step")
    if task["attempt"]:
        payload["revision_reason"] = line(evidence.get("revision_reason"), "Revision rationale")
    return payload


def advance(conn, root: Path, key: str, event: str, evidence: dict, *, verifier=False) -> dict:
    task = required(conn, "workflow", identifier(key))
    stage = task["stage"]
    before = stage
    contract = task.get("contract")
    if contract and settings(root)["project"]["id"] != contract["project"]:
        raise Error("Modular task project identity changed")
    module = modular.current(contract) if contract else None
    if event in {"submit", "next"} and not contract:
        raise Error("This event requires a modular workflow")
    if contract and event in {"plan", "execute", "submit", "verify", "review", "record", "next"}:
        modular.check_inputs(root, conn, contract)
        if module == "implementation" or task["change"]:
            modular.check_plan_binding(root, conn, task, replan=event == "plan")
        if contract["base"] and module != "implementation":
            current = modular.code_evidence(root, contract, allow_empty=True)
            accepted = next((row["code"] for row in contract["completed"] if row.get("code")), None)
            if (accepted and current != accepted) or (not accepted and current["paths"]):
                raise Error("Unexpected Git changes outside the implementation stage")
        elif (event in {"submit", "record"} or (event == "review" and evidence.get("disposition") == "accepted")
                or (event == "verify" and _all_passed(evidence))):
            modular.refuse_code(root, conn, task)
        if (event == "next" and module == "implementation" and stage == "MODULE_COMPLETE"
                and modular.code_evidence(root, contract) != contract["completed"][-1]["code"]):
            raise Error("Implementation changed after module review")
        if stage in {"VERIFY", "REVIEW", "RECORD"} and event in {"verify", "review", "record"}:
            modular.require_current(root, conn, contract["submission"]["outputs"])
            documentation = contract["submission"].get("documentation_snapshot")
            if documentation is not None:
                from aek.workflow_continuity import documentation_snapshot

                if documentation_snapshot(root) != documentation:
                    raise Error("Documentation changed since submission. Return to diagnosis")
            code = contract["submission"].get("code")
            if code and modular.code_evidence(root, contract) != code:
                raise Error("Implementation changed since submission. Return to diagnosis")
    if contract and event in {"submit", "execute"} and (event == "execute") != (module == "implementation"):
        raise Error("Use execute for scoped implementation and submit for other module evidence")
    if event == "block" and stage not in {"BLOCKED", "COMPLETE"}:
        details = {"reason": line(evidence.get("reason"), "Blocker"), "resume_to": stage}
        stage = "BLOCKED"
    elif event == "resume" and stage == "BLOCKED":
        details = {"resolution": line(evidence.get("resolution"), "Resolution")}
        stage = task["history"][-1]["evidence"]["resume_to"]
    elif (event, stage) == ("understand", "UNDERSTAND"):
        details = {"scope": line(evidence.get("scope"), "Scope")}
        stage = "DIAGNOSE_OR_RESEARCH"
    elif (event, stage) == ("diagnose", "DIAGNOSE_OR_RESEARCH"):
        keys = ("observation", "hypothesis", "experiment", "result", "evidence")
        details = {name: line(evidence.get(name), name) for name in keys}
        failures = task["failures"]
        repeat = sum(count for hypothesis, count in failures.items() if _same_hypothesis(
            hypothesis, details["hypothesis"]
        ))
        if repeat >= RETRY_LIMIT:
            raise Error("Retry limit reached for this hypothesis. Record a different evidence-backed hypothesis")
        if _reuses_diagnostic_evidence(task, details):
            raise Error("Record new diagnostic evidence and a new experiment result before retrying")
        task["diagnosis"] = details
        stage = "PLAN"
    elif (event, stage) == ("plan", "PLAN"):
        details = _plan(conn, root, task, evidence)
        task["plan"] = details
        if task.get("small_job") and len(details["steps"]) > plan_yes.SMALL_STEPS:
            task["small_job"] = False
        stage = "EXECUTE"
    elif event in {"execute", "submit"} and stage == "EXECUTE":
        if task["change"]:
            approved = required(conn, "plan", task["change"])
            if approved["fingerprint"] != task["plan"]["fingerprint"] or (
                openspec_fingerprint(root, task["change"]) != approved["fingerprint"]
            ):
                raise Error("Plan changed after acceptance. Return to diagnosis and plan again")
        if event == "execute":
            plan_yes.require(conn, task)
        details = {
            "summary": line(evidence.get("summary"), "Implementation summary"),
            "artifacts": strings(evidence.get("artifacts", []), "Artifacts"),
            **checks.submitted(root, conn, task),
        }
        if task.get("small_job"):
            details |= plan_yes.measure(root, details["commit"])
        if contract:
            details["outputs"] = modular.submitted_artifacts(root, conn, contract, evidence)
            if module == "implementation":
                details["code"] = modular.code_evidence(root, contract)
            elif module == "documentation" and task["change"]:
                from aek.workflow_continuity import documentation_snapshot

                details["documentation_snapshot"] = documentation_snapshot(root)
            contract["submission"] = details
        task["attempt"] += 1
        stage = "VERIFY"
    elif (event, stage) == ("verify", "VERIFY"):
        results = evidence.get("results")
        if not isinstance(results, dict) or set(results) != set(task["criteria"]):
            raise Error("Verification must report on every acceptance criterion")
        passed = True
        for criterion, result in results.items():
            if not isinstance(result, dict) or type(result.get("passed")) is not bool:
                raise Error(f"Verification result for {criterion} needs a boolean passed field")
            line(result.get("evidence"), "Verification evidence")
            passed &= result["passed"]
        if passed and not verifier:
            plan_yes.require_verifier(root, conn, task)
        details = {"results": results, "proof": checks.proof(root, conn, task, results)}
        if passed:
            stage = "REVIEW"
        else:
            hypothesis = task["diagnosis"]["hypothesis"]
            task["failures"][hypothesis] = task["failures"].get(hypothesis, 0) + 1
            stage = "DIAGNOSE_OR_RESEARCH"
    elif (event, stage) == ("review", "REVIEW"):
        disposition = evidence.get("disposition")
        if disposition not in ("accepted", "changes-required"):
            raise Error("Review disposition must be accepted or changes-required")
        if disposition == "accepted":
            checks.require_verified(root, conn, task)
            if not verifier:
                plan_yes.require_verifier(root, conn, task)
        findings = strings(evidence.get("findings", []), "Findings")
        if disposition == "changes-required" and not findings:
            raise Error("Record findings before returning to diagnosis")
        details = {
            "disposition": disposition, "findings": findings,
            "reviewer": line(evidence.get("reviewer"), "Reviewer"),
            "evidence": line(evidence.get("evidence"), "Review evidence"),
        }
        if "review_assignment" in evidence or "packet_digest" in evidence:
            from aek.review_packet import workflow_evidence

            details["review_packet"] = workflow_evidence(root, conn, task, evidence)
        stage = "RECORD" if disposition == "accepted" else "DIAGNOSE_OR_RESEARCH"
    elif (event, stage) == ("record", "RECORD"):
        handoff = required(conn, "handoff", identifier(evidence.get("handoff")))
        if handoff.get("task_id") != key:
            raise Error("Handoff must reference this workflow")
        checks.require_verified(root, conn, task)
        details = {"handoff": handoff["id"], "summary": line(evidence.get("summary"), "Record summary")}
        stage = "COMPLETE"
        if contract:
            from aek.workflow_continuity import require_record_capture

            if handoff.get("continuity"):
                require_record_capture(root, contract["project"], task, handoff)
            if any(row["handoff"] == handoff["id"] for row in contract["completed"]):
                raise Error("Create a fresh task handoff for this module")
            contract["completed"].append({
                "module": module, "plan": task["plan"], "handoff": handoff["id"], **contract.pop("submission"),
            })
            if contract["index"] + 1 < len(contract["modules"]):
                stage = "MODULE_COMPLETE"
    elif (event, stage) == ("next", "MODULE_COMPLETE"):
        contract["index"] += 1
        details = {"module": modular.current(contract)}
        task.pop("plan", None)
        task.pop("diagnosis", None)
        task["failures"], task["attempt"] = {}, 0
        stage = "UNDERSTAND"
    elif event == "rediagnose" and (stage in {"PLAN", "EXECUTE"} or (
        (contract or checks.gate(conn, task)) and stage in {"VERIFY", "REVIEW", "RECORD"}
    )):
        details = {"reason": line(evidence.get("reason"), "Rediagnosis reason")}
        stage = "DIAGNOSE_OR_RESEARCH"
    else:
        raise Error(f"Event {event} cannot run in {stage}")
    task["stage"] = stage
    task["updated_at"] = now()
    entry = {"event": event, "from": before, "to": stage, "evidence": details, "at": now()}
    if contract:
        entry["module"] = module
    task["history"].append(entry)
    return put(conn, "workflow", key, task, replace=True)


def _reuses_diagnostic_evidence(task: dict, details: dict) -> bool:
    return any(
        event["event"] == "diagnose"
        and ("contract" not in task or event.get("module") == modular.current(task["contract"]))
        and _same_hypothesis(event["evidence"]["hypothesis"], details["hypothesis"])
        and (event["evidence"]["evidence"] == details["evidence"] or (
            event["evidence"]["experiment"] == details["experiment"]
            and event["evidence"]["result"] == details["result"]
        ))
        for event in task["history"]
    )
