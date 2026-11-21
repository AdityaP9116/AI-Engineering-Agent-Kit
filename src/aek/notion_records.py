"""Notion V2 schema and projections of existing local records."""

from dataclasses import dataclass
from datetime import UTC, datetime

from aek.core import Error, get, identifier, require_public_text, required
from aek.research import phase_items

KINDS = {
    "phase": "Research Phases",
    "source": "Sources",
    "experiment": "Experiments",
    "decision": "Architecture Decisions",
    "task": "Tasks",
    "handoff": "Agent Handoffs",
}
COMMON = {
    "Name": "title", "AEK Key": "rich_text", "Project": "rich_text",
    "Status": "rich_text", "Summary": "rich_text", "Details": "rich_text",
    "Citations": "rich_text", "Cross-project links": "rich_text", "Local updated": "date",
}
EXTRA = {
    "phase": {"Previous phase": "rich_text", "Next action": "rich_text"},
    "source": {"Source URL": "url"},
    "experiment": {"Metric": "rich_text", "Baseline": "rich_text", "Result": "rich_text"},
    "decision": {"Reversal condition": "rich_text"},
    "task": {"Owner": "rich_text"},
    "handoff": {"Next action": "rich_text"},
}
RELATIONS = {
    "phase": {},
    "source": {"Phase": "phase"},
    "experiment": {"Phase": "phase", "Sources": "source"},
    "decision": {"Phase": "phase", "Sources": "source", "Experiments": "experiment"},
    "task": {"Phase": "phase", "Decisions": "decision"},
    "handoff": {"Phase": "phase", "Tasks": "task", "Decisions": "decision", "Sources": "source"},
}
PHASE_KINDS = {"source", "experiment", "decision"}
MAX_REFERENCES = 20


def record_key(kind: str, key: str) -> str:
    if not isinstance(kind, str) or kind not in KINDS or not isinstance(key, str):
        raise Error("Expected a Notion record kind and key")
    parts = key.split("/")
    if len(parts) == 1 and kind != "source":
        return identifier(key)
    if len(parts) == 2 and kind in PHASE_KINDS:
        return "/".join(identifier(part) for part in parts)
    raise Error("Use a record ID or, for a research item, PHASE/ID")


@dataclass(frozen=True, order=True)
class Reference:
    project: str
    kind: str
    key: str


def references(project: str, data: dict) -> list[Reference]:
    if set(data) - {"references"}:
        raise Error("Reference input accepts a references list")
    items = data.get("references", [])
    if not isinstance(items, list) or len(items) > MAX_REFERENCES:
        raise Error("References must be a list with at most 20 entries")
    result = []
    for item in items:
        if not isinstance(item, dict) or not {"kind", "key"} <= set(item) <= {"project", "kind", "key"}:
            raise Error("Each reference needs kind and key, with an optional project ID")
        kind = item["kind"]
        key = record_key(kind, item["key"])
        result.append(Reference(identifier(item.get("project", project)), kind, key))
    return result


def timestamp(text: str) -> str:
    try:
        value = datetime.fromisoformat(text)
        if value.tzinfo is None:
            raise ValueError
        return value.astimezone(UTC).isoformat(timespec="milliseconds")
    except (ValueError, TypeError, OverflowError):
        raise Error("Expected an ISO timestamp with a time zone") from None


def _lines(*values) -> str:
    return "\n".join(text for value in values if value for text in (
        value if isinstance(value, list) else [value]
    ))


def _fields(record, labels: dict[str, str]) -> str:
    return _lines(*(
        f"{label}: {_lines(record[field])}" for field, label in labels.items() if record.get(field)
    ))


def _phase(conn, key):
    row = required(conn, "phase", key)
    fields = {
        "Summary": row.get("synthesis") or row["objective"], "Status": row["stage"],
        "Details": _fields(row, {
            "questions": "Questions", "methods": "Methods", "assumptions": "Assumptions",
            "limitations": "Limitations", "confidence": "Confidence",
            "synthesis_evidence": "Synthesis evidence IDs",
        }),
        "Previous phase": row.get("previous") or "", "Next action": row["next_action"],
        "Citations": _lines(row.get("related", [])),
    }
    return row["objective"], row["updated_at"], fields, []


def _research(conn, project, kind, key):
    row = required(conn, "research", key)
    phase, _ = key.split("/")
    if row["kind"] != kind or row["phase"] != phase:
        raise Error("Selected research record has a different type or phase")
    links = [Reference(project, "phase", phase)]
    updated = row["recorded_at"]
    fields = {"Status": "recorded"}
    if kind == "source":
        citation = row["reference"]
        url = citation if citation.startswith("https://") else None
        if citation.startswith("doi:"):
            url = f"https://doi.org/{citation[4:]}"
        fields |= {
            "Summary": row["method"], "Details": row["limitations"],
            "Citations": citation, "Source URL": url,
        }
        title = row["title"]
    elif kind == "experiment":
        results = [
            item for item in phase_items(conn, phase)
            if item["kind"] == "result" and item["experiment"] == row["id"]
        ]
        updated = max([updated, *(item["recorded_at"] for item in results)])
        fields |= {
            "Status": "observed" if results else "planned", "Summary": row["method"],
            "Metric": row["metric"], "Baseline": row["baseline"],
            "Result": _lines([item["observed"] for item in results]),
            "Citations": _lines([item["artifact"] for item in results]),
            "Details": _lines(
                _fields(row, {"hypothesis": "Hypothesis", "configuration": "Configuration",
                              "stop_condition": "Stop condition"}),
                [item["limitations"] for item in results],
            ),
        }
        title = row["id"]
    else:
        evidence = []
        for item in row["evidence"]:
            source = required(conn, "research", f"{phase}/{item}")
            if source["kind"] == "source":
                links.append(Reference(project, "source", f"{phase}/{item}"))
                evidence.append(source["reference"])
            elif source["kind"] == "result":
                links.append(Reference(project, "experiment", f"{phase}/{source['experiment']}"))
                evidence.append(source["artifact"])
        fields |= {
            "Summary": row["rationale"], "Reversal condition": row["reversal_condition"],
            "Citations": _lines(evidence, [f"aek:research/{phase}/{item}" for item in row["evidence"]]),
        }
        title = row["choice"]
    return title, updated, fields, links


def _knowledge(conn, kind, key):
    row = required(conn, "knowledge", key)
    expected = "milestone" if kind == "task" else kind
    if row["kind"] != expected:
        raise Error(f"Selected knowledge record must be a {expected}")
    details = row["details"]
    fields = {
        "Summary": row["summary"], "Status": row["status"], "Citations": _lines(row["sources"]),
    }
    if kind == "experiment":
        fields |= {
            "Metric": details["metric"], "Baseline": details["baseline"],
            "Result": details.get("result", ""),
            "Details": _fields(details, {
                "method": "Method", "conditions": "Conditions", "safety_constraints": "Safety constraints",
            }),
        }
    elif kind == "decision":
        fields |= {
            "Reversal condition": details["reversal_conditions"],
            "Details": _fields(details, {"alternatives": "Alternatives", "approved_by": "Approved by"}),
        }
    else:
        fields |= {"Owner": details["owner"], "Details": details["exit_criteria"]}
    return row["title"], row["updated_at"], fields, []


def _handoff(conn, project, key):
    row = required(conn, "handoff", key)
    details = _fields(row, {
        "completed": "Completed", "modified_files": "Files", "tests": "Tests",
        "decisions": "Decisions", "issues": "Issues", "findings": "Findings", "questions": "Questions",
    })
    links = [Reference(project, "task", row["task_id"])] if row.get("task_id") else []
    fields = {
        "Summary": row["summary"], "Status": "recorded", "Details": details,
        "Citations": _lines(row["sources"]), "Next action": row["next_action"],
    }
    return row["title"], row["updated_at"], fields, links


def project_record(conn, project: str, kind: str, key: str, selected: list[Reference]) -> tuple[dict, list]:
    key = record_key(kind, key)
    if kind == "phase":
        title, updated, fields, links = _phase(conn, key)
    elif "/" in key:
        title, updated, fields, links = _research(conn, project, kind, key)
    elif kind == "handoff":
        title, updated, fields, links = _handoff(conn, project, key)
    elif kind == "task" and (task := get(conn, "workflow", key)):
        if (item := get(conn, "knowledge", key)) and item["kind"] == "milestone":
            raise Error("Workflow and milestone share this key. Give them distinct keys before syncing")
        title, updated, links = task["objective"], task["updated_at"], []
        fields = {"Summary": _lines(task["criteria"]), "Status": task["stage"], "Owner": ""}
    else:
        title, updated, fields, links = _knowledge(conn, kind, key)
    links = sorted(set(links) | set(selected))
    if len(links) > MAX_REFERENCES:
        raise Error("The record exceeds 20 references")
    for ref in links:
        if ref.project == project and ref.kind not in RELATIONS[kind].values():
            raise Error(f"A same-project {ref.kind} relation is unavailable for {kind}")
    record = {
        "Name": title, "AEK Key": key, "Project": project, "Local updated": timestamp(updated),
        "Summary": "", "Details": "", "Citations": "", **fields,
    }
    if any(value and len(value) > 5000 for value in record.values()) or len(title) > 1800:
        raise Error("The record exceeds the Notion field limit. Shorten the local record before syncing")
    require_public_text(record, "Notion record")
    return record, links
