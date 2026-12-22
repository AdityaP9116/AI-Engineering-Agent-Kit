"""Deterministic, offline-only scheduler over the project Store."""
from __future__ import annotations

import re

from aek import orchestration, workflow_continuity, workflow_modules
from aek.core import Error, get, identifier, put, required
from aek.workspace import digest

KIND = "scheduler"
PARENT = "scheduler-parent"
ACTIVE = {"intent", "running", "unknown"}
MAX_NODES = 12
MAX_RETRIES = 2
EVENT_LIMIT = 256
# Each attempt admits at most unknown, accepted, returned, and verified events.
# A terminal stop replaces return/verify. Clock ownership transitions are separate
# and can affect each attempt at most once.
assert MAX_NODES * ((MAX_RETRIES + 1) * 4 + MAX_RETRIES) <= EVENT_LIMIT
HEX = re.compile(r"[0-9a-f]{64}")


def _shape(data, fields):
    if not isinstance(data, dict) or set(data) != set(fields.split()):
        raise Error(f"Expected exactly these fields: {fields}")


def _bounded(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise Error(f"Expected integer from {low} through {high}")
    return value


def _sha(value):
    if not isinstance(value, str) or not HEX.fullmatch(value):
        raise Error("Expected a lowercase SHA-256 digest")
    return value


def _definition(data):
    _shape(data, "nodes")
    nodes = data["nodes"]
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= MAX_NODES:
        raise Error("Graph needs 1 through 12 read-only nodes")
    index = {}
    for raw in nodes:
        _shape(raw, "id worker role required depends_on artifact expected_sha256 timeout retries")
        node = identifier(raw["id"])
        if node in index or raw["role"] not in ("lead", "specialist") or type(raw["required"]) is not bool:
            raise Error("Nodes require unique IDs, a lead or specialist role, and boolean required")
        deps = raw["depends_on"]
        if not isinstance(deps, list) or len(deps) > 11:
            raise Error("Expected bounded dependency IDs")
        deps = sorted(identifier(key) for key in deps)
        if len(deps) != len(set(deps)):
            raise Error("Duplicate dependencies")
        index[node] = raw | {
            "worker": identifier(raw["worker"]), "artifact": identifier(raw["artifact"]),
            "expected_sha256": _sha(raw["expected_sha256"]), "depends_on": deps,
            "timeout": _bounded(raw["timeout"], 1, 1000), "retries": _bounded(raw["retries"], 0, MAX_RETRIES),
        }
    leads = [node for node in index.values() if node["role"] == "lead"]
    if len(leads) != 1 or not leads[0]["required"]:
        raise Error("Graph requires exactly one required read-only lead")
    for node in index.values():
        if any(key not in index for key in node["depends_on"]):
            raise Error("Unknown graph dependency")
        if node["required"] and any(not index[key]["required"] for key in node["depends_on"]):
            raise Error("A required node cannot depend on an optional node")
    unresolved, ordered = set(index), []
    while unresolved:
        ready = [key for key in sorted(unresolved) if not unresolved.intersection(index[key]["depends_on"])]
        if not ready:
            raise Error("Dependency graph contains a cycle")
        ordered.extend(ready)
        unresolved.difference_update(ready)
    return [index[key] for key in ordered]


def _binding(root, conn, project, parent):
    contract = workflow_continuity.contract_for(project, parent)
    plan_event = orchestration.plan_event_fingerprint(parent)
    if parent["stage"] != "EXECUTE" or not parent.get("plan") or not plan_event:
        raise Error("Scheduler requires an existing planned modular task at EXECUTE")
    if workflow_modules.current(contract) == "implementation" or contract["files"] or contract.get("patch_only"):
        raise Error("Offline scheduler accepts read-only modular tasks only")
    approval = workflow_modules.check_plan_binding(root, conn, parent) if parent.get("change") else None
    source = workflow_continuity._repository(root)
    if source["state"] != "observed" or not source.get("revision") or source["dirty"]:
        raise Error("Scheduler requires an observable clean pinned source")
    return {
        "project": project, "workflow": parent["id"], "module": workflow_modules.current(contract),
        "plan": digest(parent["plan"]), "plan_event": plan_event,
        "source": source, "approval": approval,
    }


def preview(root, conn, project, graph, workflow, data):
    graph, workflow = identifier(graph), identifier(workflow)
    binding = _binding(root, conn, project, required(conn, "workflow", workflow))
    nodes = _definition(data)
    return {
        "id": graph, "adapter": "deterministic-fake", "mode": "read-only",
        "binding": binding, "nodes": nodes, "slots": {"lead": 1, "specialist": 2},
    }


def _pin(root, conn, project, record):
    parent = required(conn, "workflow", record["graph"]["binding"]["workflow"])
    if _binding(root, conn, project, parent) != record["graph"]["binding"]:
        raise Error("Scheduler source, approval or exact plan event changed")


def freeze(root, conn, project, graph, workflow, data):
    _shape(data, "nodes review")
    graph = preview(root, conn, project, graph, workflow, {"nodes": data["nodes"]})
    review = data["review"]
    _shape(review, "reviewer approval_digest evidence_sha256")
    reviewer = identifier(review["reviewer"])
    _sha(review["evidence_sha256"])
    if review["approval_digest"] != digest(graph):
        raise Error("Graph review does not match the exact graph and plan binding")
    if any(node["worker"] == reviewer for node in graph["nodes"]):
        raise Error("Graph reviewer must be independent of assigned workers")
    parent_key = _parent_key(graph["binding"])
    current = get(conn, PARENT, parent_key)
    if current:
        previous = required(conn, KIND, current["graph"])
        if (previous["graph"]["binding"] == graph["binding"]
                or any(node["state"] in ACTIVE for node in previous["nodes"].values())):
            raise Error("Scheduler graph already binds this plan or has unresolved launch ownership")
    record = {
        "graph": graph, "review": review, "clock": 0, "clock_previous": None,
        "clock_transitions": [], "state": "open", "events": {},
        "nodes": {node["id"]: {"state": "pending", "attempts": []} for node in graph["nodes"]},
    }
    put(conn, KIND, graph["id"], record)
    put(conn, PARENT, parent_key, {"graph": graph["id"]}, replace=True)
    return record


def _parent_key(binding):
    return binding["workflow"] + "/" + binding["module"]


def _parent_graph(conn, task):
    contract = task.get("contract")
    if contract:
        pointer = get(conn, PARENT, _parent_key({
            "workflow": task["id"], "module": workflow_modules.current(contract),
        }))
        return required(conn, KIND, pointer["graph"]) if pointer else None
    return None


def require_finished(root, conn, project, task):
    """An opted-in module still uses normal submit, verify, review and record."""
    record = _parent_graph(conn, task)
    if record:
        _pin(root, conn, project, record)
        if record["state"] != "finished":
            raise Error("Finish the independently verified scheduler graph before parent submission")


def require_reconciled(conn, task):
    record = _parent_graph(conn, task)
    if record and any(node["state"] in ACTIVE for node in record["nodes"].values()):
        raise Error("Reconcile the scheduler launch ownership before replanning the parent")


def status(root, conn, project, key):
    record = required(conn, KIND, identifier(key))
    try:
        _pin(root, conn, project, record)
    except (Error, OSError) as exc:
        return record | {"binding_state": "not-current", "binding_reason": str(exc)}
    return record | {"binding_state": "current"}


def _at(record, key):
    key = identifier(key)
    node = next((node for node in record["graph"]["nodes"] if node["id"] == key), None)
    if node is None:
        raise Error("Unknown scheduler node")
    return node, record["nodes"][key]


def _launch(record):
    slots = dict(record["graph"]["slots"])
    workers = set()
    for definition in record["graph"]["nodes"]:
        node = record["nodes"][definition["id"]]
        if node["state"] in ACTIVE:
            slots[definition["role"]] -= 1
            workers.add(definition["worker"])
    launched = []
    for definition in record["graph"]["nodes"]:
        key, role = definition["id"], definition["role"]
        node = record["nodes"][key]
        if node["state"] != "pending" or slots[role] <= 0 or definition["worker"] in workers or any(
            record["nodes"][dep]["state"] != "verified" for dep in definition["depends_on"]
        ):
            continue
        attempt = len(node["attempts"]) + 1
        launch_id = digest([record["review"]["approval_digest"], key, attempt, definition["worker"]])
        intent = {
            "node": key, "attempt": attempt, "launch_id": launch_id, "worker": definition["worker"],
            "state": "intent", "deadline": record["clock"] + definition["timeout"],
        }
        if node.get("native_retry_required"):
            intent["native_retry_required"] = True
        node["attempts"].append(intent)
        node["state"] = "intent"
        slots[role] -= 1
        workers.add(definition["worker"])
        launched.append(intent)
    return launched


def _attempt(definition, node, data):
    attempt = node["attempts"][-1] if node["attempts"] else None
    if (not attempt or type(data["attempt"]) is not int or data["attempt"] != attempt["attempt"]
            or data["launch_id"] != attempt["launch_id"] or data["worker"] != definition["worker"]):
        raise Error("Stale or foreign scheduler attempt")
    return attempt


def _move(node, attempt, state):
    node["state"] = attempt["state"] = state


def _receipt(node, attempt, payload):
    outcome = payload["outcome"]
    _sha(payload["evidence_sha256"])
    if outcome not in ("accepted", "unknown", "stopped") or node["state"] not in ACTIVE:
        raise Error("Receipt does not apply to an active launch")
    if node["state"] == "unknown" and outcome == "unknown":
        raise Error("An unknown launch needs reconciliation, not another unknown receipt")
    if node["state"] == "running" and outcome in {"accepted", "unknown"}:
        raise Error("Running launch needs completion or a confirmed stop")
    if outcome == "accepted" and attempt.get("deadline_elapsed"):
        raise Error("After deadline require a confirmed stop")
    attempt["receipt"] = {"outcome": outcome, "evidence_sha256": payload["evidence_sha256"]}
    _move(node, attempt, {"accepted": "running", "unknown": "unknown", "stopped": "failed"}[outcome])


def _complete(definition, node, attempt, payload):
    _sha(payload["artifact_sha256"])
    if node["state"] != "running" or payload["artifact"] != definition["artifact"]:
        raise Error("Completion needs the running owned attempt and exact declared artifact")
    attempt["artifact"] = {"id": payload["artifact"], "sha256": payload["artifact_sha256"]}
    _move(node, attempt, "returned")


def _verify(record, definition, node, attempt, payload):
    verifier = identifier(payload["verifier"])
    result = payload["result"]
    _sha(payload["evidence_sha256"])
    artifact = attempt.get("artifact", {})
    workers = {node["worker"] for node in record["graph"]["nodes"]}
    if (node["state"] != "returned" or verifier in workers or
            result not in ("passed", "failed") or artifact.get("sha256") != _sha(payload["artifact_sha256"])
            or artifact.get("sha256") == payload["evidence_sha256"]):
        raise Error("Verification requires independent evidence bound to the returned artifact")
    if result == "passed" and artifact["sha256"] != definition["expected_sha256"]:
        raise Error("Returned artifact does not match the independently pinned expected digest")
    attempt["verification"] = {
        "verifier": verifier, "result": result, "evidence_sha256": payload["evidence_sha256"],
    }
    _move(node, attempt, "verified" if result == "passed" else "failed")


def _finish(record):
    if any(record["nodes"][node["id"]]["state"] != "verified"
           for node in record["graph"]["nodes"] if node["required"]):
        raise Error("Every required node needs independent passing evidence before fan-in")
    if any(node["state"] in ACTIVE | {"returned"} for node in record["nodes"].values()):
        raise Error("Settle every owned launch and returned result before fan-in")
    for node in record["nodes"].values():
        if node["state"] == "pending":
            node["state"] = "skipped"
    record["state"] = "finished"
    record["fan_in"] = digest([record["review"]["approval_digest"], record["nodes"]])



def _tick(record, payload):
    _shape(payload, "from to")
    old, new = payload["from"], payload["to"]
    if type(old) is not int or type(new) is not int or old < 0 or not 1 <= new - old <= 1000:
        raise Error("Clock request requires integer from/to and a forward step of 1 through 1000")
    if old == record["clock_previous"] and new == record["clock"]:
        return {"duplicate": True}
    if old < record["clock"] and new <= record["clock"]:
        return {"stale_tick": True}
    if old != record["clock"]:
        raise Error("Clock watermark changed; retrieve current status before advancing")
    record["clock_previous"], record["clock"] = old, new
    for value in record["nodes"].values():
        if value["state"] in ACTIVE:
            attempt = value["attempts"][-1]
            if (
                not attempt.get("fixture_adapter") and not attempt.get("native_metadata_lease")
                and not attempt.get("native_retry_required") and not attempt.get("deadline_elapsed")
                and new >= attempt["deadline"]
            ):
                attempt["deadline_elapsed"] = True
                _move(value, attempt, "unknown")
                record["clock_transitions"].append({
                    "at": new, "deadline": attempt["deadline"], "node": attempt["node"],
                    "attempt": attempt["attempt"], "launch_id": attempt["launch_id"],
                })
    return {}

def update(root, conn, project, graph, action, node=None, payload=None):
    record = required(conn, KIND, identifier(graph))
    payload = payload or {}
    event = None
    if action in {"receipt", "complete", "verify", "retry"}:
        base = "event_id attempt worker launch_id"
        fields = {
            "receipt": base + " outcome evidence_sha256", "complete": base + " artifact artifact_sha256",
            "verify": base + " verifier result artifact_sha256 evidence_sha256", "retry": base,
        }
        _shape(payload, fields[action])
        event = identifier(payload["event_id"])
        receipt = digest([action, node, payload])
        earlier = record["events"].get(event)
        if earlier:
            if earlier["digest"] != receipt:
                raise Error("Scheduler event ID was already used for different evidence")
            return record | {"duplicate": True}
        if len(record["events"]) >= EVENT_LIMIT:
            raise Error("Scheduler event bound reached")
    _pin(root, conn, project, record)
    if record["state"] != "open":
        if action == "finish":
            return record
        raise Error("Scheduler graph already finished")
    extra = {}
    if action == "launch":
        extra["launched"] = _launch(record)
        if not extra["launched"]:
            return record | extra
    elif action == "finish":
        _finish(record)
    elif action == "tick":
        extra = _tick(record, payload)
        if extra:
            return record | extra
    else:
        definition, target = _at(record, node)
        attempt = _attempt(definition, target, payload)
        if attempt.get("native_retry_required") and not attempt.get("native_metadata_lease"):
            raise Error("Native-required retry cannot use generic scheduler receipts")
        if attempt.get("native_metadata_lease"):
            raise Error("Native metadata lease owns this launch; generic evidence cannot settle it")
        if attempt.get("fixture_adapter"):
            from aek import native_readonly

            proof = required(conn, native_readonly.KIND, attempt["fixture_adapter"])
            if action in {"receipt", "complete"}:
                raise Error("Fixture adapter owns this launch; use a bound controller receipt")
            if (action in {"verify", "retry"} and (
                proof["binding"]["launch_id"] != attempt["launch_id"]
                or proof["binding"]["attempt"] != attempt["attempt"] or proof["state"] != "closed"
                or proof["scope_state"] != "synthetic-empty"
                or (action == "verify" and proof.get("outcome") != "synthetic-complete")
            )):
                raise Error("Conclusive signed fixture evidence is required before verification or definitively failed retry")
        if action == "receipt":
            _receipt(target, attempt, payload)
        elif action == "complete":
            _complete(definition, target, attempt, payload)
        elif action == "verify":
            _verify(record, definition, target, attempt, payload)
        elif action == "retry":
            if target["state"] != "failed" or len(target["attempts"]) > definition["retries"]:
                raise Error("Retry needs a definitively failed attempt with retry budget remaining")
            target["state"] = "pending"
        else:
            raise Error("Unknown scheduler action")
    if event:
        record["events"][event] = {
            "digest": receipt, "action": action, "node": node, "attempt": payload.get("attempt"),
            "outcome": payload.get("outcome") or payload.get("result"), "clock": record["clock"],
        }
    return put(conn, KIND, graph, record, replace=True) | extra
