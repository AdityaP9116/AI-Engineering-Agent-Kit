"""Project-local outcome attribution for recorded orchestration recommendations."""

import json
from collections import Counter

from aek import coordination, knowledge, routing, workspace
from aek import environment_registry as env
from aek.core import Error, get, identifier, now, put, records, required
from aek.orchestration import RECOMMENDATION, plan_event_fingerprint
from aek.orchestration_models import fields

OUTCOME = "orchestration-outcome"
STRATEGIES = {
    "current-session", "deterministic", "focused-local-evidence", "manual-model-handoff",
    "reviewed-specialist-handoff",
}
METRICS = ("input_tokens", "output_tokens", "cached_input_tokens", "tool_calls", "delegations")
TIMINGS = ("elapsed_ms", "verification_ms", "external_requests", "revision_count", "reservation_duration_ms")


def _receipt(conn, entry, assignment):
    if (assignment.get("orchestration") or {}).get("digest") != entry["digest"] or (
        assignment.get("orchestration") or {}
    ).get("id") != entry["id"]:
        raise Error("Assignment must be approved from this exact recommendation")
    coordination.export_assignment(conn, assignment["id"])
    receipt = coordination.report(conn, assignment["id"])
    if not all(item["passed"] for item in receipt["report"]["result"]["criteria"].values()):
        raise Error("Outcome requires independently reviewed assignment state and passing criteria")
    return receipt


def _reviewed_chain(task):
    """Use the final same-module transitions; never scan for earlier positive evidence."""
    from aek import workflow_modules

    module = workflow_modules.current(task["contract"]) if task.get("contract") else None
    history = iter(reversed(task["history"]))
    state = task["stage"]

    def next_row():
        row = next(history, None)
        if row is None or row.get("module") != module:
            raise Error("Cannot record orchestration outcome without the current execution and review")
        return row

    chain = []
    steps = [
        ({"review"}, "REVIEW", "RECORD"),
        ({"verify"}, "VERIFY", "REVIEW"),
        ({"submit"} if module and module != "implementation" else {"execute"}, "EXECUTE", "VERIFY"),
    ]
    if state == "COMPLETE":
        steps.insert(0, ({"record"}, "RECORD", "COMPLETE"))
    for events, origin, target in steps:
        row = next_row()
        while row.get("event") == "resume":
            pause = next_row()
            if (row.get("from"), row.get("to"), pause.get("event"), pause.get("from"), pause.get("to"),
                    pause.get("evidence", {}).get("resume_to")) != (
                "BLOCKED", state, "block", state, "BLOCKED", state,
            ):
                raise Error("Cannot record orchestration outcome across an unpaired block or resume")
            row = next_row()
        if state != target or row.get("event") not in events or (row.get("from"), row.get("to")) != (origin, target):
            raise Error("Cannot record orchestration outcome without the current execution and review")
        state = origin
        chain.append(row)
    review, verify, _ = chain[-3:]
    results = verify.get("evidence", {}).get("results")
    if (review.get("evidence", {}).get("disposition") != "accepted" or not isinstance(results, dict)
            or set(results) != set(task["criteria"])
            or not all(isinstance(row, dict) and row.get("passed") is True for row in results.values())):
        raise Error("Cannot record orchestration outcome without an accepted review and passing criteria")
    return review, verify


def _workflow_check(conn, entry):
    selected = entry["decision"]
    if not selected["parent"]:
        raise Error("Record the recommendation against an existing workflow before verification")
    task = required(conn, "workflow", selected["parent"])
    plan_event = plan_event_fingerprint(task)
    if (workspace.digest(task.get("plan")) != selected["parent_plan_fingerprint"] or not plan_event
            or selected.get("parent_plan_event_fingerprint") != plan_event):
        raise Error("Workflow no longer matches the recorded plan attempt; record a new recommendation")
    if task["stage"] not in {"RECORD", "COMPLETE"}:
        raise Error("Finish workflow verification and review before recording an outcome")
    if task["attempt"] < 1:
        raise Error("Workflow has no reviewed execution")
    review, verify = _reviewed_chain(task)
    if verify["at"] <= entry["at"]:
        raise Error("Record the recommendation before the workflow verification it describes")
    return {"kind": "reviewed-workflow", "reference": task["id"], "review": review["evidence"],
            "criteria": verify["evidence"]["results"], "revision_count": task["attempt"] - 1}


def record(cfg, conn, key, data):
    fields(data, "strategy assignment host model assessment rationale reported", "orchestration outcome")
    entry = required(conn, RECOMMENDATION, identifier(key))
    if entry["project"] != cfg["project"]["id"] or workspace.digest(entry["decision"]) != entry["digest"]:
        raise Error("Recorded recommendation scope or digest changed")
    strategy = data.get("strategy")
    if not isinstance(strategy, str) or strategy not in STRATEGIES:
        raise Error("Supply the actual strategy used")
    assessment = data.get("assessment", "unknown")
    if assessment not in ("useful", "not-useful", "unknown"):
        raise Error("Supply useful, not-useful or unknown outcome assessment")
    rationale = env.bounded_text(data.get("rationale"), "outcome evidence", 500)
    host = data.get("host")
    if host is not None and host not in env.AGENTS:
        raise Error("Choose the actual native host")
    model = routing.model_id(data["model"]) if data.get("model") is not None else None
    if model and not host:
        raise Error("Identify the host when reporting the actual model")
    assignment = data.get("assignment")
    parent = entry["decision"]["parent"]
    if strategy == "reviewed-specialist-handoff":
        target = required(conn, coordination.KIND, identifier(assignment))
        verified = _receipt(conn, entry, target)
        if host is not None and host != target["provider"]:
            raise Error("Reported host differs from the approved assignment")
        authority = {"kind": "verified-assignment", "reference": target["id"], "digest": verified["digest"],
                     "review": target["review_result"], "criteria": target["result"]["criteria"],
                     "state": target["state"], "reported_execution": "operator-attested",
                     "target": target["target"]["id"], "host": target["provider"], "role": target["specialty"],
                     "approved_model": target["model"], "resources": target["requirements"],
                     "handoff_metrics": target.get("handoff_metrics"), "revisions": target.get("revisions", 0)}
    elif assignment:
        raise Error("An assignment outcome must use the reviewed-specialist-handoff strategy")
    else:
        authority = _workflow_check(conn, entry)
    reported = fields(data.get("reported", {}), " ".join((*METRICS, *TIMINGS)), "reported usage")
    for name, value in reported.items():
        if value is not None:
            env._integer(value, name, 0, 10**12)
    usage_id = None
    if any(reported.get(metric) is not None for metric in METRICS):
        usage_id = "orchestration-" + workspace.digest(key)[:40]
        knowledge.usage(conn, usage_id, {**reported, "source": f"aek:orchestration/{key}",
                                         "provider": routing.PROVIDERS.get(host or authority.get("host"), "unknown")})
    return put(conn, OUTCOME, key, {
        "id": key, "workflow": parent, "recommendation_digest": entry["digest"], "at": now(),
        "recommended": entry["decision"]["strategy"], "actual": strategy, "authority": authority,
        "assessment": assessment, "rationale": rationale, "host": host, "model": model,
        "context_tokens_estimate": entry["decision"]["overhead"]["handoff_tokens_estimate"],
        "reported_usage": {name: reported.get(name) for name in (*METRICS, *TIMINGS)},
        "usage_record": usage_id, "comparison": entry["decision"]["history"]["comparison"],
        "usage_source": "operator-reported",
    })


def feedback(conn, comparison):
    """Return bounded, distinct verified outcomes under matching conditions."""
    recent = conn.execute(
        "SELECT data FROM records WHERE kind=? AND json_extract(data, '$.comparison')=? "
        "AND json_extract(data, '$.assessment')='not-useful' ORDER BY json_extract(data, '$.at') DESC LIMIT 32",
        (OUTCOME, comparison),
    )
    found = {}
    for (raw,) in recent:
        row = json.loads(raw)
        entry = get(conn, RECOMMENDATION, row["id"])
        evidence = row["authority"]
        if not entry or evidence["kind"] != "verified-assignment" or not row["workflow"]:
            continue
        assignment = get(conn, coordination.KIND, evidence["reference"])
        if not assignment or assignment["state"] not in {"verified", "integration-approved"}:
            continue
        receipt = _receipt(conn, entry, assignment)
        # Advice only compares runs that report the planned model and host, with a reviewed exact receipt.
        if (receipt["digest"] == evidence["digest"] and row["host"] == assignment["provider"]
                and assignment["review_result"].get("contribution") == "not-useful"
                and row["model"] is not None and row["model"] == assignment["model"]
                and row["workflow"] not in found):
            found[row["workflow"]] = row["id"]
    return list(found.values())[:8]


def report(conn, key=None):
    if key is not None:
        entry = required(conn, RECOMMENDATION, identifier(key))
        assignments = [row for row in records(conn, coordination.KIND)
                       if (row.get("orchestration") or {}).get("id") == key
                       and row["orchestration"]["digest"] == entry["digest"]]
        return {"recommendation": entry, "outcome": get(conn, OUTCOME, key),
                "assignments": [{"id": row["id"], "state": row["state"], "host": row["provider"],
                                 "target": row["target"]["id"], "integration": row.get("integration")}
                                for row in assignments]}
    outcomes = records(conn, OUTCOME)
    return {"recommendations": conn.execute("SELECT COUNT(*) FROM records WHERE kind=?", (RECOMMENDATION,)).fetchone()[0],
            "reviewed_outcomes": len(outcomes), "actual_strategies": dict(Counter(row["actual"] for row in outcomes)),
            "reported_usage_records": sum(row["usage_record"] is not None for row in outcomes),
            "usage_report": "aek usage report"}


NATIVE_COUNTERS = ("input_tokens", "output_tokens", "cached_input_tokens", "total_tokens", "tool_calls")


def _native_evidence(root, cfg, conn, task, assignments, usage):
    from aek import task_utilization, usage_observations

    # Inspect all task receipts, not just the report's most recent display page.
    scope = task_utilization.scope(root, cfg)
    evidence = {
        key: {"matching_receipts": 0, "mismatched_receipts": 0, "incomplete_receipts": 0,
              "counters_present": set()}
        for key in assignments
    }
    for row in records(conn, usage_observations.KIND):
        meta = row["measurement"]
        if (row["scope"] != scope or meta["task"] != task or meta["origin"] != "native-reported"
                or meta["assignment"] not in evidence):
            continue
        key = meta["assignment"]
        assignment = assignments[key]
        check = evidence[key]
        provider = routing.PROVIDERS.get(assignment["approved_host"])
        model = assignment["approved_model"]
        if ((provider and row["provider"] != provider)
                or (model and meta["model"] and model != meta["model"])):
            check["mismatched_receipts"] += 1
        elif not provider or not meta["session"] or (model and not meta["model"]):
            check["incomplete_receipts"] += 1
        else:
            check["matching_receipts"] += 1
            check["counters_present"].update(set(NATIVE_COUNTERS) & row["metrics"].keys())

    native = usage["by_origin"].get("native-reported", {})
    totals = native.get("known_totals", {})
    return {
        "native_identity_verification": "unavailable",
        "qualification": ("Receipt metadata is explicitly imported and not authenticated. Matching an approved "
                          "provider and model does not verify who ran the task. Repository review checks repository "
                          "evidence, not native session identity. Task counters include all selected native-report "
                          "observations, including those without a matching assignment. Assignment counter coverage "
                          "describes field presence in matching receipts before usage aggregation."),
        "reported_task_counters": {key: totals.get(key) for key in NATIVE_COUNTERS},
        "observations_per_metric": native.get("observations_per_metric", {}),
        "coverage": {
            "assignments": len(assignments),
            "operator_attested": sum(row["execution"] == "operator-attested" for row in assignments.values()),
            "reviewed": sum(row["reviewed"] for row in assignments.values()),
            "recorded_repository_verification": sum(row["repository_verification"] == "recorded"
                                                   for row in assignments.values()),
            "with_matching_receipts": sum(bool(row["matching_receipts"]) for row in evidence.values()),
            "with_mismatched_receipts": sum(bool(row["mismatched_receipts"]) for row in evidence.values()),
            "with_incomplete_receipts": sum(bool(row["incomplete_receipts"]) for row in evidence.values()),
            "with_reported_counters": {key: sum(key in row["counters_present"] for row in evidence.values())
                                       for key in NATIVE_COUNTERS},
        },
        "assignments": {key: row | {"counters_present": sorted(row["counters_present"])}
                        for key, row in evidence.items()},
    }


def task_activity(root, cfg, conn, task):
    from aek import task_utilization, usage_observations

    parent = task_utilization.current_task(conn, cfg, task)
    if parent is None:
        raise Error("Select a workflow in this project checkout")
    recommendations = {row["id"]: row for row in records(conn, RECOMMENDATION)
                       if row["project"] == cfg["project"]["id"] and row["decision"]["parent"] == task}
    outcomes = [row for row in records(conn, OUTCOME) if row["id"] in recommendations
                and row["recommendation_digest"] == recommendations[row["id"]]["digest"]]
    assignments = []
    for row in records(conn, coordination.KIND):
        if row["project"] != cfg["project"]["id"] or row["task_id"] != task:
            continue
        linked = row.get("orchestration") or {}
        recommendation = recommendations.get(linked.get("id"))
        review = row.get("review_result", {})
        verified = row["state"] in {"verified", "integration-approved"} and bool(review)
        assignments.append({
            "id": row["id"], "state": row["state"], "approved_host": row["provider"],
            "approved_model": row["model"], "approved_contract": row.get("approval"),
            "recommendation": recommendation["id"] if recommendation and recommendation["digest"] == linked["digest"] else None,
            "execution": "operator-attested" if row.get("execution") else None,
            "repository_verification": "recorded" if verified and review.get("repository_verification") else None,
            "reviewed": verified, "reviewer": review.get("reviewer") if verified else None,
            "contribution": review.get("contribution") if verified else None,
            "native_session": None,
        })
    usage = usage_observations.report(conn, root, cfg, task=task)
    return {
        "project": cfg["project"]["id"], "task": task, "stage": parent["stage"],
        "recommendations": sorted(recommendations), "assignments": assignments,
        "outcomes": [{"id": row["id"], "assessment": row["assessment"]} for row in outcomes],
        "utilization": task_utilization.report(root, cfg, conn, task),
        "usage": usage,
        "native_evidence": _native_evidence(root, cfg, conn, task, {row["id"]: row for row in assignments}, usage),
    }
