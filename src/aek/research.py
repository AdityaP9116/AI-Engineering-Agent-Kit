"""Resumable research phases with cited evidence and experiment gates."""

import re
from datetime import UTC, datetime

from aek.core import Error, get, identifier, line, now, put, records, required, strings
from aek.knowledge import reference, source_list

STAGES = ("DISCOVERY", "ANALYSIS", "EXPERIMENTS", "SYNTHESIS", "COMPLETE")
ITEMS = {
    "source": ("title", "reference", "method", "limitations"),
    "hypothesis": ("claim", "prediction", "falsifier"),
    "finding": ("claim", "basis", "confidence", "limitations"),
    "experiment": ("hypothesis", "method", "baseline", "metric", "configuration", "stop_condition"),
    "result": ("experiment", "observed", "limitations", "artifact"),
    "decision": ("choice", "rationale", "reversal_condition"),
}
CHRONOLOGY_TYPES = {
    "source": ("documentary-observation", "interactive-event"),
    "result": ("experimental-measurement",),
}


def _timestamp(value, field):
    if isinstance(value, str) and re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-][01]\d:[0-5]\d|[+-]2[0-3]:[0-5]\d)",
        value,
    ):
        try:
            return datetime.fromisoformat(value).astimezone(UTC)
        except (ValueError, OverflowError):
            pass
    raise Error(f"{field} must be an ISO 8601 timestamp with a UTC offset")


def _chronology(kind, data, recorded_at):
    if kind not in CHRONOLOGY_TYPES:
        raise Error("Evidence chronology belongs on a source or result")
    if not isinstance(data, dict) or set(data) - {"type", "occurred_at", "revision", "expires_at"}:
        raise Error("Chronology fields are type, occurred_at, revision and expires_at")
    evidence_type = data.get("type")
    if evidence_type not in CHRONOLOGY_TYPES[kind]:
        raise Error(f"Chronology type for {kind} must be " + " or ".join(CHRONOLOGY_TYPES[kind]))
    value = {"type": evidence_type}
    for field in ("occurred_at", "expires_at"):
        if field in data:
            value[field] = _timestamp(data[field], field).isoformat(timespec="microseconds")
    occurred = value.get("occurred_at")
    if occurred and occurred > recorded_at:
        raise Error("Evidence occurrence cannot be after recorded_at")
    if occurred and "expires_at" in value and value["expires_at"] <= occurred:
        raise Error("Evidence expiry must be after occurrence")
    if "revision" in data:
        value["revision"] = line(data["revision"], "Evidence revision")
    return value


def new_phase(conn, key: str, data: dict) -> dict:
    parent = data.get("previous")
    if parent is not None:
        required(conn, "phase", identifier(parent))
    questions = strings(data.get("questions"), "Research questions")
    if not questions:
        raise Error("Provide at least one research question")
    phase = {
        "id": identifier(key), "stage": "DISCOVERY", "previous": parent,
        "objective": line(data.get("objective"), "Objective"),
        "questions": questions, "methods": strings(data.get("methods", []), "Methods"),
        "assumptions": strings(data.get("assumptions", []), "Assumptions"),
        "related": source_list(data.get("related", [])),
        "next_action": line(data.get("next_action", "Search existing project evidence"), "Next action"),
        "history": [], "created_at": now(), "updated_at": now(),
    }
    if data.get("task_id") is not None:
        task = required(conn, "workflow", identifier(data["task_id"]))
        if task.get("research", {}).get("phase", key) != key:
            raise Error("Workflow is linked to a different research phase")
        phase["task_id"] = task["id"]
    return put(conn, "phase", key, phase)


def phase_items(conn, phase: str) -> list[dict]:
    return [item for item in records(conn, "research") if item["phase"] == phase]


def _item(conn, phase: str, key, kinds: set[str]) -> dict:
    item = required(conn, "research", f"{phase}/{identifier(key)}")
    if item["kind"] not in kinds:
        raise Error(f"Unexpected research record type for {key}")
    return item


def add_item(conn, phase_key: str, kind: str, key: str, data: dict, *, root=None, cfg=None) -> dict:
    phase = required(conn, "phase", identifier(phase_key))
    if phase["stage"] == "COMPLETE":
        raise Error("Start a linked phase to extend completed research")
    if kind not in ITEMS:
        raise Error("Unknown research record kind")
    if kind in {"experiment", "result"} and phase["stage"] not in {"ANALYSIS", "EXPERIMENTS"}:
        raise Error("Experiments and results belong in analysis or experiments")
    value = {field: line(data.get(field), field) for field in ITEMS[kind]}
    value.update(id=identifier(key), phase=phase_key, kind=kind, recorded_at=now())
    if "chronology" in data:
        value["chronology"] = _chronology(kind, data["chronology"], value["recorded_at"])
    if kind == "source":
        value["reference"] = reference(value["reference"])
    if kind == "experiment":
        _item(conn, phase_key, value["hypothesis"], {"hypothesis"})
    if kind == "result":
        _item(conn, phase_key, value["experiment"], {"experiment"})
        value["artifact"] = reference(value["artifact"])
    if kind in {"finding", "decision"}:
        links = strings(data.get("evidence"), "Evidence record IDs")
        linked = [_item(conn, phase_key, evidence, {"source", "result", "finding"}) for evidence in links]
        if not linked:
            raise Error("Cite at least one original source, result or supported finding")
        if kind == "finding":
            if value["basis"] not in {"theory", "empirical", "inference"}:
                raise Error("Finding basis must be theory, empirical or inference")
            if value["confidence"] not in {"low", "medium", "high"}:
                raise Error("Finding confidence must be low, medium or high")
            if value["basis"] == "empirical" and not any(item["kind"] == "result" for item in linked):
                raise Error("An empirical finding requires an observed result with an artifact")
        value["evidence"] = links
    extensions = {"source": "bibliography", "hypothesis": "details", "finding": "scientific",
                  "experiment": "reproducibility", "result": "verification"}
    extension = extensions.get(kind)
    if extension and extension in data:
        from aek import scientific_records as science

        if kind == "source":
            value[extension] = science.bibliography(conn, phase_key, value, data[extension])
            if cfg is not None:
                from aek.scientific import budget

                current = [item for item in phase_items(conn, phase_key) if item["kind"] == "source"]
                if len(current) >= budget(cfg, phase)["sources"] and not any(row["id"] == key for row in current):
                    raise Error("The phase source budget is exhausted")
        elif kind == "hypothesis":
            value[extension] = science.hypothesis(data[extension])
        elif root is None:
            raise Error("Use the scientific research CLI for local artifact verification")
        elif kind == "finding":
            value[extension] = science.claim(root, conn, phase_key, value, data[extension])
        elif kind == "experiment":
            value[extension] = science.manifest(root, data[extension])
        else:
            value[extension] = science.result_verification(root, conn, phase_key, value, data[extension])
        prior = get(conn, "research", f"{phase_key}/{key}")
        if prior and _without_review_time(prior) == _without_review_time(value):
            return prior
    return put(conn, "research", f"{phase_key}/{key}", value)


def _without_review_time(row):
    value = {name: item for name, item in row.items() if name != "recorded_at"}
    for field in ("scientific", "verification"):
        if field not in value:
            continue
        item = {name: detail for name, detail in value[field].items() if name != "at"}
        if "review" in item:
            item["review"] = {name: detail for name, detail in item["review"].items() if name != "at"}
        if "citations" in item:
            item["citations"] = [{name: detail for name, detail in citation.items() if name != "source_status_at_review"}
                                 for citation in item["citations"]]
        value[field] = item
    return value


def advance(conn, key: str, data: dict, *, root=None) -> dict:
    phase = required(conn, "phase", identifier(key))
    index = STAGES.index(phase["stage"])
    if phase["stage"] == "COMPLETE":
        raise Error("Research phase is complete")
    items = phase_items(conn, key)
    kinds = {item["kind"] for item in items}
    details = {}
    if index == 0 and "source" not in kinds:
        raise Error("Discovery requires at least one source")
    if index == 1 and ("hypothesis" not in kinds or "finding" not in kinds):
        raise Error("Analysis requires a hypothesis and a cited finding")
    if index == 2:
        planned = {item["id"] for item in items if item["kind"] == "experiment"}
        observed = {item["experiment"] for item in items if item["kind"] == "result"}
        if not planned or planned - observed:
            details["experiment_disposition"] = line(
                data.get("experiment_disposition"), "Rationale for absent or incomplete results"
            )
            details["unresolved_experiments"] = sorted(planned - observed)
    if index == 3:
        phase["synthesis"] = line(data.get("synthesis"), "Synthesis")
        phase["limitations"] = line(data.get("limitations"), "Limitations")
        phase["confidence"] = line(data.get("confidence"), "Confidence")
        if phase["confidence"] not in {"low", "medium", "high"}:
            raise Error("Phase confidence must be low, medium or high")
        cited = strings(data.get("evidence"), "Synthesis evidence IDs")
        if not cited:
            raise Error("Synthesis requires references to findings or results")
        for evidence in cited:
            _item(conn, key, evidence, {"finding", "result"})
        phase["synthesis_evidence"] = cited
        if "research_gaps" in data:
            from aek.scientific_records import gaps

            phase["research_gaps"] = gaps(conn, key, data["research_gaps"])
        _check_synthesis_evidence(root, conn, phase, data)
    phase["next_action"] = line(data.get("next_action"), "Next action")
    phase["stage"] = STAGES[index + 1]
    phase["updated_at"] = now()
    phase["history"].append(
        {"from": STAGES[index], "to": phase["stage"], "at": phase["updated_at"], **details}
    )
    return put(conn, "phase", key, phase, replace=True)


def synthesis_references(phase):
    refs = dict.fromkeys(phase.get("synthesis_evidence", []))
    refs.update(dict.fromkeys(key for gap in phase.get("research_gaps", []) for key in gap["evidence"]))
    return refs


def _check_synthesis_evidence(root, conn, phase, data):
    from aek import scholarly
    from aek.scientific_evidence import EvidenceReview

    selected = synthesis_references(phase)
    review = EvidenceReview(root, conn, phase["id"])
    states = {key: state for key in selected if (state := review.check(review.record(key)))}
    limitations = {key: scholarly.text(value, "evidence limitation", 500)
                   for key, value in scholarly.fields(data.get("evidence_limitations", {}), selected,
                                                       "evidence_limitations").items()}
    unresolved = [key for key, state in states.items() if state["state"] == "historical-only" and key not in limitations]
    if unresolved:
        raise Error("Resolve historical evidence or supply evidence_limitations for: " + ", ".join(unresolved))
    if states:
        phase["evidence_at_completion"] = states
    if limitations:
        phase["evidence_limitations"] = limitations
