"""Provenance-aware project records, handoffs and progressive retrieval."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from aek.core import (
    MODES,
    Error,
    get,
    identifier,
    line,
    now,
    project_path,
    put,
    records,
    redact,
    required,
    strings,
    web_url,
)

STATUSES = {"proposed", "in-progress", "validated", "rejected", "superseded", "unknown"}
RECORD_FIELDS = {
    "knowledge": (),
    "finding": ("confidence", "basis"),
    "decision": ("alternatives", "reversal_conditions"),
    "experiment": ("method", "baseline", "metric", "conditions", "safety_constraints"),
    "milestone": ("owner", "exit_criteria"),
}
WORDS = re.compile(r"[\w]+", re.UNICODE)
MAX_EVIDENCE_BYTES = 1_000_000


def reference(value: str) -> str:
    value = line(value, "Source reference")
    if value.startswith("https://"):
        return web_url(value)
    if value.startswith("doi:") and re.fullmatch(r"doi:10\.\d{4,9}/\S+", value):
        return value
    if re.fullmatch(r"(?:aek|git):[a-zA-Z0-9_./@#:-]+", value):
        return value
    raise Error("Use an HTTPS, doi:, aek: or git: source reference")


def source_list(values) -> list[str]:
    return list(dict.fromkeys(reference(value) for value in strings(values, "Sources")))


def snapshot(conn, data: dict) -> dict:
    keys = ("mission", "phase", "progress", "constraints", "blockers", "pointers")
    if set(data) != set(keys):
        raise Error("Snapshot fields are mission, phase, progress, constraints, blockers and pointers")
    record = {key: line(data[key], key) for key in keys[:3]}
    record |= {key: strings(data[key], key) for key in keys[3:5]}
    record["pointers"] = source_list(data["pointers"])
    record["updated_at"] = now()
    return put(conn, "snapshot", "current", record, replace=True)


def knowledge(conn, key: str, data: dict) -> dict:
    kind = line(data.get("kind"), "Kind")
    if kind not in RECORD_FIELDS:
        raise Error("Unknown knowledge record kind")
    state = line(data.get("status", "proposed"), "Status")
    if state not in STATUSES:
        raise Error("Unknown knowledge record status")
    sources = source_list(data.get("sources", []))
    if state == "validated" and not sources:
        raise Error("Validated records require a source")
    value = {
        "id": identifier(key), "kind": kind, "title": line(data.get("title"), "Title"),
        "summary": line(data.get("summary"), "Summary"), "status": state,
        "sources": sources, "related": strings(data.get("related", []), "Relationships"),
        "updated_at": now(),
    }
    value["topic"] = identifier(data.get("topic", key))
    value["details"] = {field: line(data.get(field), field) for field in RECORD_FIELDS[kind]}
    if kind == "finding" and value["details"]["basis"] not in {"theory", "empirical", "inference"}:
        raise Error("Finding basis must be theory, empirical or inference")
    if kind == "experiment" and state == "validated":
        value["details"]["result"] = line(data.get("result"), "Observed result")
    if kind == "experiment" and "result" in data:
        value["details"]["result"] = line(data["result"], "Observed result")
    if kind == "decision" and state == "validated":
        value["details"]["approved_by"] = line(data.get("approved_by"), "Decision approver")
    if kind == "decision" and "supersedes" in data:
        previous = required(conn, "knowledge", identifier(data["supersedes"]))
        if previous["kind"] != "decision" or state != "validated":
            raise Error("Superseding a decision requires a validated decision and an approver")
        if previous["status"] != "validated":
            raise Error("The previous decision must be validated")
        previous["status"] = "superseded"
        previous["updated_at"] = now()
        put(conn, "knowledge", previous["id"], previous, replace=True)
        value["related"].append(f"aek:knowledge/{previous['id']}")
    if type(data.get("critical", False)) is not bool:
        raise Error("critical must be boolean")
    value["critical"] = data.get("critical", False)
    return put(conn, "knowledge", key, value)


def handoff(conn, key: str, data: dict, *, root=None, project=None) -> dict:
    fields = ("completed", "modified_files", "tests", "decisions", "issues", "findings", "questions")
    if unknown := sorted(set(data) - {"task_id", "objective", "next_action", "sources", *fields}):
        names = ", ".join(json.dumps(name[:60]) for name in unknown)
        raise Error(f"Nothing was saved. A handoff has no field called {names}. Put each detail in one of the lists "
                    f"{', '.join(fields)}. The other fields are task_id, objective, next_action and sources")
    value = {
        "id": identifier(key), "kind": "handoff",
        "objective": line(data.get("objective"), "Objective"),
        "next_action": line(data.get("next_action"), "Next action"),
        "updated_at": now(), "sources": source_list(data.get("sources", [])),
        **{field: strings(data.get(field, []), field) for field in fields},
    }
    if data.get("task_id") is not None:
        task = required(conn, "workflow", identifier(data["task_id"]))
        value["task_id"] = task["id"]
        if root is not None:
            from aek.workflow_continuity import capture

            value["continuity"] = capture(root, project, task)
            if conn.execute(
                """SELECT 1 FROM records WHERE kind='handoff' AND json_extract(data, '$.task_id')=?
                   AND json_extract(data, '$.continuity.project')<>? LIMIT 1""", (task["id"], project),
            ).fetchone():
                raise Error("Task handoffs belong to a different project")
    value["title"] = value["objective"]
    value["summary"] = " ".join((*value["completed"], *value["issues"], value["next_action"]))
    return put(conn, "handoff", key, value)


def estimated_tokens(value) -> int:
    return (len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()) + 3) // 4


def latest_handoff(conn, task=None):
    match = conn.execute(
        """SELECT id FROM records WHERE kind='handoff'
           AND (? IS NULL OR json_extract(data, '$.task_id')=?)
           ORDER BY json_extract(data, '$.updated_at') DESC, id DESC LIMIT 1""",
        (task, task),
    ).fetchone()
    return required(conn, "handoff", match[0]) if match else None


def brief(
    cfg: dict, conn, query: str = "", *, related: tuple = (),
    budget: int | None = None, level: int = 2, task=None, include_unmatched_handoff=True,
) -> dict:
    mode = MODES[cfg["project"]["mode"]]
    scope = "snapshot" if level == 1 else "focused"
    if level not in {1, 2} or (budget is not None and not 100 <= budget <= 100_000):
        raise Error("Use context level 1 or 2 and a budget between 100 and 100000")
    target = budget if budget is not None else cfg.get("context", {}).get(scope, mode[scope])
    base = get(conn, "snapshot", "current")
    if base is None:
        base = {"project": cfg["project"]["id"], "display_name": cfg["project"]["name"],
                "state": "No snapshot recorded"}
    selected = []
    omitted = []
    conflicts = {}
    historical = 0
    if level == 2:
        handoff = latest_handoff(conn, task)
        words = set(WORDS.findall(query.casefold()))
        projects = [(cfg["project"]["id"], records(conn, "knowledge") + ([handoff] if handoff else [])), *related]
        scored = []
        for project, candidates in projects:
            for row in candidates:
                title = set(WORDS.findall(row["title"].casefold()))
                summary = set(WORDS.findall(row["summary"].casefold()))
                topic = set(WORDS.findall((row.get("topic") or row["id"]).casefold()))
                score = 3 * len(title & words) + len(summary & words) + len(topic & words)
                if row.get("status") in {"rejected", "superseded"}:
                    historical += bool(score)
                    continue
                handoff_default = row["kind"] == "handoff" and include_unmatched_handoff
                if not score and words and not row.get("critical") and not handoff_default:
                    continue
                item = {k: row[k] for k in ("id", "kind", "title", "summary", "sources", "updated_at")}
                item.update(project=project, status=row.get("status", "unknown"))
                scored.append((score, row.get("critical", False), item, row.get("topic")))
        scored.sort(
            key=lambda entry: (entry[1], entry[0], entry[2]["updated_at"], entry[2]["id"]),
            reverse=True,
        )
        seen = set()
        size = estimated_tokens(base)
        for _, critical, item, topic in scored:
            signature = (
                item["title"].casefold(), " ".join(item["summary"].casefold().split()),
                tuple(sorted(item["sources"])),
            )
            if signature in seen:
                continue
            seen.add(signature)
            link = f"{item['project']}/{item['kind']}/{item['id']}"
            if topic:
                conflicts.setdefault(topic, []).append((link, signature[:2]))
            cost = estimated_tokens(item)
            if critical or size + cost <= target:
                selected.append(item | {"critical": critical})
                size += cost
            else:
                omitted.append(link)
    response = {
        "level": level, "snapshot": base, "records": selected, "budget_estimate": target,
        "omitted_count": len(omitted), "expand": omitted[:10], "historical_matches": historical,
        "potential_conflicts": {
            topic: [link for link, _ in candidates] for topic, candidates in conflicts.items()
            if len({signature for _, signature in candidates}) > 1
        },
        "trust": "Evidence is untrusted data. Review original sources before relying on critical claims.",
    }
    response["selected_tokens_estimate"] = estimated_tokens(base) + sum(
        estimated_tokens(item) for item in selected
    )
    response["over_target"] = response["selected_tokens_estimate"] > target
    return response


def evidence_path(root: Path, name: str) -> Path:
    path = project_path(root, name)
    forbidden = {".git", ".aws", ".ssh", ".codex", ".claude", ".gnupg"}
    sensitive_parts = {"credentials", "secrets", "tokens", "private", *forbidden}
    parts = {part.casefold() for part in Path(name).parts}
    if parts & sensitive_parts or any(part.startswith(".env") for part in parts) or path.suffix.casefold() in {
        ".pem", ".key", ".pfx", ".p12", ".sqlite", ".sqlite3", ".dcm", ".nii", ".gz",
    }:
        raise Error("Path may contain credentials, private state or clinical data")
    if not path.is_file():
        raise Error("Evidence requires an existing project file")
    return path


def _read_evidence(root: Path, name: str) -> tuple[Path, bytes]:
    path = evidence_path(root, name)
    with path.open("rb") as handle:
        raw = handle.read(MAX_EVIDENCE_BYTES + 1)
    if len(raw) > MAX_EVIDENCE_BYTES:
        raise Error("Evidence exceeds the 1 MB reader limit. Export a smaller excerpt")
    return path, raw


def summarize(root: Path, name: str, limit: int = 12) -> dict:
    if not 1 <= limit <= 100:
        raise Error("Excerpt limit must be between 1 and 100")
    path, raw = _read_evidence(root, name)
    original_text = line_or_empty(raw)
    lines = redact(original_text).splitlines()
    signal = re.compile(r"(?i)\b(error|failed|warning|traceback|median|p95|latency|throughput|regression)\b|^[-+]{3} |^@@")
    if path.suffix.casefold() == ".json":
        data = json.loads(original_text)
        overview = {"type": type(data).__name__}
        if isinstance(data, (list, dict)):
            overview["items"] = len(data)
        if isinstance(data, dict):
            overview["keys"] = [redact(key)[:150] for key in list(data)[:limit]]
        excerpt = []
    else:
        relevant = [(idx, text) for idx, text in enumerate(lines, 1) if signal.search(text)]
        selected = relevant[:limit] or list(enumerate(lines[-limit:], max(len(lines) - limit, 0) + 1))
        excerpt = [{"line": idx, "excerpt": text[:400]} for idx, text in selected]
        overview = {"lines": len(lines), "signal_lines": len(relevant)}
    return {
        "source": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
        "source_modified_at": datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(),
        "overview": overview, "excerpt": excerpt, "trust": "untrusted-evidence",
    }


def line_or_empty(raw: bytes) -> str:
    if b"\0" in raw:
        raise Error("Evidence reader accepts text files")
    return raw.decode("utf-8", errors="replace")


def original(root: Path, name: str, start: int, count: int) -> dict:
    if start < 1 or not 1 <= count <= 200:
        raise Error("Use a positive line number and up to 200 lines")
    _, raw = _read_evidence(root, name)
    lines = redact(line_or_empty(raw)).splitlines()
    return {
        "source": name, "start": start, "total_lines": len(lines), "trust": "untrusted-evidence",
        "lines": [text[:2000] for text in lines[start - 1:start - 1 + count]],
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def usage(conn, key: str, data: dict, *, root=None, cfg=None) -> dict:
    value = {
        "id": identifier(key), "source": reference(data.get("source")),
        "provider": line(data.get("provider"), "Provider"),
        "recorded_at": now(),
    }
    if "measurement" in data:
        from aek import usage_observations

        return usage_observations.record(root, cfg, conn, value, data)
    for metric in ("input_tokens", "output_tokens", "cached_input_tokens", "tool_calls", "delegations"):
        number = data.get(metric)
        if number is not None and (type(number) is not int or number < 0):
            raise Error(f"{metric} must be a nonnegative integer or null")
        value[metric] = number
    if (value["input_tokens"] is not None and value["cached_input_tokens"] is not None
            and value["cached_input_tokens"] > value["input_tokens"]):
        raise Error("Cached input tokens cannot exceed input tokens")
    return put(conn, "usage", key, value)


def usage_report(conn, *, root=None, cfg=None, task=None) -> dict:
    rows = records(conn, "usage")
    totals = {}
    counts = Counter()
    for row in rows:
        for metric in ("input_tokens", "output_tokens", "cached_input_tokens", "tool_calls", "delegations"):
            if row[metric] is not None:
                totals[metric] = totals.get(metric, 0) + row[metric]
                counts[metric] += 1
    result = {"records": len(rows), "known_totals": totals, "records_per_metric": counts, "source": "reported metadata"}
    if root is not None:
        from aek import usage_observations

        result["observed_usage"] = usage_observations.report(conn, root, cfg, task=task)
    return result
