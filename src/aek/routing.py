"""Capability-based recommendations without dispatching model calls."""

import re

from aek.core import MODES, Error, line, strings

TIERS = ("LIGHTWEIGHT", "STANDARD", "ADVANCED", "FRONTIER", "VISUAL_OR_SPECIALIZED")
EFFORTS = ("low", "medium", "high", "xhigh")
CATEGORIES = {
    "mechanical", "implementation", "debugging", "architecture",
    "research", "review", "documentation",
}
PROVIDERS = {"codex": "openai", "claude": "anthropic"}


def model_id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,199}", value):
        raise Error("Expected a provider identifier using letters, digits or ._:/@+-")
    return value


def native_handoff(provider: str, model: str, effort: str) -> dict | None:
    """Return an argument vector for the user to review and launch."""
    model_id(model)
    if effort not in EFFORTS:
        raise Error("Unsupported reasoning effort")
    if provider == "openai":
        return {
            "host": "codex", "session_picker": "/model",
            "launch_argv": ["codex", "--model", model, "--config", f'model_reasoning_effort="{effort}"'],
        }
    if provider == "anthropic":
        return {
            "host": "claude", "session_picker": "/model",
            "launch_argv": ["claude", "--model", model, "--effort", effort],
        }
    return None


def registry(entries) -> list[dict]:
    if not isinstance(entries, list):
        raise Error("models must be an array of tables")
    seen = set()
    required = {"id", "provider", "tier", "efforts", "context", "tools", "available", "billing"}
    for model in entries:
        if not isinstance(model, dict) or not required <= set(model) <= required | {"api_available"}:
            raise Error("Model requires id, provider, tier, efforts, context, tools, available and billing")
        if "api_available" in model and type(model["api_available"]) is not bool:
            raise Error("api_available must be true or false")
        name = model_id(model["id"])
        provider = line(model["provider"], "Model provider")
        if (provider, name) in seen or model["tier"] not in TIERS:
            raise Error("Duplicate model or unknown capability tier")
        seen.add((provider, name))
        efforts = strings(model["efforts"], "Model efforts")
        if not efforts or set(efforts) - set(EFFORTS):
            raise Error("Model efforts must use low, medium, high or xhigh")
        strings(model["tools"], "Model tools")
        if type(model["context"]) is not int or model["context"] <= 0:
            raise Error("Model context must be a positive integer")
        if type(model["available"]) is not bool or model["billing"] not in (
            "included", "additional", "unknown"
        ):
            raise Error("Invalid model availability or billing")
    return entries


def task_profile(data: dict) -> dict:
    allowed = {
        "category", "complexity", "ambiguity", "novelty", "risk", "context_tokens",
        "estimated_tokens", "tools", "previous_failures", "independent_specialties",
    }
    if set(data) - allowed:
        raise Error("Unknown task routing fields")
    task = {
        "category": "implementation", "complexity": 2, "ambiguity": 1,
        "novelty": 1, "risk": 1, "context_tokens": 0, "estimated_tokens": 0,
        "tools": [], "previous_failures": 0, "independent_specialties": [],
    } | data
    if task["category"] not in CATEGORIES:
        raise Error("Unknown task category")
    for key in ("complexity", "ambiguity", "novelty", "risk"):
        if type(task[key]) is not int or not 1 <= task[key] <= 3:
            raise Error(f"{key} must be an integer from 1 to 3")
    for key in ("context_tokens", "estimated_tokens", "previous_failures"):
        if type(task[key]) is not int or task[key] < 0:
            raise Error(f"{key} must be a nonnegative integer")
    for key in ("tools", "independent_specialties"):
        task[key] = strings(task[key], key)
    return task


def recommend(
    data: dict, entries: list[dict], mode: str, *, host: str | None = None,
    current: str | None = None, allow_paid: bool = False, approval: str | None = None,
) -> dict:
    task = task_profile(data)
    entries = registry(entries)
    if mode not in MODES or (host is not None and host not in PROVIDERS):
        raise Error("Unknown execution mode or host")
    if task["category"] == "mechanical" and task["risk"] == 1 and not task["tools"]:
        return {"strategy": "deterministic", "specialists": [], "dispatches": 0}
    difficulty = max(task["complexity"], task["ambiguity"], task["risk"], task["novelty"])
    if task["previous_failures"] >= 2:
        difficulty = 3
    tier = ("LIGHTWEIGHT", "STANDARD", "ADVANCED")[difficulty - 1]
    if mode == "economy" and difficulty == 2:
        tier = "LIGHTWEIGHT"
    if mode == "deep-research" and task["category"] == "research" and difficulty == 3:
        tier = "FRONTIER"
    if "vision" in task["tools"]:
        tier = "VISUAL_OR_SPECIALIZED"
    index = TIERS.index(tier)
    effort = ("low", "medium", "high")[difficulty - 1]
    budget = max(task["context_tokens"], task["estimated_tokens"])
    eligible = [
        model for model in entries if model["available"]
        and (host is None or model["provider"] == PROVIDERS[host])
        and model["context"] >= budget and set(task["tools"]) <= set(model["tools"])
    ]
    if tier != "VISUAL_OR_SPECIALIZED":
        eligible = [model for model in eligible if model["tier"] != "VISUAL_OR_SPECIALIZED"]

    def score(model):
        rank = TIERS.index(model["tier"])
        return (
            rank < index, abs(rank - index), model["billing"] != "included",
            model["id"] != current, model["provider"], model["id"],
        )

    eligible.sort(key=score)
    ideal = next(iter(eligible), None)
    permitted = [
        model for model in eligible if model["billing"] == "included"
        or (model["billing"] == "additional" and allow_paid and approval and approval.strip())
    ]
    selected = next(iter(permitted), None)
    specialists = (
        list(dict.fromkeys(task["independent_specialties"]))[:MODES[mode]["specialists"]]
        if difficulty == 3 else []
    )
    result = {
        "strategy": "current-session",
        "target_tier": tier,
        "requested_effort": effort,
        "model": None,
        "blocked_model": ideal["id"] if ideal and ideal not in permitted else None,
        "specialists": specialists,
        "estimated_tokens": task["estimated_tokens"] or None,
        "dispatches": 0,
    }
    if selected:
        supported_effort = min(
            selected["efforts"], key=lambda value: abs(EFFORTS.index(value) - EFFORTS.index(effort))
        )
        result.update(
            strategy="current-session" if selected["id"] == current else "native-handoff",
            model=selected["id"], provider=selected["provider"], capability=selected["tier"],
            reasoning=supported_effort, billing=selected["billing"],
        )
        if result["strategy"] == "native-handoff":
            result["handoff"] = native_handoff(selected["provider"], selected["id"], supported_effort)
    return result
