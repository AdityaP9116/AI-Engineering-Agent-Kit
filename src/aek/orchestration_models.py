"""Native model evidence and deterministic capability analysis."""

from aek import environment_registry as env
from aek import routing, workspace
from aek.core import Error, identifier

OBSERVATIONS = {
    "documented": "configured", "host-metadata": "discoverable",
    "authenticated": "callable", "exercised": "live-verified", "blocked": "blocked",
}
STATES = {verification: observation for observation, verification in OBSERVATIONS.items()}


def fields(data, allowed, label):
    if not isinstance(data, dict) or set(data) - set(allowed.split()):
        raise Error(f"Invalid {label} fields")
    return data


def model_key(model, host, task_host):
    # Exact configuration and executable version. Refreshed observations discard prior checks.
    return "model:" + workspace.digest([model, host, task_host.get("tools", {}).get(host, {})])[:40]


def declared_models(cfg):
    rows = routing.registry(cfg.get("models", []))
    if len(rows) > 128:
        raise Error("Select at most 128 configured model entries")
    return rows


def model_status(model, host, target):
    check = target.get("verification", {}).get(model_key(model, host, target), {})
    if not check:
        return "configured", None
    state = STATES[check["state"]]
    evidence = {key: check[key] for key in ("at", "provenance", "evidence")}
    if not env.fresh(target) or not env.fresh({"verified_at": check["at"]}):
        return "stale", evidence | {"previous_state": state}
    return state, evidence


def observe(cfg, conn, target, host, key, data):
    fields(data, "state evidence", "model observation")
    if target["project"] != cfg["project"]["id"] or host not in cfg["project"]["providers"]:
        raise Error("Use an environment and native host registered for this project")
    row = next((m for m in declared_models(cfg) if m["id"] == routing.model_id(key)
                and m["provider"] == routing.PROVIDERS[host]), None)
    if not row:
        raise Error("Configure the exact provider model first")
    supplied = data.get("state")
    state = OBSERVATIONS.get(supplied) if isinstance(supplied, str) else None
    if not state:
        raise Error("Use documented, host-metadata, authenticated, exercised or blocked")
    if state in {"discoverable", "callable", "live-verified"} and (
        target.get("tools", {}).get(host, {}).get("state") != "callable"
    ):
        raise Error("Refresh the environment with a callable native host first")
    capability = model_key(row, host, target)
    updated = env.verify(conn, target["id"], {
        "capability": capability, "state": state, "evidence": data.get("evidence"),
    })
    return {"environment": target["id"], "host": host, "model": key, "state": data["state"],
            "verification": updated["verification"][capability]}


def analyze(supplied, parent=None, effort=None):
    fields(supplied, "category complexity ambiguity novelty risk context_tokens estimated_tokens tools "
           "previous_failures independent_specialties domain verification", "task")
    extras = {key: supplied[key] for key in ("domain", "verification") if key in supplied}
    for key, choices in {
        "domain": ("general", "python", "cuda", "scientific", "rtl", "robotics", "security", "documentation"),
        "verification": ("standard", "numerical", "reproducibility", "security"),
    }.items():
        if key in extras and extras[key] not in choices:
            raise Error(f"Unknown task {key}")
    observations = parent["task"] if parent else {}
    overrides = {k: v for k, v in supplied.items() if k not in extras}
    task = routing.task_profile(observations | overrides)
    if any(len(task[key]) > 12 for key in ("tools", "independent_specialties")):
        raise Error("Limit the task to 12 tools or specialty signals")
    for key in ("tools", "independent_specialties"):
        for value in task[key]:
            env.bounded_text(value, key, 100)
    failures = sum(parent["failures"].values()) if parent else 0
    task["previous_failures"] = max(task["previous_failures"], failures)
    declared = parent.get("task_declared") if parent else []
    provenance = {
        key: "workflow-origin-unknown" if declared is None else
        "workflow-declared" if key in declared else "default"
        for key in task
    }
    provenance.update({k: "supplied" for k in supplied})
    if failures and failures == task["previous_failures"]:
        provenance["previous_failures"] = "workflow-verification-history"
    task.update(extras)
    uncertainty = task["ambiguity"] == 3
    advanced_checks = task.get("verification") in {"numerical", "reproducibility", "security"}
    substantive = task["category"] in {"architecture", "research", "review"}
    difficulty = max(task["complexity"], task["risk"], min(task["novelty"], 2))
    if advanced_checks or task["previous_failures"] >= 2 or (substantive and task["novelty"] == 3):
        difficulty = 3
    target = ("LIGHTWEIGHT", "STANDARD", "ADVANCED")[difficulty - 1]
    if "vision" in task["tools"]:
        target = "VISUAL_OR_SPECIALIZED"
    desired = effort or routing.EFFORTS[difficulty - 1]
    if desired not in routing.EFFORTS:
        raise Error("Choose low, medium, high or xhigh reasoning effort")
    caution = []
    if uncertainty:
        caution.append("Clarify the scope and acceptance criteria before escalating.")
    if task["previous_failures"] >= 2:
        caution.append("Re-diagnose using new evidence before repeating an approach.")
    if advanced_checks:
        caution.append("Use independent evidence for the requested verification.")
    observed_fields = {"context_tokens", "estimated_tokens", "tools", "previous_failures", "independent_specialties"}
    unknown = {key for key in observed_fields if provenance[key] in {"default", "workflow-origin-unknown"}}
    return {"profile": task, "provenance": provenance, "difficulty": difficulty, "target_tier": target,
            "effort": desired, "effort_source": "operator override" if effort else "deterministic heuristic",
            "deterministic": task["category"] == "mechanical" and difficulty == 1 and not task["tools"],
            "context_required": max(task["estimated_tokens"], task["context_tokens"]),
            "unknown": sorted(unknown | ({"domain", "verification"} - extras.keys())), "cautions": caution}


def configured(cfg, host, model):
    return next((row for row in declared_models(cfg) if row["id"] == model
                 and row["provider"] == routing.PROVIDERS.get(host)), None)


def current_session(data):
    data = fields(data, "host model environment", "current session")
    host = data.get("host")
    if host is not None and host not in env.AGENTS:
        raise Error("Choose the Codex or Claude Code current host")
    if data.get("model") is not None and host is None:
        raise Error("Identify the host for the current model")
    return {
        "host": host, "model": routing.model_id(data["model"]) if data.get("model") is not None else None,
        "environment": identifier(data["environment"]) if data.get("environment") is not None else None,
    }


def constraints(model, analysis):
    minimum = analysis["target_tier"]
    actual = model["tier"]
    missing = []
    if not model["available"]:
        missing.append("Model is disabled in project configuration")
    if model["billing"] != "included":
        missing.append("Additional or unknown billing requires separate review")
    if minimum == "VISUAL_OR_SPECIALIZED":
        sufficient = actual == minimum
    else:
        sufficient = actual != "VISUAL_OR_SPECIALIZED" and routing.TIERS.index(actual) >= routing.TIERS.index(minimum)
    if not sufficient:
        missing.append(f"Capability tier {minimum}")
    if model["context"] < analysis["context_required"]:
        missing.append("Required model context capacity")
    absent = sorted(set(analysis["profile"]["tools"]) - set(model["tools"]))
    if absent:
        missing.append("Model tools: " + ", ".join(absent))
    return missing


def selection(cfg, analysis, placements, environments, current, prefer_current, context_budget):
    candidates, blocked = [], []
    configured = declared_models(cfg)
    for model in configured:
        host = next((h for h, p in routing.PROVIDERS.items() if p == model["provider"]), None)
        label = {"model": model["id"], "host": host, "provider": model["provider"],
                 "tier": model["tier"], "billing": model["billing"]}
        missing = constraints(model, analysis)
        if host not in cfg["project"]["providers"]:
            missing.append("Provider is outside the project's native hosts")
        eligible = placements.get(host, [])
        # Supply placement failures separately rather than multiplying them for every model.
        if not any(row["eligible"] for row in eligible):
            missing.append("Compatible recorded environment for this host")
        if missing:
            blocked.append(label | {"reasons": missing, "availability": "configured"})
            continue
        effort = min(model["efforts"], key=lambda v: (abs(routing.EFFORTS.index(v) -
                     routing.EFFORTS.index(analysis["effort"])), routing.EFFORTS.index(v)))
        for placement in eligible:
            if not placement["eligible"]:
                continue
            key = placement["environment"]
            state, evidence = model_status(model, host, environments[key])
            labeled = label | {"environment": key, "availability": state, "verification": evidence}
            if state not in {"authenticated", "exercised"}:
                blocked.append(labeled | {"reasons": ["Fresh authenticated availability on this exact host"]})
                continue
            retain = (key, host, model["id"]) == (current["environment"], current["host"], current["model"])
            if not retain and analysis["context_required"] > context_budget:
                blocked.append(labeled | {"reasons": ["Compact the transfer within the project context ceiling"]})
                continue
            candidates.append(labeled | {"effort": effort, "score": placement["score"], "retains_current": retain,
                                        "host_effort_adjusted": effort != analysis["effort"]})
    candidates.sort(key=lambda row: (prefer_current and not row["retains_current"],
                    abs(routing.EFFORTS.index(row["effort"]) - routing.EFFORTS.index(analysis["effort"])),
                    row["environment"] != current["environment"], routing.TIERS.index(row["tier"]),
                    -row["score"], row["host"], row["model"], row["environment"]))
    chosen = next(iter(candidates), None)
    notes = ([] if configured else ["Configure native model capability records or use the current session."])
    return {"selected": chosen, "eligible": candidates[:16], "blocked": blocked[:16],
            "eligible_count": len(candidates), "blocked_count": len(blocked), "notes": notes}
