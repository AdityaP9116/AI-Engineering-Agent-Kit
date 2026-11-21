"""Resumable research phases with cited evidence and experiment gates."""

from aek.core import Error, identifier, line, now, put, records, required, strings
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
    return put(conn, "phase", key, phase)


def phase_items(conn, phase: str) -> list[dict]:
    return [item for item in records(conn, "research") if item["phase"] == phase]


def _item(conn, phase: str, key, kinds: set[str]) -> dict:
    item = required(conn, "research", f"{phase}/{identifier(key)}")
    if item["kind"] not in kinds:
        raise Error(f"Unexpected research record type for {key}")
    return item


def add_item(conn, phase_key: str, kind: str, key: str, data: dict) -> dict:
    phase = required(conn, "phase", identifier(phase_key))
    if phase["stage"] == "COMPLETE":
        raise Error("Start a linked phase to extend completed research")
    if kind not in ITEMS:
        raise Error("Unknown research record kind")
    if kind in {"experiment", "result"} and phase["stage"] not in {"ANALYSIS", "EXPERIMENTS"}:
        raise Error("Experiments and results belong in analysis or experiments")
    value = {field: line(data.get(field), field) for field in ITEMS[kind]}
    value.update(id=identifier(key), phase=phase_key, kind=kind, recorded_at=now())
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
    return put(conn, "research", f"{phase_key}/{key}", value)


def advance(conn, key: str, data: dict) -> dict:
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
    phase["next_action"] = line(data.get("next_action"), "Next action")
    phase["stage"] = STAGES[index + 1]
    phase["updated_at"] = now()
    phase["history"].append(
        {"from": STAGES[index], "to": phase["stage"], "at": phase["updated_at"], **details}
    )
    return put(conn, "phase", key, phase, replace=True)
