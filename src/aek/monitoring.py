"""Read-only, minimized projection of offline orchestration evidence."""
from __future__ import annotations

import json
import re
from collections import defaultdict

from aek import (
    development_lane,
    native_readonly,
    orchestration,
    scheduler,
    task_utilization,
    usage_observations,
    workflow_continuity,
)
from aek.core import Error, get, identifier
from aek.workspace import digest

VERSION = 1
EXTENSION_KIND = "monitor-extension-proof"
MAX_GRAPHS = 24
MAX_EXTENSIONS = 12
MAX_STREAMS = 48
RELATIVE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
PHASES = ("selected", "loaded", "invoked", "verified")
ORIGINS = ("operator-attested", "native-reported", "provider-reported")
EXTENSION_TIERS = ("synthetic-attested", "operator-attested")
COUNTERS = (
    "total_tokens", "input_tokens", "cached_input_tokens", "uncached_input_tokens", "cache_creation_tokens",
    "output_tokens", "reasoning_tokens", "tool_calls",
)
STATES = {"pending", "intent", "running", "unknown", "returned", "verified", "failed", "skipped"}
PARENT_STAGES = {
    "UNDERSTAND", "DIAGNOSE_OR_RESEARCH", "PLAN", "EXECUTE", "VERIFY", "REVIEW", "RECORD",
    "MODULE_COMPLETE", "COMPLETE", "BLOCKED",
}


def _safe(value):
    return value if isinstance(value, str) and RELATIVE_ID.fullmatch(value) else None


def _counter(value):
    return value if type(value) is int and 0 <= value <= 10**12 else None


def _hex(value):
    return isinstance(value, str) and bool(scheduler.HEX.fullmatch(value))


def _metrics(row, subset=False):
    values = {name: _counter(row.get(name)) for name in COUNTERS}
    incoming, cached, outgoing, reasoning, total = (
        values["input_tokens"], values["cached_input_tokens"], values["output_tokens"],
        values["reasoning_tokens"], values["total_tokens"],
    )
    if (subset and incoming is not None and cached is not None and cached > incoming
            or outgoing is not None and reasoning is not None and reasoning > outgoing
            or None not in (incoming, outgoing, total) and incoming + outgoing != total):
        return None
    values["uncached_input_tokens"] = (
        incoming - cached if subset and incoming is not None and cached is not None else None
    )
    return values


def _stream(rows):
    boundaries = defaultdict(list)
    for row in rows:
        mode = row["measurement"]["aggregation"]
        sequence = row["measurement"].get("sequence") if mode == "session-snapshot" else None
        if mode == "session-snapshot" and _counter(sequence) is None:
            continue
        key = (1, 0) if mode == "session-final" else (0, sequence)
        boundaries[key].append((row["metrics"], row["measurement"].get("cached_input_subset") is True))
    maximum, selected = {}, None
    excluded = 0
    for boundary, alternatives in sorted(boundaries.items()):
        values = _metrics(*alternatives[0])
        if (values is None or any(_metrics(*row) != values for row in alternatives[1:])
                or any(value is not None and value < maximum.get(name, 0)
                       for name, value in values.items())):
            excluded += len(alternatives)
            continue
        maximum.update({name: value for name, value in values.items() if value is not None})
        selected = boundary, values
    return selected, excluded


def _usage(root, cfg, conn, workflow):
    if workflow is None:
        return {"scope": "workflow-only", "coverage": "unavailable", "streams": [], "excluded": 0,
                "streams_omitted": False, "native_run_verified": False, "billable_cost": None}
    scope = task_utilization.scope(root, cfg)
    groups, excluded = defaultdict(list), 0
    for row in usage_observations.records(conn, usage_observations.KIND):
        meta = row.get("measurement", {})
        if row.get("scope") != scope or meta.get("task") != workflow:
            continue
        identity = row.get("provider"), meta.get("session"), meta.get("origin")
        if (meta.get("assignment") is not None or meta.get("parent_session") is not None
                or meta.get("coverage") != "self" or meta.get("aggregation") not in usage_observations.SESSION
                or identity[2] not in ORIGINS or not all(_safe(value) for value in identity)
                or not isinstance(row.get("metrics"), dict)):
            excluded += 1
            continue
        groups[identity].append(row)
    streams = []
    for identity, rows in sorted(groups.items()):
        chosen, rejected = _stream(rows)
        excluded += rejected
        if chosen is None:
            continue
        (final, sequence), values = chosen
        streams.append({
            "stream": "stream-" + digest([scope, workflow, identity])[:12],
            "origin": identity[2], "provenance": "imported-attestation-not-run-proof",
            "observation": "declared-final" if final else "latest-cumulative-snapshot",
            "sequence": None if final else sequence, "metrics": values,
            "provider_tools": "unavailable" if values["tool_calls"] is None else "reported",
        })
    return {
        "scope": "workflow-only", "coverage": "partial" if streams else "unavailable", "streams": streams[:MAX_STREAMS],
        "excluded": excluded, "streams_omitted": len(streams) > MAX_STREAMS, "native_run_verified": False, "billable_cost": None,
    }


def _records(conn, kind, match=None, key=None, limit=None):
    sql, values = "SELECT data FROM records WHERE kind=?", [kind]
    if match:
        sql += " AND json_extract(data, ?)=?"
        values.extend((match, key))
    sql += " ORDER BY id"
    if limit is not None:
        sql += " LIMIT ?"
        values.append(limit)
    return [json.loads(data) for (data,) in conn.execute(sql, values)]


def _extension_proofs(rows, graph, node, attempt, seen):
    proofs = defaultdict(dict)
    checks = {
        "graph": graph["graph"]["id"], "node": node, "attempt": attempt["attempt"],
        "launch_id": attempt["launch_id"], "approval_digest": graph["review"]["approval_digest"],
    }
    for row in rows:
        name, phase, tier = row.get("extension"), row.get("stage"), row.get("tier")
        evidence, reviewer = row.get("evidence_sha256"), row.get("review_sha256")
        if (any(row.get(key) != value for key, value in checks.items())
                or not _safe(name) or phase not in PHASES or tier not in EXTENSION_TIERS
                or not _hex(evidence) or not _hex(reviewer) or evidence == reviewer):
            continue
        proofs[name].setdefault(phase, set()).add((tier, evidence, reviewer))
    result = []
    for name, stages in sorted(proofs.items())[:MAX_EXTENSIONS]:
        labels = {}
        for phase in PHASES:
            captured = stages.get(phase, set())
            labels[phase] = ("unknown" if not captured else "conflicting" if len(captured) != 1
                             else next(iter(captured))[0])
        if labels["verified"] in EXTENSION_TIERS and any(
            labels[phase] != labels["verified"] for phase in ("selected", "loaded", "invoked")
        ):
            labels["verified"] = "insufficient-chain"
        result.append({
            "extension": name, "freshness": seen, "stages": labels,
            "independent_native_verification": "not-observed",
        })
    return result


def _graph_freshness(root, cfg, conn, row, repository, task):
    binding = row["graph"]["binding"]
    if repository.get("state") != "observed" or task is None:
        return "unknown"
    if repository != binding["source"]:
        return "stale"
    different_module = scheduler.workflow_modules.current(task["contract"]) != binding["module"]
    if (row["state"] == "finished" and (task["stage"] != "EXECUTE" or different_module)
            and any(digest(entry) == binding["plan_event"] for entry in task["history"] if entry["event"] == "plan")):
        return "historical"
    if task["stage"] == "BLOCKED" and orchestration.plan_event_fingerprint(task) == binding["plan_event"]:
        return "blocked"
    try:
        scheduler._pin(root, conn, cfg["project"]["id"], row)
    except (Error, OSError):
        return "stale"
    return "current"


def _empty_metrics():
    return dict.fromkeys(COUNTERS)


def _attempt(conn, graph, node, attempt, state, proof_rows, freshness):
    ref = attempt.get("fixture_adapter")
    fixture = get(conn, native_readonly.KIND, ref) if ref else None
    identity = (graph["graph"]["id"], node, attempt["attempt"], attempt["launch_id"])
    bound = fixture.get("binding", {}) if fixture else {}
    exact = identity == tuple(bound.get(key) for key in ("graph", "node", "attempt", "launch_id"))
    if not exact:
        fixture = None
    metrics = _empty_metrics()
    if fixture and isinstance(fixture.get("last_usage"), dict):
        counters = fixture["last_usage"]
        metrics = _metrics({
            "total_tokens": counters.get("total"), "input_tokens": counters.get("input"),
            "cached_input_tokens": counters.get("cached_input"), "output_tokens": counters.get("output"),
            "reasoning_tokens": counters.get("reasoning"),
        }, subset=True) or _empty_metrics()
    stop = (fixture or {}).get("stop_observation", {})
    reason = stop.get("reason") if stop.get("reason") in ("normal", "cancelled", "deadline", "parent-death", "pre-ack") else None
    scope = "synthetic-empty" if fixture and fixture["scope_state"] == "synthetic-empty" else "unverified"
    try:
        clock = native_readonly._time_state(fixture) if fixture else "not-applicable"
    except (Error, OSError):
        clock = "clock-unverified"
    state = state if state in STATES else "unknown"
    return {
        "attempt": _counter(attempt["attempt"]), "state": state, "freshness": freshness,
        "tier": "synthetic-fixture" if fixture else "unavailable" if ref else "synthetic-scheduler",
        "capture": "partial" if exact and any(value is not None for value in metrics.values()) else "unavailable",
        "usage": metrics, "provider_tools": "unavailable",
        "deadline": clock, "scope": scope, "cancel_reason": reason,
        "direct_child_reaped": fixture["direct_child_reaped"] if fixture and
        type(fixture.get("direct_child_reaped")) is bool else None,
        "native_whole_scope_verified": False,
        "extensions": _extension_proofs(proof_rows, graph, node, attempt, freshness),
    }


def _workflow_policy(parent):
    selection = (parent.get("plan") or {}).get("execution_discipline") if parent else None
    lane = selection.get("lane") if isinstance(selection, dict) else None
    scoped = bool((parent or {}).get("contract", {}).get("execution_discipline_policy"))
    return {
        "extension": "superpowers", "standard": "required-for-scoped-software-implementation",
        "applies_to_current_workflow": scoped,
        "lane": lane if lane in (development_lane.NATIVE, development_lane.DEGRADED) else None,
        "selection": "recorded-policy-selection" if lane in (development_lane.NATIVE, development_lane.DEGRADED) else "unknown",
        "loaded": "unknown", "invoked": "unknown", "verified": "unknown",
        "note": "Policy and discovery are not behavioral evidence.",
    }


def _graph(root, cfg, conn, row, repository):
    graph = row["graph"]
    binding = graph["binding"]
    parent = task_utilization.current_task(conn, cfg, binding["workflow"])
    scope = _graph_freshness(root, cfg, conn, row, repository, parent)
    evidence = _records(conn, EXTENSION_KIND, "$.graph", graph["id"], 1000)
    held = dict.fromkeys(graph["slots"], 0)
    definitions = {node["id"]: node for node in graph["nodes"]}
    nodes = []
    for key, slot in sorted(row["nodes"].items()):
        definition = definitions[key]
        state = slot["state"] if slot["state"] in STATES else "unknown"
        if state in scheduler.ACTIVE:
            held[definition["role"]] += 1
        attempts = slot["attempts"]
        positive = bool(attempts) and state != "pending"
        latest = len(attempts) - 1 if positive else None
        history = [
            _attempt(conn, row, key, attempt, attempt["state"], evidence, "historical")
            for index, attempt in enumerate(attempts) if index != latest
        ]
        current = _attempt(conn, row, key, attempts[latest], state, evidence, scope) if latest is not None else {
            "attempt": None, "state": state, "freshness": scope, "tier": "unavailable",
            "capture": "unavailable", "usage": _empty_metrics(), "provider_tools": "unavailable",
            "deadline": "not-applicable", "scope": "unverified", "cancel_reason": None,
            "direct_child_reaped": None, "native_whole_scope_verified": False, "extensions": [],
        }
        nodes.append({"id": _safe(key), "role": definition["role"] if definition["role"] in held else None, "required": definition["required"],
                      "active": state in scheduler.ACTIVE, "current": current, "history": history})
    state = ("verified" if row["state"] == "finished" else "blocked" if scope in {"blocked", "stale", "unknown"}
             or any(node["current"]["state"] == "unknown" or
                    (node["current"]["state"] == "failed" and node["required"]) for node in nodes)
             else "open")
    return {
        "id": _safe(graph["id"]), "workflow": _safe(binding["workflow"]), "module": _safe(binding["module"]),
        "phase": "offline-scheduler-and-fixture-transport", "freshness": scope, "state": state,
        "parent_stage": parent["stage"] if parent and parent["stage"] in PARENT_STAGES else None,
        "capacity": {role: {"limit": count, "held": held[role], "available": max(0, count - held[role])}
                     for role, count in graph["slots"].items()},
        "capture": "partial", "nodes": nodes, "superpowers": _workflow_policy(parent),
        "workflow_usage": _usage(root, cfg, conn, binding["workflow"]),
    }


def report(root, cfg, conn, graph=None, workflow=None):
    if graph is not None:
        row = get(conn, scheduler.KIND, identifier(graph))
        candidates = [row] if row else []
    elif workflow is not None:
        candidates = _records(conn, scheduler.KIND, "$.graph.binding.workflow", identifier(workflow), MAX_GRAPHS + 1)
    else:
        candidates = _records(conn, scheduler.KIND, limit=MAX_GRAPHS + 1)
    candidates = [row for row in candidates if row["graph"]["binding"]["project"] == cfg["project"]["id"]]
    repository = workflow_continuity._repository(root) if candidates else {}
    data = [_graph(root, cfg, conn, row, repository) for row in candidates[:MAX_GRAPHS]]
    parent = task_utilization.current_task(conn, cfg, workflow) if workflow else None
    return {
        "schema": VERSION, "scope": "read-only-local-attestations",
        "capture": "partial" if data or parent else "unavailable", "graphs": data,
        "graphs_omitted": len(candidates) > MAX_GRAPHS,
        "native_terminal": "unqualified", "native_whole_scope": "unverified", "billing": "unavailable",
        "workflow_policy": _workflow_policy(parent) if parent and not data else None,
        "workflow_usage": _usage(root, cfg, conn, workflow) if parent and not data else None,
    }
