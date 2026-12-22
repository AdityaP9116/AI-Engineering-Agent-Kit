"""Offline recommendations over project-local model and coordination records."""

import os
import platform
import re

from aek import context_selection, coordination, knowledge, routing, workspace
from aek import environment_registry as env
from aek import orchestration_models as models
from aek.core import (
    MODES,
    PROFILES,
    Error,
    get,
    identifier,
    now,
    put,
    records,
    require_public_text,
    required,
)
from aek.installation import SHARED

RECOMMENDATION = "orchestration-recommendation"
ROLES = {
    "Engineering Specialist": "engineering-workflow",
    "AI Kernel Specialist": "benchmark-kernel",
    "Architecture Reviewer": "technical-investigation",
    "Scientific Researcher": "scientific-evidence",
    "Numerical Correctness Reviewer": "numerical-correctness",
    "Security Reviewer": "infrastructure-review",
    "Debugging Specialist": "systematic-debugging",
    "RTL Verification Specialist": "rtl-verification",
    "Robotics Specialist": "robotics-validation",
    "Documentation Specialist": "context-optimization",
}
PURPOSES = {"independent-review", "separate-deliverable", "specialized-environment"}


def plan_event_fingerprint(parent):
    """An equal plan body in another module or attempt is not the same plan."""
    event = next((row for row in reversed(parent["history"]) if row["event"] == "plan"), None)
    return workspace.digest(event) if event is not None else None


def normalized_objective(text):
    return " ".join(text.casefold().split()).rstrip(".!?").strip()


def workload(options):
    # Requirements are validated by the environment registry even if there are no observations.
    request = env.requirements(options["requirements"]) if "requirements" in options else env.requirements({})
    if request["network"]:
        raise Error("Use an existing, separately reviewed workflow for network-enabled work")
    return request


def eligible_root(root, cfg, environments, requested):
    """Use the exact local observation as repository identity for offline recommendations."""
    project = cfg["project"]["id"]
    local_os, kind = platform.system().lower(), env.active_kind()
    local = []
    for record in environments.values():
        repo = record.get("repository", {})
        path = repo.get("path")
        if (record["project"] == project and record["os"] == local_os and record["kind"] == kind
                and env.fresh(record) and path and os.path.normcase(path) == os.path.normcase(str(root))
                and repo.get("read") and repo.get("identity") and repo.get("storage") == "native"):
            local.append(record)
    identities = {record["repository"]["identity"] for record in local}
    if len(identities) > 1:
        return None, None, "Conflicting local repository observations. Refresh the correct checkout."
    if requested and not any(record["id"] == requested for record in local):
        return None, None, "Refresh the named current environment for this native checkout."
    if not local:
        return None, None, "Register a fresh observation for this native checkout to establish repository identity."
    target = next((entry for entry in local if entry["id"] == requested), local[0])
    return target["id"], target["repository"]["identity"], None


def place(cfg, environments, conn, requirements, identity, *, model_needed=True):
    hosts = [host for host in cfg["project"]["providers"] if requirements.get("provider") in (None, host)]
    if not model_needed and not requirements.get("provider"):
        hosts = ["local-tools"]
    placements = {}
    for host in hosts:
        result = env.rank(environments.values(), cfg["project"]["id"],
                          requirements | ({"provider": host} if host != "local-tools" else {}),
                          coordination._resource_claims(conn), identity)
        rows = result["candidates"]
        for row in rows:
            target = environments[row["environment"]]
            if identity is None:
                row["missing"].append("Current repository identity from a fresh native observation")
            if target["kind"] not in {"native", "wsl"} or target.get("repository", {}).get("storage") != "native":
                row["missing"].append("Native checkout for manual execution")
            row["eligible"] = not row["missing"]
        placements[host] = rows
    return placements


def workload_is_explicit(req):
    return any(req.get(field) for field in (
        "os", "kind", "provider", "tools", "integrations", "cpu_count", "memory_mib", "gpu_mib",
        "gpu_compute", "write", "network",
    ))


def _choose_model(cfg, analysis, placements, environments, current, prefer_current, budget):
    result = models.selection(cfg, analysis, placements, environments, current, prefer_current, budget)
    picked = result["selected"]
    if picked:
        result["why"] = ("Current session meets the capability and placement requirements"
                         if picked["retains_current"] else
                         "Fresh model evidence and eligible placement cover the required capabilities")
        result["manual_handoff"] = None if picked["retains_current"] else routing.native_handoff(
            picked["provider"], picked["model"], picked["effort"],
        )
    else:
        result.update(why="Confirm capability and billing in the native session before relying on it",
                      manual_handoff=None)
    return result


def valid_parent(root, conn, parent):
    if not parent or parent["stage"] not in {"EXECUTE", "VERIFY"} or not parent.get("plan"):
        return False
    change = parent.get("change")
    if not change:
        return True
    from aek.workflow import openspec_fingerprint

    approval = get(conn, "plan", change)
    try:
        return bool(approval and approval["fingerprint"] == parent["plan"]["fingerprint"]
                    == openspec_fingerprint(root, change))
    except (Error, OSError):
        return False


def _specialist(root, cfg, conn, requested, analysis, parent, environments, identity, current, budget):
    maximum = MODES[cfg["project"]["mode"]]["specialists"]
    active = coordination._allocations(conn)
    count = sum(entry["role"] == "specialist" for entry in active)
    report = {"state": "unnecessary", "ceiling": maximum, "active": count, "blockers": [], "request": None}
    if requested is None:
        report["reason"] = "No bounded independent objective with a distinct benefit was supplied"
        return report
    models.fields(requested, "purpose role objective why requirements scope context_tokens model_tools", "specialist")
    role = requested.get("role")
    purpose = requested.get("purpose")
    if not isinstance(role, str) or not isinstance(purpose, str) or role not in ROLES or purpose not in PURPOSES:
        raise Error("Choose an existing engineering role and independent specialist purpose")
    objective = env.bounded_text(requested.get("objective"), "specialist objective", 240)
    why = env.bounded_text(requested.get("why"), "specialist justification", 240)
    req = workload(requested)
    paths = coordination._scope(root, requested.get("scope", []))
    if bool(paths) != req["write"]:
        raise Error("Use explicit paths only for a writable specialist assignment")
    if purpose == "independent-review" and req["write"]:
        raise Error("Use read-only scope for independent review")
    if purpose == "specialized-environment" and not workload_is_explicit(req):
        raise Error("Name the toolchain, hardware or placement the specialist needs")
    cost = env._integer(requested.get("context_tokens", analysis["context_required"]), "handoff tokens", 0, 1_000_000)
    tools = coordination._items(requested.get("model_tools", analysis["profile"]["tools"]), "specialist model tools")
    selected_skill = ROLES[role]
    skills = (*SHARED, *PROFILES[cfg["project"]["profile"]])
    if selected_skill not in skills:
        selected_skill = "technical-investigation"
    request = {"purpose": purpose, "role": role, "objective": objective, "why": why, "requirements": req,
               "scope": paths, "context_tokens": cost, "model_tools": tools, "canonical_skill": "aek-" + selected_skill}
    report.update(request=request, reason=why)
    blocked = report["blockers"]
    if count >= maximum:
        blocked.append("No specialist slot under the current execution mode")
    if cost > budget:
        blocked.append("Reduce specialist context to the approved project budget")
    if parent and normalized_objective(objective) == normalized_objective(parent["objective"]):
        blocked.append("Name a distinct question or deliverable rather than repeating the primary objective")
    if any(normalized_objective(objective) == normalized_objective(row["objective"]) for row in active):
        blocked.append("An active assignment already has this objective")
    if req["write"] and any(row["requirements"]["write"] and (
        any(coordination._inside(name, row["scope"]) for name in paths)
        or any(coordination._inside(name, paths) for name in row["scope"])
    ) for row in active):
        blocked.append("Requested file scope overlaps an active writable assignment")
    if not valid_parent(root, conn, parent):
        blocked.append("Approve and plan the parent workflow before an exact delegation preview")
    placement = place(cfg, environments, conn, req, identity)
    report["placement"] = placement
    taken = [(row["environment"], host, row["score"]) for host, rows in placement.items()
             for row in rows if row["eligible"]]
    taken.sort(key=lambda item: (-item[2], item[1], item[0]))
    # Require the specialist's own host/model evidence when recommending a specific model.
    assessment = analysis | {"context_required": cost, "profile": analysis["profile"] | {"tools": tools}}
    model = models.selection(cfg, assessment, placement, environments, current | {"model": None}, False, budget)
    report["model"] = model["selected"]
    if not taken:
        blocked.append("No compatible environment exposes a callable native host")
    else:
        target, host, _ = taken[0]
        if report["model"]:
            target, host = report["model"]["environment"], report["model"]["host"]
        # A handoff without a specific verified model leaves model choice to the operator.
        report.update(target=target, host=host)
        if not report["model"]:
            report["model_prerequisite"] = "Verify model capability and subscription access in the native host picker"
            blocked.append(report["model_prerequisite"])
    report["state"] = "conditional" if blocked else "justified"
    return report


def decide(root, cfg, conn, data):
    from aek.orchestration_outcomes import feedback
    from aek.task_utilization import current_task, report

    models.fields(data, "task task_id current requirements specialist context_budget effort prefer_current ignore_history",
                  "orchestration")
    require_public_text(data, "Orchestration input")
    for flag in ("prefer_current", "ignore_history"):
        if flag in data and type(data[flag]) is not bool:
            raise Error(f"{flag} must be boolean")
    parent_id = identifier(data["task_id"]) if "task_id" in data else None
    parent = get(conn, "workflow", parent_id) if parent_id else None
    observed_context = (report(root, cfg, conn, parent_id)["largest_selected_context_estimate"]
                        if parent_id and current_task(conn, cfg, parent_id) else None)
    analysis = models.analyze(data.get("task", {}), parent, data.get("effort"))
    ceiling = min(10_000, context_selection.budgets(cfg)["total"])
    budget = env._integer(data.get("context_budget", ceiling), "orchestration context budget", 100, ceiling)
    current = models.current_session(data.get("current", {}))
    requirements = workload(data)
    options = records(conn, env.KIND)
    if len(options) > 64:
        raise Error("Limit this project's orchestration input to 64 environment records")
    environments = {row["id"]: row for row in options}
    native, identity, problem = eligible_root(root, cfg, environments, current["environment"])
    current["environment"] = native
    requirements = requirements | {"current": native}
    placement = place(cfg, environments, conn, requirements, identity, model_needed=not analysis["deterministic"])
    model = ({"selected": None, "eligible": [], "blocked": [], "eligible_count": 0, "blocked_count": 0,
              "notes": [], "why": "Deterministic tools satisfy this task", "manual_handoff": None}
             if analysis["deterministic"] else
             _choose_model(cfg, analysis, placement, environments, current, data.get("prefer_current", True), budget))
    specialist = _specialist(root, cfg, conn, data.get("specialist"), analysis, parent,
                             environments, identity, current, budget)
    specialist_target = environments.get(specialist.get("target"), {})
    specialist_model = specialist.get("model")
    comparison = workspace.digest({
        "profile": analysis["profile"], "mode": cfg["project"]["mode"], "current": current, "requirements": requirements,
        "specialist": specialist["request"], "host": specialist.get("host"), "target": specialist.get("target"),
        "specialist_model": specialist_model and next(row for row in models.declared_models(cfg)
                                                       if row["provider"] == specialist_model["provider"]
                                                       and row["id"] == specialist_model["model"]),
        "repository": identity, "target_capabilities": {field: specialist_target.get(field) for field in
                                                        ("os", "kind", "resource_group", "tools")},

    })
    historical = feedback(conn, comparison) if specialist["state"] == "justified" else []
    if len(historical) >= 2 and not data.get("ignore_history"):
        specialist["state"] = "historically-discouraged"
        specialist["reason"] = "Comparable verified reviews twice recorded no distinct contribution"
    selected = model["selected"]
    strategy, target, primary_guidance = "current-session", native, "Confirm the task in the current native session"
    if selected:
        strategy, target = ("current-session" if selected["retains_current"] else "manual-model-handoff",
                            selected["environment"])
        primary_guidance = model["why"]
    native_eligible = any(row["environment"] == native and row["eligible"] for host, rows in placement.items()
                          if host == current["host"] or analysis["deterministic"] for row in rows)
    current_model = models.configured(cfg, current["host"], current["model"])
    insufficient = bool(current_model and (
        models.constraints(current_model, analysis) or native and
        models.model_status(current_model, current["host"], environments[native])[0] == "blocked"
    ))
    if analysis["deterministic"] and (native_eligible or not workload_is_explicit(requirements)):
        strategy, primary_guidance = "deterministic", "Use local deterministic tools"
    elif not selected and (insufficient or workload_is_explicit(requirements) and not native_eligible
                           or current["host"] and current["host"] not in cfg["project"]["providers"]):
        strategy, target = "blocked", None
        primary_guidance = "Resolve the missing native capability, model evidence or placement before execution"
    if specialist["state"] == "justified" and strategy != "blocked":
        chosen = "reviewed-specialist-handoff"
    else:
        chosen = strategy
    return {
        "strategy": chosen, "task": analysis, "parent": parent_id,
        "parent_plan_fingerprint": workspace.digest(parent["plan"]) if parent and parent.get("plan") else None,
        "parent_plan_event_fingerprint": plan_event_fingerprint(parent) if parent and parent.get("plan") else None,
        "model": model, "current": current, "environment": {"selected": target, "repository": identity,
                       "placement": placement, "prerequisite": problem},
        "primary": {"strategy": strategy, "reason": primary_guidance,
                    "conditional": not selected and strategy == "current-session"},
        "specialist": specialist, "history": {"reference_ids": historical, "comparison": comparison,
                                               "operator_override": data.get("ignore_history", False)},
        "alternatives": [
            {"strategy": "current-session", "reason": primary_guidance if strategy == "current-session" else
             "Use the active session where it meets the recorded constraints"},
            {"strategy": "focused-local-evidence", "reason": "Retrieve scoped evidence before escalating difficulty"},
            {"strategy": "manual-model-handoff", "eligible": bool(any(not row["retains_current"] for row in model["eligible"]))},
            {"strategy": "reviewed-specialist-handoff", "assessment": specialist["state"]},
        ],
        "context": {"limit": budget, "requested_tokens_estimate": analysis["context_required"]
                    if {"context_tokens", "estimated_tokens"} - set(analysis["unknown"]) else None,
                    "observed_selected_context_estimate": observed_context,
                    "select": ["approved task scope", "source references", "acceptance and verification criteria"]},
        "verification": {"workflow_criteria": parent["criteria"] if parent else [],
                         "next": "Verify independently against acceptance criteria before counting an outcome"},
        "overhead": {"manual_launches": int(strategy == "manual-model-handoff") + int(chosen == "reviewed-specialist-handoff"),
                     "handoff_tokens_estimate": (specialist["request"]["context_tokens"] or None)
                     if chosen == "reviewed-specialist-handoff" else (analysis["context_required"] or None)
                     if strategy == "manual-model-handoff" else 0,
                     "reported_tokens": None, "requests": 0, "dispatches": 0},
        "authorization": {"recommendation": "read-only", "execution": "unchanged",
                          "delegation": "existing exact contract approval",
                          "paid_api": "separate exact API request approval"},
    }


def record(root, cfg, conn, key, data):
    decision = decide(root, cfg, conn, data)
    row = {"id": identifier(key), "project": cfg["project"]["id"], "at": now(), "input": data,
           "decision": decision, "digest": workspace.digest(decision)}
    return put(conn, RECOMMENDATION, key, row)


def delegation_request(root, cfg, conn, key, data):
    """Fill placement and scope from a recorded decision, leaving review evidence to the operator."""
    models.fields(data, "primary base inputs sources constraints acceptance verification deliverables blockers review depends_on",
                  "handoff")
    entry = required(conn, RECOMMENDATION, identifier(key))
    decision = entry["decision"]
    specialist = decision["specialist"]
    if decision["strategy"] != "reviewed-specialist-handoff":
        raise Error("Record an eligible specialist recommendation with an approved parent workflow")
    request = specialist["request"]
    return data | {
        "orchestration": key, "role": "specialist", "task_id": decision["parent"], "specialty": request["role"],
        "target": specialist["target"], "provider": specialist["host"], "objective": request["objective"],
        "requirements": request["requirements"], "scope": request["scope"],
        "context_budget": decision["context"]["limit"],
    }


def bind(root, cfg, conn, key, data):
    entry = required(conn, RECOMMENDATION, identifier(key))
    existing = entry["decision"]
    if entry["project"] != cfg["project"]["id"] or workspace.digest(existing) != entry["digest"]:
        raise Error("Recommendation does not match its recorded project or digest")
    current = decide(root, cfg, conn, entry["input"])
    if current["strategy"] != "reviewed-specialist-handoff" or current != existing:
        raise Error("Recommendation conditions changed. Record a fresh recommendation")
    fields = "primary base inputs sources constraints acceptance verification deliverables blockers review depends_on"
    material = delegation_request(root, cfg, conn, key, {f: data[f] for f in fields.split() if f in data})
    if material != data:
        raise Error("Delegation scope, context or placement differs from the recorded recommendation")
    if any((row.get("orchestration") or {}).get("id") == key for row in records(conn, coordination.KIND)):
        raise Error("This recommendation already has an assignment. Record a new recommendation for new work")
    data = existing["specialist"]["request"]
    available = existing["specialist"]["model"]
    candidate = models.configured(cfg, available["host"], available["model"]) if available else None
    link = {"id": key, "digest": entry["digest"], "effort": available["effort"] if available else None,
            "purpose": data["purpose"], "skill": data["canonical_skill"], "pointers": [],
            "model_fingerprint": workspace.digest(candidate) if candidate else None}
    return link, available


def focused_references(cfg, conn, spec, packet):
    remaining = spec["context_budget"] - knowledge.estimated_tokens(packet)
    if remaining < 100:
        return []
    candidates = []
    for ref in spec["sources"]:
        if match := re.fullmatch(r"aek:knowledge/([a-z0-9][a-z0-9-]{0,63})", ref):
            row = get(conn, "knowledge", match[1])
            if row and row["status"] == "validated" and row["kind"] in {"knowledge", "decision"}:
                # Rank explicitly supplied references. Only their opaque pointers are shared.
                candidates.append(("knowledge", row | {"reference": ref, "sources": []}))
    selected, _ = context_selection.selection(candidates, spec["objective"], None, cfg["project"]["id"],
                                              {"revision": spec["base"]}, 1, remaining, 5, ())
    return [item["source"] for item in selected]


def validate_link(contract):
    link = models.fields(contract["orchestration"], "id digest effort purpose skill pointers model_fingerprint",
                         "recommendation link")
    if set(link) != {"id", "digest", "effort", "purpose", "skill", "pointers", "model_fingerprint"}:
        raise Error("Incomplete orchestration recommendation link")
    identifier(link["id"])
    if (not isinstance(link["digest"], str) or not re.fullmatch(r"[0-9a-f]{64}", link["digest"])
            or contract["role"] != "specialist" or link["purpose"] not in tuple(PURPOSES)
            or link["skill"] not in tuple("aek-" + skill for skill in set(ROLES.values()) | {"technical-investigation"})
            or link["effort"] not in (None, *routing.EFFORTS)
            or bool(contract["model"]) != bool(link["effort"])):
        raise Error("Invalid orchestration recommendation link")
    if contract["model"]:
        routing.model_id(contract["model"])
        if not isinstance(link["model_fingerprint"], str) or not re.fullmatch(r"[0-9a-f]{64}", link["model_fingerprint"]):
            raise Error("Expected the exact model capability fingerprint")
    elif link["model_fingerprint"] is not None:
        raise Error("A model capability fingerprint requires a named model")
    pointers = knowledge.source_list(link["pointers"])
    if len(pointers) > 5 or any(pointer not in contract["sources"] for pointer in pointers):
        raise Error("Handoff pointers must reference approved evidence")


def check_handoff(cfg, conn, entry):
    target = get(conn, env.KIND, entry["target"]["id"])
    if not target or any(target.get(key) != entry["target"][key] for key in ("os", "kind", "resource_group")):
        raise Error("Refresh the approved target observation before supplying this handoff")
    current = target.get("repository", {})
    if any(current.get(key) != entry["target"]["repository"].get(key) for key in ("path", "identity", "git_common")):
        raise Error("The registered checkout differs from the approved target")
    claims = [row for row in coordination._resource_claims(conn)
              if not (row.get("id") == entry["id"] and row.get("state") in coordination.ACTIVE)]
    eligibility = env.rank([target], entry["project"], entry["requirements"], claims, entry["repository"])
    if eligibility["state"] == "blocked":
        raise Error("Approved placement is no longer eligible: " + ", ".join(eligibility["candidates"][0]["missing"]))
    model = models.configured(cfg, entry["provider"], entry["model"])
    if (not model or not model["available"] or model["billing"] != "included"
            or workspace.digest(model) != entry["orchestration"]["model_fingerprint"]
            or models.model_status(model, entry["provider"], target)[0] not in {"authenticated", "exercised"}):
        raise Error("Refresh model availability for the exact approved host or preview a new assignment")
