"""Explicit metadata imports and coverage-aware local usage accounting."""

from collections import Counter, defaultdict

from aek import routing, task_utilization
from aek.core import Error, get, identifier, put, records
from aek.workspace import digest

KIND = "usage-observation"
METRICS = ("input_tokens", "cached_input_tokens", "output_tokens", "tool_calls", "delegations",
           "reasoning_tokens", "cache_creation_tokens", "context_window_tokens", "elapsed_ms",
           "total_tokens", "retries", "reported_billed_cost_microusd")
ADDITIVE = set(METRICS) - {"context_window_tokens"}
ORIGINS = {"provider-reported", "native-reported", "operator-attested"}
AGGREGATIONS = {"delta", "turn-total", "session-snapshot", "session-final", "unknown"}
SESSION = {"session-snapshot", "session-final"}
MAX_RECORDS = 4096
CODEX_FIELDS = {
    "inputTokens": "input_tokens", "cachedInputTokens": "cached_input_tokens", "outputTokens": "output_tokens",
    "reasoningOutputTokens": "reasoning_tokens", "cacheWriteInputTokens": "cache_creation_tokens",
    "totalTokens": "total_tokens",
}


def codex_snapshot(data):
    """Normalize one redacted usage notification from the pinned native schema."""
    if set(data) - {"provider", "source", "notification", "sequence", "task", "assignment", "parent_session", "coverage"}:
        raise Error("Supply one Codex usage notification with its source and ordering metadata")
    notification = data.get("notification")
    if (not isinstance(notification, dict) or set(notification) - {"method", "params", "jsonrpc"}
            or notification.get("jsonrpc", "2.0") != "2.0"
            or notification.get("method") != "thread/tokenUsage/updated"):
        raise Error("Expected a Codex thread/tokenUsage/updated notification")
    params = notification.get("params")
    if not isinstance(params, dict) or set(params) != {"threadId", "turnId", "tokenUsage"}:
        raise Error("Invalid Codex usage notification parameters")
    usage = params["tokenUsage"]
    if not isinstance(usage, dict) or set(usage) - {"total", "last", "modelContextWindow"}:
        raise Error("Invalid Codex usage breakdown")
    for name in ("total", "last"):
        row = usage.get(name)
        if (not isinstance(row, dict) or not CODEX_FIELDS.keys() - {"cacheWriteInputTokens"} <= row.keys()
                or set(row) - CODEX_FIELDS.keys()
                or any(type(value) is not int or not 0 <= value <= 10**12 for value in row.values())):
            raise Error("Invalid Codex usage counters")
    meta = {key: data[key] for key in ("sequence", "task", "assignment", "parent_session", "coverage") if key in data}
    session, turn = identifier(params["threadId"]), identifier(params["turnId"])
    return {
        "provider": data.get("provider"), "source": data.get("source"),
        "measurement": meta | {
            "origin": "native-reported", "aggregation": "session-snapshot", "session": session, "turn": turn,
            "event": digest([session, turn, meta.get("sequence"), usage["total"], usage.get("modelContextWindow")]),
        },
        **{CODEX_FIELDS[key]: value for key, value in usage["total"].items()},
        "context_window_tokens": usage.get("modelContextWindow"),
    }


def measurement(data):
    if not isinstance(data, dict) or set(data) - {
        "origin", "aggregation", "event", "session", "turn", "sequence", "task", "assignment",
        "model", "reasoning", "cached_input_subset", "coverage", "parent_session",
    }:
        raise Error("Unsupported fields in the usage measurement")
    origin, aggregation = data.get("origin"), data.get("aggregation")
    if not isinstance(origin, str) or origin not in ORIGINS:
        raise Error("State an explicit usage measurement origin")
    if not isinstance(aggregation, str) or aggregation not in AGGREGATIONS:
        raise Error("State an explicit usage aggregation")
    coverage = data.get("coverage", "unknown")
    if coverage not in ("unknown", "self", "includes-specialists"):
        raise Error("Unsupported usage coverage")
    identity = {name: identifier(data[name]) if data.get(name) is not None else None
                for name in ("session", "turn", "task", "assignment", "parent_session")}
    if aggregation in SESSION | {"turn-total"} and not identity["session"]:
        raise Error("Cumulative usage requires a native session reference")
    if aggregation == "turn-total" and not identity["turn"]:
        raise Error("Turn totals require a native turn reference")
    sequence = data.get("sequence")
    if aggregation == "session-snapshot" and (type(sequence) is not int or not 0 <= sequence <= 10**12):
        raise Error("A cumulative snapshot needs a nonnegative source sequence")
    if aggregation != "session-snapshot" and sequence is not None:
        raise Error("Sequence applies only to cumulative snapshots")
    subset = data.get("cached_input_subset")
    if subset is not None and type(subset) is not bool:
        raise Error("Cached input subset must be boolean when known")
    reasoning = data.get("reasoning")
    if reasoning is not None and reasoning not in routing.EFFORTS:
        raise Error("Unsupported reported reasoning effort")
    if identity["parent_session"] and (
        not identity["session"] or identity["session"] == identity["parent_session"] or not identity["assignment"]
        or coverage == "includes-specialists"
    ):
        raise Error("A parent session requires a distinct specialist session without aggregate child coverage")
    if coverage == "includes-specialists" and aggregation not in SESSION:
        raise Error("Aggregate specialist coverage applies to cumulative session totals")
    return identity | {
        "origin": origin, "aggregation": aggregation, "event": identifier(data.get("event")),
        "sequence": sequence, "coverage": coverage, "cached_input_subset": subset, "reasoning": reasoning,
        "model": routing.model_id(data["model"]) if data.get("model") is not None else None,
    }


def record(root, cfg, conn, value, data):
    provenance = measurement(data["measurement"])
    project = cfg["project"]["id"]
    task, assignment = provenance["task"], provenance["assignment"]
    if task and task_utilization.current_task(conn, cfg, task) is None:
        raise Error("Usage task must belong to this project checkout")
    if assignment:
        from aek.coordination import KIND as assignment_kind

        row = get(conn, assignment_kind, assignment)
        if not task or not row or row["project"] != project or row["task_id"] != task:
            raise Error("Usage assignment must match the task and project checkout")
    scope = task_utilization.scope(root, cfg)
    provider, session = value["provider"], provenance["session"]
    event_id = digest([scope, provider, session, provenance["event"]])
    totals = {}
    for key in METRICS:
        number = data.get(key)
        if number is not None:
            if type(number) is not int or not 0 <= number <= 10**12:
                raise Error(f"{key} must be a nonnegative bounded integer or null")
            totals[key] = number
    subset = provenance["cached_input_subset"]
    if subset and {"input_tokens", "cached_input_tokens"} <= totals.keys():
        if totals["cached_input_tokens"] > totals["input_tokens"]:
            raise Error("Cached input tokens cannot exceed total input tokens when a subset")
        totals["uncached_input_tokens"] = totals["input_tokens"] - totals["cached_input_tokens"]
    result = {**value, "schema": 1, "scope": scope, "project": project,
              "measurement": provenance, "metrics": totals}
    current = records(conn, KIND)
    for row in current:
        if row["scope"] != scope:
            continue
        old = row["measurement"]
        if row["id"] == value["id"] or digest([scope, row["provider"], old["session"], old["event"]]) == event_id:
            comparable = {"scope", "provider", "source", "measurement", "metrics"}
            if all(row[k] == result[k] for k in comparable):
                return row | {"reused": True}
            raise Error("Conflicting usage import for this record or source event")
        if session and (row["provider"], old["session"]) == (provider, session):
            if any(old[k] != provenance[k] for k in ("task", "assignment", "coverage", "parent_session")):
                raise Error("Session usage attribution conflicts with an existing observation")
            same_boundary = (
                old["aggregation"] == provenance["aggregation"] and provenance["aggregation"] in SESSION | {"turn-total"}
                and old["sequence"] == provenance["sequence"]
                and (old["aggregation"] in SESSION or old["turn"] == provenance["turn"])
            )
            if same_boundary and (old != provenance | {"event": old["event"]} or row["metrics"] != totals):
                raise Error("Conflicting usage at the same accumulation boundary")
            if old["aggregation"] in SESSION and provenance["aggregation"] in SESSION and not same_boundary:
                before = old["sequence"] if old["sequence"] is not None else float("inf")
                after = provenance["sequence"] if provenance["sequence"] is not None else float("inf")
                earlier, later = (row["metrics"], totals) if before < after else (totals, row["metrics"])
                if any(earlier[k] > later[k] for k in ADDITIVE & earlier.keys() & later.keys()):
                    raise Error("Cumulative usage decreased across source order")
        if session and row["provider"] == provider and old["task"] != task and (
            old["session"] and old["session"] == provenance["parent_session"] or old["parent_session"] == session
        ):
            raise Error("Specialist usage cannot link to a parent session on a different task")
    if len(current) >= MAX_RECORDS:
        raise Error("Usage observation limit reached. Export needed metadata and clear observations")
    return put(conn, KIND, value["id"], result)


def report(conn, root, cfg, *, task=None):
    scope = task_utilization.scope(root, cfg)
    if task and task_utilization.current_task(conn, cfg, task) is None:
        raise Error("Usage task must belong to this project checkout")
    rows = [row for row in records(conn, KIND) if row["scope"] == scope
            and (task is None or row["measurement"]["task"] == task)]
    groups = defaultdict(list)
    for row in rows:
        meta = row["measurement"]
        groups[row["provider"], meta["session"], None if meta["session"] else row["id"]].append(row)
    totals, coverage, omitted = defaultdict(Counter), defaultdict(Counter), Counter()
    parent_coverage = {}
    for row in rows:
        meta = row["measurement"]
        if meta["aggregation"] in SESSION and meta["coverage"] != "self":
            parent_coverage[row["provider"], meta["session"]] = meta["coverage"]
    for (provider, _, _), group in groups.items():
        meta = group[0]["measurement"]
        coverage_type = parent_coverage.get((provider, meta["parent_session"]))
        if coverage_type:
            reason = "covered_specialist_rows" if coverage_type == "includes-specialists" else "uncertain_specialist_overlap"
            omitted[reason] += len(group)
            continue
        final = [row for row in group if row["measurement"]["aggregation"] == "session-final"]
        snapshots = [row for row in group if row["measurement"]["aggregation"] == "session-snapshot"]
        if final or snapshots:
            selected = final[:1] or [max(snapshots, key=lambda row: row["measurement"]["sequence"])]
        else:
            turns = {}
            selected = []
            for row in group:
                mode = row["measurement"]["aggregation"]
                if mode == "turn-total":
                    turns.setdefault(row["measurement"]["turn"], row)
                elif mode == "delta":
                    selected.append(row)
            if turns:
                selected = [row for row in selected if row["measurement"]["turn"]
                            and row["measurement"]["turn"] not in turns] + list(turns.values())
        omitted["overlapping_or_unknown_rows"] += len(group) - len(selected)
        for row in selected:
            origin = row["measurement"]["origin"]
            for name, value in row["metrics"].items():
                if name == "uncached_input_tokens" or name in ADDITIVE:
                    totals[origin][name] += value
                    coverage[origin][name] += 1
    observations = sorted(rows, key=lambda row: (row["recorded_at"], row["id"]), reverse=True)[:20] if task else []
    return {
        "task": task, "records": len(rows), "by_origin": {
            origin: {"known_totals": dict(totals[origin]), "observations_per_metric": dict(coverage[origin])}
            for origin in sorted(totals)
        }, "excluded": dict(omitted), "observations": observations if task else None,
        "observations_omitted": len(rows) - len(observations) if task else None,
        "qualification": "explicitly imported metadata; provenance supplied with the receipt",
    }


def purge(root, cfg, conn):
    conn.execute("PRAGMA secure_delete=ON")
    return conn.execute(
        "DELETE FROM records WHERE kind=? AND json_extract(data, '$.scope')=?", (KIND, task_utilization.scope(root, cfg)),
    ).rowcount
