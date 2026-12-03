"""Bounded local observations of explicitly associated context operations."""

import json
import sqlite3
from collections import Counter
from datetime import UTC, datetime, timedelta

from aek.core import Error, Store, get, now, put, required
from aek.workspace import digest

KIND = "task-utilization"
MAX_OBSERVATIONS = 512
RETENTION_DAYS = 90
COUNTERS = ("items_retrieved", "items_selected", "selected_bytes", "selected_tokens_estimate",
            "items_deduplicated", "already_returned", "external_operations")


def scope(root, cfg):
    return digest([cfg["project"]["id"], str(root.resolve())])


def current_task(conn, cfg, key):
    task = get(conn, "workflow", key)
    if task and (task.get("contract") or {}).get("project", cfg["project"]["id"]) == cfg["project"]["id"]:
        return task
    return None


def enabled(cfg):
    return cfg.get("observability", {}).get("task_utilization", False)


def cutoff():
    return (datetime.now(UTC) - timedelta(days=RETENTION_DAYS)).isoformat()


def observation(root, cfg, key, task, operation, outcome, receipt, backend, metrics, elapsed, items=()):
    return {
        "schema": 1, "id": key, "project": cfg["project"]["id"], "scope": scope(root, cfg),
        "task": task, "operation": operation, "outcome": outcome, "receipt": receipt,
        "backend": backend, "at": now(), "elapsed_us": round(elapsed * 1_000_000),
        "metrics": {name: metrics[name] for name in COUNTERS if type(metrics.get(name)) is int},
        "items": sorted(set(items)),
    }


def record(conn, cfg, row):
    task = current_task(conn, cfg, row["task"])
    if not task or task["stage"] == "COMPLETE":
        return "task-unavailable"
    previous = get(conn, KIND, row["id"])
    if previous:
        if previous != row:
            raise Error("Utilization observation identity conflict")
        return "reused"
    put(conn, KIND, row["id"], row)
    conn.execute("DELETE FROM records WHERE kind=? AND json_extract(data, '$.at') <= ?", (KIND, cutoff()))
    conn.execute(
        "DELETE FROM records WHERE kind=? AND id IN "
        "(SELECT id FROM records WHERE kind=? ORDER BY json_extract(data, '$.at') DESC, id DESC "
        "LIMIT -1 OFFSET ?)",
        (KIND, KIND, MAX_OBSERVATIONS),
    )
    return "recorded"


def observe(conn, cfg, row):
    # Keep an optional recording failure local while preserving the receipt transaction.
    conn.execute("SAVEPOINT context_utilization")
    try:
        result = record(conn, cfg, row)
    except (Error, sqlite3.Error):
        conn.execute("ROLLBACK TO context_utilization")
        result = "recording-failed"
    conn.execute("RELEASE context_utilization")
    return result


def write(store: Store, cfg, row):
    try:
        with store.transaction() as conn:
            return observe(conn, cfg, row)
    except sqlite3.Error:
        return "recording-failed"


def report(root, cfg, conn, key):
    required(conn, "workflow", key)
    if current_task(conn, cfg, key) is None:
        raise Error("Selected task belongs to a different project")
    rows = (json.loads(data) for (data,) in conn.execute(
        "SELECT data FROM records WHERE kind=? AND json_extract(data, '$.scope')=? "
        "AND json_extract(data, '$.task')=? AND json_extract(data, '$.at')>?",
        (KIND, scope(root, cfg), key, cutoff()),
    ))
    totals, backends, outcomes, operations = Counter(), Counter(), Counter(), Counter()
    receipts = set()
    selected = set()
    repeated = 0
    elapsed_us = 0
    peak_context = None
    for row in rows:
        totals.update(row["metrics"])
        if row["backend"]:
            backends[row["backend"]] += 1
        outcomes[row["outcome"]] += 1
        operations[row["operation"]] += 1
        if row["receipt"]:
            receipts.add(row["receipt"])
        repeated += sum(item in selected for item in row["items"])
        selected.update(row["items"])
        elapsed_us += row["elapsed_us"]
        if (estimate := row["metrics"].get("selected_tokens_estimate")) is not None:
            peak_context = estimate if peak_context is None else max(peak_context, estimate)
    return {
        "project": cfg["project"]["id"], "task": key, "scope": scope(root, cfg), "enabled": enabled(cfg),
        "coverage": "instrumented explicitly associated context operations within local retention",
        "operations": dict(operations), "outcomes": dict(outcomes), "backends": dict(backends),
        "totals": dict(totals), "elapsed_ms": round(elapsed_us / 1000, 3) if operations else None,
        "unique_items": len(selected), "repeated_evidence_deliveries": repeated, "receipts": sorted(receipts),
        "largest_selected_context_estimate": peak_context,
        "origins": {"elapsed_ms": "framework-observed", "selected_tokens_estimate": "framework-estimated"},
        "native_session": None, "reported_provider_tokens": None,
        "retention": {"days": RETENTION_DAYS, "max_observations": MAX_OBSERVATIONS},
    }


def purge(root, cfg, conn):
    conn.execute("PRAGMA secure_delete=ON")
    return conn.execute(
        "DELETE FROM records WHERE kind=? AND json_extract(data, '$.scope')=?", (KIND, scope(root, cfg)),
    ).rowcount
