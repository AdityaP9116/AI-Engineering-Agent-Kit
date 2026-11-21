"""Engineering workflow, evidence gates and versioned OpenSpec plan reuse."""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

from aek.core import (
    Error,
    get,
    identifier,
    line,
    now,
    project_path,
    put,
    required,
    strings,
    trusted_command,
)
from aek.routing import task_profile

STAGES = (
    "UNDERSTAND", "DIAGNOSE_OR_RESEARCH", "PLAN", "EXECUTE", "VERIFY",
    "REVIEW", "RECORD", "COMPLETE", "BLOCKED",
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


def create(conn, key: str, objective: str, criteria: list[str], task: dict, change=None) -> dict:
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
        "criteria": criteria, "task": normalized, "change": change,
        "stage": "UNDERSTAND", "history": [], "failures": {}, "attempt": 0,
        "created_at": now(), "updated_at": now(),
        "workflow": ("small", "moderate", "major")[max(normalized["complexity"], normalized["risk"]) - 1],
    }
    return put(conn, "workflow", key, value)


def _same_hypothesis(first: str, second: str) -> bool:
    return " ".join(first.casefold().split()) == " ".join(second.casefold().split())


def _plan(conn, root, task, evidence):
    change = task["change"]
    if change:
        approved = required(conn, "plan", change)
        if openspec_fingerprint(root, change) != approved["fingerprint"]:
            raise Error("OpenSpec artifacts changed since approval")
        payload = {"change": change, "fingerprint": approved["fingerprint"]}
    else:
        if task["workflow"] == "major":
            raise Error("Major tasks require an approved OpenSpec change")
        payload = {"steps": strings(evidence.get("steps"), "Implementation steps")}
        if not payload["steps"]:
            raise Error("Supply at least one implementation step")
    if task["attempt"]:
        payload["revision_reason"] = line(evidence.get("revision_reason"), "Revision rationale")
    return payload


def advance(conn, root: Path, key: str, event: str, evidence: dict) -> dict:
    task = required(conn, "workflow", identifier(key))
    stage = task["stage"]
    before = stage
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
        stage = "EXECUTE"
    elif (event, stage) == ("execute", "EXECUTE"):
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
        stage = "RECORD" if disposition == "accepted" else "DIAGNOSE_OR_RESEARCH"
    elif (event, stage) == ("record", "RECORD"):
        handoff = required(conn, "handoff", identifier(evidence.get("handoff")))
        if handoff.get("task_id") != key:
            raise Error("Handoff must reference this workflow")
        details = {"handoff": handoff["id"], "summary": line(evidence.get("summary"), "Record summary")}
        stage = "COMPLETE"
    elif event == "rediagnose" and stage in {"PLAN", "EXECUTE"}:
        details = {"reason": line(evidence.get("reason"), "Rediagnosis reason")}
        stage = "DIAGNOSE_OR_RESEARCH"
    else:
        raise Error(f"Event {event} cannot run in {stage}")
    task["stage"] = stage
    task["updated_at"] = now()
    task["history"].append({"event": event, "from": before, "to": stage, "evidence": details, "at": now()})
    return put(conn, "workflow", key, task, replace=True)


def _reuses_diagnostic_evidence(task: dict, details: dict) -> bool:
    return any(
        event["event"] == "diagnose"
        and _same_hypothesis(event["evidence"]["hypothesis"], details["hypothesis"])
        and (event["evidence"]["evidence"] == details["evidence"] or (
            event["evidence"]["experiment"] == details["experiment"]
            and event["evidence"]["result"] == details["result"]
        ))
        for event in task["history"]
    )
