"""Engineering workflow, evidence gates and versioned OpenSpec plan reuse."""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

from aek import patch_handoff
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


def create(conn, key: str, objective: str, criteria: list[str], task: dict, change=None, *, contract=None) -> dict:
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
    return put(conn, "workflow", key, value)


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
    field = "required_review_assignments"
    if field in evidence or field in (task.get("plan") or {}):
        assignments = evidence.get(field)
        if not isinstance(assignments, list) or not 2 <= len(assignments) <= 16:
            raise Error("Plan must name 2–16 required review assignments")
        assignments = [identifier(value) for value in assignments]
        if len(set(assignments)) != len(assignments):
            raise Error("Plan must name distinct required review assignments")
        payload[field] = assignments
    contract = task.get("contract")
    if contract and contract.get("execution_discipline_policy") and modular.current(contract) == "implementation":
        from aek import development_lane

        payload["execution_discipline"] = development_lane.select(
            root, settings(root), conn, evidence.get("execution_discipline"),
        )
    return payload


def _required_reviews(root, conn, task, packets, *, allow_record=False):
    from aek import coordination, review_packet

    names = task["plan"]["required_review_assignments"]
    if not isinstance(packets, dict):
        raise Error("Supply review_packets mapping each required assignment to its packet digest")
    if missing := [name for name in names if name not in packets]:
        raise Error("Missing required review packets: " + ", ".join(missing))
    if set(packets) - set(names):
        raise Error("Review packets must match exactly the required assignments in the current plan")

    verified = []
    for name in names:
        entry = get(conn, coordination.KIND, name)
        if entry is None:
            raise Error(f"Required review assignment {name} is missing")
        if entry.get("task_id") != task["id"]:
            raise Error(f"Required review assignment {name} does not belong to this workflow")
        if (entry.get("role") != "specialist" or entry["requirements"]["write"]
                or "orchestration" in entry or "received" in entry):
            raise Error(f"Required review assignment {name} must be a local read-only specialist")
        if entry["state"] not in {"verified", "integration-approved"}:
            raise Error(f"Required review assignment {name} is not verified ({entry['state']})")
        verified.append(review_packet.workflow_evidence(
            root, conn, task, {"review_assignment": name, "packet_digest": packets[name]},
            allow_record=allow_record,
        ))
    return verified


def advance(conn, root: Path, key: str, event: str, evidence: dict) -> dict:
    task = required(conn, "workflow", identifier(key))
    stage = task["stage"]
    before = stage
    contract = task.get("contract")
    if contract and settings(root)["project"]["id"] != contract["project"]:
        raise Error("Modular task project identity changed")
    module = modular.current(contract) if contract else None
    patch_policy = contract.get("patch_only") if contract else None
    if event in {"submit", "next"} and not contract:
        raise Error("This event requires a modular workflow")
    if contract and event in {"plan", "execute", "submit", "verify", "review", "record", "next"}:
        modular.check_inputs(root, conn, contract)
        if patch_policy:
            patch_handoff.clean(root, patch_policy)
        if module == "implementation" or task["change"]:
            modular.check_plan_binding(root, conn, task, replan=event == "plan")
        if contract["base"] and module != "implementation":
            current = modular.code_evidence(root, contract, allow_empty=True)
            accepted = next((row["code"] for row in contract["completed"] if row.get("code")), None)
            if (accepted and current != accepted) or (not accepted and current["paths"]):
                raise Error("Unexpected Git changes outside the implementation stage")
        if (not patch_policy and event == "next" and module == "implementation" and stage == "MODULE_COMPLETE"
                and modular.code_evidence(root, contract) != contract["completed"][-1]["code"]):
            raise Error("Implementation changed after module review")
        if stage in {"VERIFY", "REVIEW", "RECORD"} and event in {"verify", "review", "record"}:
            modular.require_current(root, conn, contract["submission"]["outputs"])
            code = contract["submission"].get("code")
            if code and modular.code_evidence(root, contract) != code:
                raise Error("Implementation changed since submission. Return to diagnosis")
    if contract and event in {"submit", "execute"} and (event == "execute") != (module == "implementation"):
        raise Error("Use execute for scoped implementation and submit for other module evidence")
    if event == "block" and stage not in {"BLOCKED", "COMPLETE"}:
        details = {"reason": line(evidence.get("reason"), "Blocker"), "resume_to": stage}
        stage = "BLOCKED"
    elif event == "resume" and stage == "BLOCKED":
        blocker = task["history"][-1]["evidence"]
        if blocker.get("restart_required"):
            raise Error(blocker["reason"])
        details = {"resolution": line(evidence.get("resolution"), "Resolution")}
        stage = blocker["resume_to"]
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
        stage = "EXECUTE"
    elif event in {"execute", "submit"} and stage == "EXECUTE":
        from aek import scheduler

        scheduler.require_finished(root, conn, settings(root)["project"]["id"], task)
        if task["change"]:
            approved = required(conn, "plan", task["change"])
            if approved["fingerprint"] != task["plan"]["fingerprint"] or (
                openspec_fingerprint(root, task["change"]) != approved["fingerprint"]
            ):
                raise Error("Plan changed after acceptance. Return to diagnosis and plan again")
        details = {
            "summary": line(evidence.get("summary"), "Implementation summary"),
            "artifacts": strings(evidence.get("artifacts", []), "Artifacts"),
        }
        if contract:
            details["outputs"] = modular.submitted_artifacts(root, conn, contract, evidence)
            if module == "implementation":
                if patch_policy:
                    details["patch_receipt"] = patch_handoff.accept(task, evidence)
                else:
                    details["code"] = modular.code_evidence(root, contract)
                if selection := task["plan"].get("execution_discipline"):
                    from aek import development_lane

                    details["execution_discipline"] = development_lane.submission(
                        root, settings(root), conn, selection, evidence.get("discipline_evidence"),
                    )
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
        receipt = patch_handoff.evidence_for(contract, module)
        if patch_policy and module in {"implementation", "verification"} and (
            not receipt or not passed or any(row["evidence"] != receipt["grade_sha256"] for row in results.values())
        ):
            raise Error("Verification must reference the signed passing replay evidence")
        details = {"results": results}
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
        findings = strings(evidence.get("findings", []), "Findings")
        if disposition == "changes-required" and not findings:
            raise Error("Record findings before returning to diagnosis")
        details = {
            "disposition": disposition, "findings": findings,
            "reviewer": line(evidence.get("reviewer"), "Reviewer"),
            "evidence": line(evidence.get("evidence"), "Review evidence"),
        }
        receipt = patch_handoff.evidence_for(contract, module)
        if patch_policy and module in {"implementation", "verification"} and disposition == "accepted" and (
            not receipt or details["reviewer"] != receipt["reviewer"] or details["evidence"] != receipt["review_sha256"]
        ):
            raise Error("Acceptance must reference the signed independent review")
        single = "review_assignment" in evidence or "packet_digest" in evidence
        gated = (task.get("plan") or {}).get("required_review_assignments")
        if gated and disposition == "accepted":
            if single:
                raise Error("Use review_packets for a plan with required review assignments")
            details["review_packets"] = _required_reviews(root, conn, task, evidence.get("review_packets"))
        elif "review_packets" in evidence:
            raise Error("Review packets require an accepted review with required assignments in its plan")
        elif single:
            from aek.review_packet import workflow_evidence

            details["review_packet"] = workflow_evidence(root, conn, task, evidence)
        if patch_policy and module == "verification" and disposition == "changes-required":
            details.update(trigger="review", restart_required=True,
                           reason="Start a fresh patch-only task with newly bound replay and review evidence")
            event, stage = "block", "BLOCKED"
        else:
            stage = "RECORD" if disposition == "accepted" else "DIAGNOSE_OR_RESEARCH"
    elif (event, stage) == ("record", "RECORD"):
        if (task.get("plan") or {}).get("required_review_assignments"):
            prior = next(row["evidence"] for row in reversed(task["history"]) if row["event"] == "review")
            packets = {row["assignment"]: row["packet_digest"] for row in prior.get("review_packets", [])}
            _required_reviews(root, conn, task, packets, allow_record=True)
        handoff = required(conn, "handoff", identifier(evidence.get("handoff")))
        if handoff.get("task_id") != key:
            raise Error("Handoff must reference this workflow")
        details = {"handoff": handoff["id"], "summary": line(evidence.get("summary"), "Record summary")}
        stage = "COMPLETE"
        if contract:
            from aek.workflow_continuity import require_record_capture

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
        (contract or (task.get("plan") or {}).get("required_review_assignments"))
        and stage in {"VERIFY", "REVIEW", "RECORD"}
    )):
        from aek import scheduler

        scheduler.require_reconciled(conn, task)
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
