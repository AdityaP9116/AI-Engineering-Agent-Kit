"""Bound local evidence for an approved read-only reviewer assignment."""

from aek import context_selection as selection
from aek import coordination, knowledge, workflow_modules, workspace
from aek import environment_registry as env
from aek.core import Error, get, identifier, required, settings
from aek.intelligence_source import digest as source_digest


def binding(root, conn, entry, *, allow_record=False):
    coordination._assignment_location(root, entry)
    parent = required(conn, "workflow", entry["task_id"])
    allowed = {"EXECUTE", "VERIFY", "REVIEW"}
    if allow_record:
        allowed.add("RECORD")
    if parent.get("plan") != entry["parent_plan"] or parent["stage"] not in allowed:
        raise Error("Reviewer packet requires the approved parent workflow plan")
    if parent.get("contract"):
        workflow_modules.check_inputs(root, conn, parent["contract"])
    if parent["change"]:
        workflow_modules.check_plan_binding(root, conn, parent)
    checkout = env.repository(root, entry["project"])
    target = entry["target"]["repository"]
    if (checkout["revision"] != entry["base"] or checkout["identity"] != entry["repository"]
            or checkout["git_common"] != target["git_common"]):
        raise Error("Reviewer packet requires the approved checkout and source revision")
    plan_event = next(row for row in reversed(parent["history"]) if row["event"] == "plan")
    binding = {
        "task": parent["id"], "assignment": entry["id"], "approval": entry["approval"],
        "revision": entry["base"], "checkout": checkout["path"],
        "plan_event": plan_event["at"], "attempt": parent["attempt"] + (parent["stage"] == "EXECUTE"),
    }
    if retry := entry.get(coordination.REVIEW_RETRY):
        binding["review_generation"] = retry["generation"]
        if retry["binding"] != binding:
            raise Error("Reviewer retry no longer matches its approved binding")
    return binding


def prepare(root, cfg, conn, entry, data):
    if set(data) != {"receipt", "budget", "items"}:
        raise Error("Reviewer packet input requires receipt, budget and items")
    if entry["requirements"]["write"] or entry["role"] != "specialist" or "orchestration" in entry:
        raise Error("Use a local read-only specialist assignment for a reviewer packet")
    coordination.export_assignment(conn, entry["id"])
    current = binding(root, conn, entry)
    key = identifier(data.get("receipt"))
    owner = selection.scope(root, cfg)
    receipt = selection.receipt(get(conn, selection.RECEIPT, key), key, owner, None)
    budget = coordination._budget(data.get("budget"))
    if budget > min(entry["context_budget"], selection.budgets(cfg)["total"]):
        raise Error("Reviewer budget exceeds the approved assignment or project ceiling")
    items = data.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 16:
        raise Error("Select 1–16 receipt evidence items")
    seen, verified_sources = set(), {}
    for item in items:
        item_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(item_id, str) or item_id in seen:
            raise Error("Select distinct receipt evidence IDs")
        pointer = receipt["items"].get(item_id) or {}
        expected = {"task": entry["task_id"], "digest": workspace.digest(item)}
        if pointer.get("review_evidence") != expected:
            raise Error("Evidence does not match the selected task receipt")
        path = pointer["source"]
        if pointer["revision_or_version"] != entry["base"] or f"git:{path}" not in entry["sources"]:
            raise Error("Evidence must be from an approved source at the assignment revision")
        if path not in verified_sources:
            blob = env.git(root, "cat-file", "blob", f"{entry['base']}:{path}")
            verified_sources[path] = source_digest(blob.encode("utf-8"))
        if pointer["source_sha256"] != verified_sources[path]:
            raise Error("Evidence bytes differ from the approved Git source")
        seen.add(item_id)
    packet = {
        "binding": current, "receipt": key, "budget": budget,
        "assignment": coordination._packet(entry), "items": items, "trust": "untrusted-evidence",
    }
    estimate = knowledge.estimated_tokens(packet)
    if estimate > budget:
        raise Error("Reviewer packet exceeds the explicit budget")
    return packet, estimate


def reconcile(root, conn, entry, *, packet=None, digest=None, allow_record=False):
    supplied = entry.get("review_packet")
    if not supplied:
        raise Error("Assignment has no supplied reviewer packet")
    if supplied["binding"] != binding(root, conn, entry, allow_record=allow_record):
        raise Error("Reviewer packet no longer matches the task, assignment or review attempt")
    if supplied["scope"] != selection.scope(root, settings(root)):
        raise Error("Reviewer packet checkout scope changed")
    candidate = workspace.digest(packet) if packet is not None else digest
    if candidate != supplied["digest"]:
        raise Error("Reviewer packet differs from the supplied digest")
    return candidate


def workflow_evidence(root, conn, task, data, *, allow_record=False):
    key = identifier(data.get("review_assignment"))
    entry = required(conn, coordination.KIND, key)
    if entry["task_id"] != task["id"] or entry["state"] not in {"verified", "integration-approved"}:
        raise Error("Workflow review requires a verified reviewer assignment for this task")
    digest = reconcile(root, conn, entry, digest=data.get("packet_digest"), allow_record=allow_record)
    if entry["review_result"].get("packet_digest") != digest:
        raise Error("Review verification did not cover this packet")
    return {"assignment": key, "packet_digest": digest}
