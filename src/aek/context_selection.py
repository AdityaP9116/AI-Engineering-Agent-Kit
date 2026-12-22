"""Task-directed retrieval over existing AEK evidence backends."""

from datetime import UTC, datetime, timedelta
from time import perf_counter
from types import SimpleNamespace
from uuid import uuid4

from aek import context_artifacts as artifacts
from aek import intelligence, knowledge, scientific, task_utilization, workflow, workflow_modules
from aek import intelligence_source as source
from aek.core import MODES, Error, Store, get, identifier, now, put, records, redact, required
from aek.memory import LocalMemory
from aek.workspace import digest

INTENTS = ("project", "source", "architecture", "symbol", "failure", "documentation", "history", "science", "handoff")
BACKENDS = (*intelligence.BACKENDS, "log", "local-docs", "context7", "official-manual", "memory", "science", "git")
RECEIPT = "context-receipt"
MAX_RECEIPT_OPERATIONS = 64
TRUST = {
    "native": "local-source", "graphify": "derived-relationship", "serena": "host-reported-symbol",
    "knowledge": "project-record", "notion": "external-project-record", "log": "untrusted-tool-output",
    "local-docs": "local-documentation", "context7": "external-documentation", "memory": "historical-observation",
    "science": "scientific-evidence", "git": "source-diff",
}
ASSESSMENT = {"local-source": 3, "scientific-evidence": 3, "project-record": 2, "local-documentation": 2}


def budgets(cfg, supplied=None):
    defaults = MODES[cfg["project"]["mode"]] | cfg.get("context", {})
    total = defaults["focused"] if supplied is None else supplied
    if not 100 <= total <= 100_000:
        raise Error("Context budget must be 100–100000 estimated tokens")
    return {"total": total, "orientation": min(defaults["snapshot"], total // 3),
            "single_expansion": min(1200, total // 2), "cumulative_expansion": total // 2}


def validate(args):
    if len(args.query) > 240 or redact(args.query) != args.query or any(ord(char) < 32 for char in args.query):
        raise Error("Use a short query without credentials or control characters")
    if not 1 <= args.limit <= 25 or not 1 <= args.backend_limit <= 50:
        raise Error("Use 1–25 selected results and 1–50 candidates per backend")
    if args.exit_status is not None and not -(2**31) <= args.exit_status < 2**32:
        raise Error("Invalid operator-attested exit status")
    if args.allow_notion and args.backend != "notion":
        raise Error("A Notion request requires both --backend notion and --allow-notion")
    if args.serena_result and args.backend not in {None, "serena"}:
        raise Error("A Serena result requires Serena routing")
    if args.intent == "documentation":
        if not args.library:
            raise Error("Supply --library for documentation retrieval")
        if args.path and (args.library_id or args.approved_digest):
            raise Error("Select local documentation or a Context7 request")
        if args.approved_digest and not args.library_id:
            raise Error("Supply a Context7 library ID for exact request approval")
    elif any((args.library, args.library_id, args.version, args.local_version, args.official_url,
              args.request_id, args.approved_digest)):
        raise Error("Documentation options require --intent documentation")
    if args.level < 2 and (args.allow_notion or args.approved_digest):
        raise Error("External evidence retrieval requires level 2")
    if args.backend and args.intent not in {"failure", "science", "documentation"}:
        local_overrides = {"history": {"memory"}, "handoff": {"memory", "git"}}
        if args.backend not in {*intelligence.BACKENDS, *local_overrides.get(args.intent, ())}:
            raise Error("Backend cannot satisfy the selected context intent")
    if args.intent in {"failure", "science", "documentation"} and args.backend:
        compatible = {"failure": {"log"}, "science": {"science"},
                      "documentation": {"local-docs", "context7", "official-manual"}}
        if args.backend not in compatible[args.intent]:
            raise Error("Backend cannot satisfy the selected context intent")
        if args.intent == "documentation":
            implied = "local-docs" if args.path else "context7" if args.library_id else "official-manual"
            if args.backend != implied:
                raise Error("Documentation backend differs from the supplied source options")


def intent_for(args):
    if args.intent:
        return args.intent
    if args.library:
        return "documentation"
    if args.phase:
        return "science"
    if args.artifact:
        return "failure"
    detected = intelligence.classify(args.query)
    if detected in intelligence.GRAPH_INTENTS:
        return "architecture"
    if detected in {"definition", "references", "implementation", "overview"}:
        return "symbol"
    if detected == "decision":
        return "history"
    return "source" if args.query or args.path else "project"


def intelligence_args(args, budget, attempted):
    detected = intelligence.classify(args.query)
    intents = {"architecture": detected if detected in intelligence.GRAPH_INTENTS - {"path"} else "architecture",
               "symbol": detected if detected in {"definition", "implementation", "references"} else "definition"}
    intent = intents.get(args.intent, detected if detected == "file" else "text")
    if args.backend == "notion":
        intent = "decision"
    elif args.intent == "source" and args.path and not args.query:
        intent = "source"
    return SimpleNamespace(
        action="query" if args.action == "retrieve" else "route", term=args.query, intent=intent,
        backend=args.backend, path=args.path, line=1, target=None, depth=2, limit=args.backend_limit,
        budget=budget, language=args.language, host_tool=args.host_tool, serena_result=args.serena_result,
        allow_stale=False, allow_notion=args.allow_notion, prior=attempted,
    )


def _task_state(root, conn, task):
    contract = task.get("contract") or {}
    stage = task["stage"]
    if stage == "COMPLETE":
        return "historical"
    if stage == "BLOCKED":
        return "blocked"
    if any((get(conn, "workflow", key) or {}).get("stage") != "COMPLETE"
           for key in contract.get("dependencies", [])):
        return "dependency-blocked"
    if workflow.requires_formal_plan(task) and not task["change"]:
        return "approval-required"
    if task["change"] or (contract and workflow_modules.current(contract) == "implementation"):
        try:
            workflow_modules.check_plan_binding(root, conn, task)
        except (Error, OSError):
            return "approval-required"
    if contract:
        pins = workflow_modules.inputs(contract)
        if stage in {"VERIFY", "REVIEW", "RECORD"}:
            submission = contract.get("submission")
            if not submission or not submission.get("outputs"):
                return "evidence-stale"
            pins = pins + submission["outputs"]
        try:
            workflow_modules.require_current(root, conn, pins)
        except Error:
            return "evidence-stale"
        except OSError:
            return "evidence-unavailable"
    return "in-progress" if stage in {"EXECUTE", "VERIFY", "REVIEW", "RECORD", "MODULE_COMPLETE"} else "ready"


def _phase_link(task, phase):
    contract = task.get("contract") or {}
    reference = f"phase:{phase}"
    if any(pin["ref"] == reference for row in contract.get("completed", [])
           if row["module"] in {"research", "experimentation"} for pin in row["outputs"]):
        return "produced"
    research = task.get("research", {})
    if research.get("phase") == phase:
        return "experiment-handoff" if research.get("experiment") else "recorded"
    if any(pin["ref"] == reference for pin in contract.get("inputs", [])):
        return "consumes"
    return "unlinked"


def _select_task(root, conn, project, args):
    explicit = required(conn, "workflow", identifier(args.workflow)) if args.workflow else None
    phase = required(conn, "phase", identifier(args.phase))["id"] if args.phase else None
    if explicit:
        if explicit.get("contract", {}).get("project", project) != project:
            raise Error("Selected task belongs to a different project")
        state = {"source": "explicit", "state": _task_state(root, conn, explicit)}
        if phase:
            state["phase_link"] = _phase_link(explicit, phase)
        return explicit, state
    rows = [row for row in records(conn, "workflow")
            if row.get("contract", {}).get("project", project) == project]
    if phase:
        linked = [(row, _phase_link(row, phase)) for row in sorted(rows, key=lambda item: item["id"])]
        matches = [(row, link) for row, link in linked if link == "produced"]
        matches = matches or [(row, link) for row, link in linked if link == "recorded"]
        if len(matches) == 1:
            row, link = matches[0]
            return row, {"source": "phase-link", "state": _task_state(root, conn, row), "phase_link": link}
        if matches:
            return None, {"source": "phase", "state": "ambiguous",
                          "candidates": [row["id"] for row, _ in matches[:6]]}
        related = [row["id"] for row, link in linked if link != "unlinked"]
        return None, {"source": "phase", "state": "related-only" if related else "unlinked",
                      "candidates": related[:6]}
    ranked = {}
    for row in rows:
        ranked.setdefault(_task_state(root, conn, row), []).append(row)
    for tier in ("in-progress", "ready"):
        candidates = sorted(ranked.get(tier, []), key=lambda item: item["id"])
        if len(candidates) == 1:
            return candidates[0], {"source": "project", "state": tier}
        if candidates:
            return None, {"source": "project", "state": "multiple",
                          "candidates": [row["id"] for row in candidates[:6]], "total": len(candidates)}
    return None, {"source": "project", "state": "no-actionable-task",
                  "counts": {state: len(rows) for state, rows in sorted(ranked.items())}}


def orientation(root, conn, cfg, args, limit, git_state):
    base = knowledge.brief(cfg, conn, level=1)["snapshot"]
    project = cfg["project"]
    result = {"project": project["id"], "mode": project["mode"]}
    selected, task_selection = _select_task(root, conn, project["id"], args)
    plan = get(conn, "plan", selected["change"]) if selected and selected.get("change") else None
    contract = selected.get("contract", {}) if selected else {}
    handoff_status = None
    if contract and args.workflow and args.intent == "handoff":
        handoff, handoff_status = _operational_handoff(root, conn, project["id"], selected)
    else:
        handoff = knowledge.latest_handoff(conn, selected["id"]) if selected and args.level >= 1 else None
    state = task_selection["state"]
    guidance = {
        "approval-required": "Review the missing or stale approval before advancing the task.",
        "dependency-blocked": "Inspect incomplete prerequisites before advancing the task.",
        "evidence-stale": "Review missing or changed task evidence before advancing.",
        "evidence-unavailable": "Resolve local evidence access before advancing.",
        "blocked": "Inspect the recorded blocker before resuming.",
        "historical": "Inspect the recorded outputs and verification.",
        "multiple": "Select the intended task with --workflow.",
        "ambiguous": "Select a task explicitly or inspect the phase alone.",
        "related-only": "Inspect the phase or select a related task explicitly with --workflow.",
        "unlinked": "Inspect the selected phase independently of workflow state.",
        "no-actionable-task": "Use workflow list to inspect waiting and completed work.",
    }.get(state, "Inspect the task contract and approvals before the next transition.")
    if handoff_status == "stale-capture":
        guidance = "The older handoff is historical. Capture a fresh handoff before relying on its next action."
    omitted = []
    for name, value in (
        ("phase", args.phase), ("task_selection", task_selection),
        ("workflow", {key: selected[key] for key in ("id", "stage")} if selected else None),
        ("research_guidance", scientific.current_guidance(cfg, required(conn, "phase", args.phase))
         if args.phase else None),
        ("revision", git_state.get("revision")), ("branch", git_state.get("branch")),
        ("task", selected["objective"][:240] if selected else None),
        ("criteria", [value[:100] for value in selected["criteria"][:3]] if selected else None),
        ("file_scope", contract.get("files")), ("task_constraints", contract.get("constraints")),
        ("non_goals", contract.get("non_goals")), ("deliverables", contract.get("deliverables")),
        ("next_action", guidance),
        ("approved_plan", plan["id"] if plan and state in {"ready", "in-progress"} else None),
        ("dependencies", contract.get("dependencies")),
        ("handoff_state", handoff_status),
        ("handoff", {"id": handoff["id"], "next_action": handoff["next_action"]} if handoff else None),
        ("constraints", base.get("constraints")), ("snapshot", base), ("checkout", str(root)),
    ):
        if value is None:
            continue
        candidate = result | {name: value}
        if knowledge.estimated_tokens(candidate) <= limit:
            result = candidate
        else:
            omitted.append(name)
    return result, omitted


def _operational_handoff(root, conn, project, task):
    from aek.workflow_continuity import select_handoff

    handoff, status = select_handoff(root, conn, project, task)
    if status == "stale-capture" or (
        status == "legacy" and task["stage"] not in {"MODULE_COMPLETE", "COMPLETE"}
    ):
        return None, status
    return handoff, status


def local_candidates(root, cfg, conn, args, budget):
    limit = args.backend_limit
    if args.intent == "science":
        phase = required(conn, "phase", identifier(args.phase or ""))
        request = SimpleNamespace(query=args.query, source=None, author=None, year=None, document=None,
                                  level=2, memory=False, limit=None)
        limits = scientific.budget(cfg, phase)
        request.limit = min(limit, limits["expansions"])
        result = scientific.search(root, cfg, conn, phase, request, limits, current_only=True)
        return [("science", row | {"_phase": phase["id"]}) for row in result["matches"]], {
            "stale_documents": result["stale_documents"], "phase": phase["id"],
            "historical_matches_omitted": result["historical_matches_omitted"],
        }
    hits, details = [], {}
    if args.intent == "handoff" and args.workflow and args.backend in {None, "knowledge"}:
        task = required(conn, "workflow", identifier(args.workflow))
        if task.get("contract"):
            project = cfg["project"]["id"]
            handoff, state = _operational_handoff(root, conn, project, task)
            if not handoff:
                return [], {
                    "handoff_state": state, "local_knowledge": "historical-only" if state != "missing" else "no-local-match",
                    "fallback": "Inspect workflow resume and capture current evidence; do not reuse historical guidance.",
                }
            item = {key: handoff[key] for key in ("id", "kind", "title", "summary", "sources", "updated_at")}
            item.update(project=project, status="captured" if state == "captured" else "legacy-recorded")
            return [("knowledge", item)], {"handoff_state": state, "local_knowledge": "matched"}
    if args.backend in {None, "knowledge"}:
        brief = knowledge.brief(cfg, conn, args.query, budget=budget, task=args.workflow,
                                include_unmatched_handoff=args.intent != "history")
        rows = brief["records"]
        if args.intent == "handoff":
            rows = [row for row in rows if row["kind"] == "handoff"]
        hits.extend(("knowledge", row) for row in rows[:limit])
        details["truncated"] = brief["omitted_count"] > 0 or len(rows) > limit
        details["potential_conflicts"] = brief["potential_conflicts"]
        details["local_knowledge"] = ("matched" if rows else "budget-limited" if brief["omitted_count"] else
                                      "historical-only" if brief["historical_matches"] else "no-local-match")
        if not rows:
            details["fallback"] = "Inspect a known local artifact or select a separately authorized Notion read."
    if args.backend == "memory" or (not hits and args.intent in {"history", "handoff"} and not args.backend):
        try:
            episodes = LocalMemory(root, cfg, conn).ranked(args.query, task=args.workflow, limit=limit)
        except (Error, OSError) as exc:
            details["memory_fallback"] = intelligence._failure_reason("Local memory", exc)
            if args.backend == "memory":
                fallback = SimpleNamespace(**(vars(args) | {"backend": "knowledge"}))
                rows, reason = local_candidates(root, cfg, conn, fallback, budget)
                return rows, reason | details | {"fallback_backend": "knowledge"}
        else:
            hits.extend(("memory", row) for _, row in episodes)
    return hits, details


def verified_symbol_lines(root, rows, revision):
    """Read exact local bytes at the reported positions while preserving host provenance."""
    inputs, result, unavailable = {}, [], 0
    for row in rows:
        name, number = row["path"], row.get("line")
        if name not in inputs:
            try:
                value, raw = source.read(root, name)
                clean = redact(value).splitlines()
                inputs[name] = (clean, source.digest(raw)) if len(clean) == len(value.splitlines()) else None
            except (Error, OSError):
                inputs[name] = None
        original = inputs[name]
        if original is None or not number or number > len(original[0]):
            result.append(("serena", row))
            unavailable += 1
            continue
        lines, sha = original
        line = lines[number - 1]
        anchor = {"path": name, "line": number, "sha256": sha, "text": line[:350],
                  "excerpt_truncated": len(line) > 350, "version": revision}
        result.extend((("native", anchor), ("serena", row | anchor)))
    return result, unavailable


def normalize(backend, row, project, git_state, level):
    kind = row.get("kind", "source" if backend == "native" else backend)
    title = row.get("title") or row.get("heading") or row.get("symbol") or row.get("name") or ""
    ref = row.get("path") or row.get("reference") or row.get("url") or row.get("id") or row.get("key")
    coordinate = {key: row[key] for key in ("line", "symbol", "location", "from_symbol", "from_path",
                  "relation", "edge_path", "edge_line", "direction") if row.get(key) is not None}
    extract = row.get("text") or row.get("excerpt") or row.get("summary") or row.get("claim") or row.get("abstract") or ""
    text = redact(extract)
    extract, title = text[:480], redact(title)[:180]
    freshness = row.get("evidence_freshness", {}).get("state") or row.get("freshness") or row.get("citation_state")
    if not freshness:
        freshness = {"native": "current-snapshot", "graphify": "current-index", "serena": "host-reported",
                     "log": "artifact-verified", "notion": "live-read", "local-docs": "current-local-copy"
                     }.get(backend, "unverified")
    revision = row.get("evidence_version") or row.get("version")
    if backend in {"native", "graphify", "local-docs", "git"} and not revision:
        revision = git_state.get("revision")
    source_sha = row.get("sha256")
    fingerprint = digest([extract, title if not extract else None, source_sha, coordinate.get("relation")])
    # Canonical locations can cross backends. Unnamed and semantic-only evidence remain distinct.
    cross_source = bool(ref and extract and (coordinate or ref.startswith("https://")))
    location = coordinate
    if coordinate.get("line") is not None and not coordinate.get("relation"):
        location = {"line": coordinate["line"]}
    canonical = [project, ref, revision, row.get("document_version"), location, fingerprint,
                 None if cross_source else backend]
    item = {
        "id": digest(canonical), "type": kind, "backend": backend, "project": project,
        "source": ref, "location": coordinate, "revision_or_version": revision, "fingerprint": fingerprint,
        "freshness": freshness, "trust": TRUST[backend], "retrieved_at": now(),
        "provenance": [{"backend": backend, "source": ref, "trust": TRUST[backend]}],
    }
    if coordinate.get("symbol"):
        item["provenance"][0]["symbol"] = coordinate["symbol"]
    for name in ("source_sha256", "title", "excerpt", "source_links", "detail"):
        value = {"source_sha256": source_sha, "title": title,
                 "excerpt": extract if level >= 2 else None,
                 "source_links": row.get("sources") or row.get("evidence"),
                 "detail": row.get("status") or row.get("state") or row.get("verification")}[name]
        if value:
            item[name] = value[:8] if isinstance(value, list) else value
    if row.get("excerpt_truncated") or len(text) > 480:
        item["excerpt_truncated"] = True
    if row.get("document_version"):
        item["document_version"] = row["document_version"]
    if backend in {"native", "log", "local-docs"} and source_sha and coordinate.get("line"):
        item["expansion"] = "verify-original-lines"
    if backend == "science" and kind == "document-evidence" and "_phase" in row:
        item["expansion"] = {"command": "aek research evidence", "document": row["id"],
                             "location": row["location"], "phase": row["_phase"]}
    return item, extract


def selection(candidates, query, path, project, git_state, level, budget, limit, already):
    words = set(knowledge.WORDS.findall(query.casefold()))
    selected, ranked, omitted = [], {}, {"duplicate": 0, "already_returned": 0, "budget": 0, "limit": 0,
                                       "irrelevant": 0, "historical": 0}
    for backend, row in candidates:
        item, text = normalize(backend, row, project, git_state, level)
        ref = item["source"] or ""
        title = item.get("title", "")
        terms = set(knowledge.WORDS.findall(f"{title} {ref} {text}".casefold()))
        matching = len(terms & words)
        exact = int(bool(path and ref == path)) * 8 + int(bool(query and query.casefold() in {title.casefold(),
                                                                                           ref.casefold()})) * 5
        if item["freshness"] in {"historical-only", "superseded", "retracted", "mismatched"}:
            omitted["historical"] += 1
            continue
        if words and not matching and not exact and backend in {"knowledge", "memory", "native"}:
            omitted["irrelevant"] += 1
            continue
        primary = ASSESSMENT.get(item["trust"], 1)
        item["relevance"] = {"query_matches": matching, "exact_scope": exact, "source_priority": primary}
        if item["id"] in already:
            omitted["already_returned"] += 1
            continue
        if (prior := ranked.get(item["id"])) is not None:
            for evidence in item["provenance"]:
                if evidence not in prior["provenance"]:
                    prior["provenance"].append(evidence)
            omitted["duplicate"] += 1
            continue
        ranked[item["id"]] = item
    def ordering(item):
        rel = item["relevance"]
        position = item["location"].get("line") or 0
        return (-rel["exact_scope"], -rel["query_matches"], -rel["source_priority"],
                item["source"] or "", position, item["id"])
    # Upstream failure and architecture ordering carries semantic information.
    ordered = list(ranked.values()) if candidates and candidates[0][0] in {"log", "graphify", "context7"} else sorted(
        ranked.values(), key=ordering
    )
    for item in ordered:
        item["estimated_tokens"] = knowledge.estimated_tokens(item) + 8
        if len(selected) >= limit:
            omitted["limit"] += 1
        elif knowledge.estimated_tokens([*selected, item]) > budget:
            omitted["budget"] += 1
        else:
            selected.append(item)
    return selected, omitted


def scope(root, cfg):
    return digest([str(root.resolve()), cfg["project"], cfg.get("intelligence", {}), cfg.get("context", {}), 1])


def compact(item):
    """Project a selected item without changing its evidence identity or budget charge."""
    value = {key: field for key, field in item.items() if key not in {"estimated_tokens", "relevance"}}
    provenance = {key: item[key] for key in ("backend", "source", "trust")}
    if item["location"].get("symbol"):
        provenance["symbol"] = item["location"]["symbol"]
    if value.get("provenance") == [provenance]:
        del value["provenance"]
    return value


def check_receipt_capacity(row):
    if row["operations"] >= MAX_RECEIPT_OPERATIONS:
        raise Error("Receipt reached its operation limit. Use a new receipt")


def receipt(prior, key, owner, budget):
    if prior is not None:
        if prior["scope"] != owner or (budget is not None and prior["budget"] != budget):
            raise Error("Receipt scope or budget changed. Use a new receipt")
        if prior["saved"] <= (datetime.now(UTC) - timedelta(days=1)).isoformat():
            raise Error("Receipt expired. Use a new receipt")
        check_receipt_capacity(prior)
        if prior.get("external_reservation"):
            raise Error("Receipt has an external retrieval in progress")
        return prior
    if budget is None:
        raise Error("Unknown context receipt")
    return {"id": key, "scope": owner, "budget": budget, "used": 0, "expansion_used": 0, "saved": now(),
            "items": {}, "focused": [], "lines": {}, "attempted": [], "requests": 0, "operations": 0, "summary": {}}


def remember(conn, row, selected, used, metrics, attempted, *, task=None, review_task=None):
    check_receipt_capacity(row)
    if row["used"] + used > row["budget"]:
        raise Error("Receipt context budget exhausted. Use a new receipt")
    cutoff = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    artifacts.prune(conn, RECEIPT, cutoff, 31)
    row["used"] += used
    row["operations"] += 1
    for key, value in metrics.items():
        if type(value) is int:
            row["summary"][key] = row["summary"].get(key, 0) + value
    row["saved"] = now()
    row["attempted"] = sorted(set(row["attempted"]) | set(attempted))
    for item in selected:
        pointer = None
        if item.get("expansion") == "verify-original-lines":
            pointer = {key: item[key] for key in ("source", "location", "source_sha256", "revision_or_version", "backend")}
            if task:
                pointer["task"] = task
            if review_task and pointer["backend"] == "native":
                pointer["review_evidence"] = {"task": review_task, "digest": digest(item)}
            if item.get("excerpt") and not item.get("excerpt_truncated"):
                key = digest([pointer["source"], pointer["source_sha256"], pointer["revision_or_version"]])
                row["lines"].setdefault(key, []).append(pointer["location"]["line"])
        row["items"][item["id"]] = pointer
    put(conn, RECEIPT, row["id"], row, replace=True)


def unchanged_receipt(conn, key, expected):
    current = get(conn, RECEIPT, key)
    if current != expected:
        raise Error("Receipt changed during retrieval. Rerun the local selection")
    return current


def reserve_external(conn, row, expected):
    unchanged_receipt(conn, row["id"], expected)
    check_receipt_capacity(row)
    if row["requests"] >= 1:
        raise Error("This receipt already authorized one external request. Use a new reviewed receipt")
    reserved = row | {"requests": row["requests"] + 1, "external_reservation": uuid4().hex, "saved": now()}
    return put(conn, RECEIPT, row["id"], reserved, replace=True)


def release_external(store, reserved):
    with store.transaction() as conn:
        current = get(conn, RECEIPT, reserved["id"])
        if current and current.get("external_reservation") == reserved["external_reservation"]:
            # An interrupted request may have reached the server. Keep its charge.
            del current["external_reservation"]
            put(conn, RECEIPT, current["id"], current, replace=True)


def expand(root, cfg, args):
    started = perf_counter()
    if not 1 <= args.radius <= 40:
        raise Error("Expansion radius must be 1–40 lines")
    store = Store(root)
    activity_status = None
    with store.transaction() as conn:
        key = identifier(args.receipt)
        tracked = receipt(get(conn, RECEIPT, key), key, scope(root, cfg), None)
        pointer = tracked["items"].get(args.item)
        if not pointer:
            raise Error("Item has no original-line expansion in this receipt")
        name = pointer["source"]
        revision = source.revision(root)["revision"]
        if pointer["backend"] == "log":
            lines, _, sha = artifacts.log_lines(root, cfg, name)
        else:
            if pointer["revision_or_version"] != revision or name not in source.inventory(
                root, source.settings(cfg.get("intelligence", {}))
            ):
                raise Error("Source revision or scope changed. Retrieve a fresh reference")
            text, raw = source.read(root, name)
            if len(redact(text).splitlines()) != len(text.splitlines()):
                raise Error("Source cannot preserve original line positions after redaction")
            lines, sha = redact(text).splitlines(), source.digest(raw)
        if sha != pointer["source_sha256"]:
            raise Error("Original bytes changed. Retrieve a fresh reference")
        key = digest([name, sha, pointer["revision_or_version"]])
        seen = set(tracked["lines"].get(key, ()))
        caps = budgets(cfg, tracked["budget"])
        left = min(caps["single_expansion"], caps["cumulative_expansion"] - tracked["expansion_used"],
                   tracked["budget"] - tracked["used"])
        anchor = pointer["location"]["line"]
        window = range(max(1, anchor - args.radius), min(len(lines), anchor + args.radius) + 1)
        result = []
        for number in sorted(window, key=lambda n: (abs(n - anchor), n)):
            if number in seen:
                continue
            line = lines[number - 1]
            row = {"line": number, "text": line[:640], "truncated": len(line) > 640}
            if knowledge.estimated_tokens([*result, row]) <= left:
                result.append(row)
        result.sort(key=lambda row: row["line"])
        tokens = knowledge.estimated_tokens(result) if result else 0
        tracked["lines"][key] = sorted(seen | {row["line"] for row in result})
        tracked["expansion_used"] += tokens
        metrics = {"expansion_operations": 1, "selected_tokens_estimate": tokens,
                   "selected_bytes": selected_bytes(result)}
        remember(conn, tracked, [], tokens, metrics, [])
        task = pointer.get("task")
        if task and task_utilization.enabled(cfg):
            ids = (digest([key, row["line"]]) for row in result)
            observation = task_utilization.observation(
                root, cfg, uuid4().hex, task, "expand", "completed", args.receipt, pointer["backend"],
                metrics | {"items_selected": len(result), "already_returned": len(set(window) & seen)},
                perf_counter() - started, ids,
            )
            activity_status = task_utilization.observe(conn, cfg, observation)
    result = {"source": name, "sha256": sha, "anchor": anchor, "lines": result, "already_returned": len(set(window) & seen),
            "omitted_lines": len(window) - len(result), "truncated": len(result) + len(set(window) & seen) < len(window)
            or any(row["truncated"] for row in result), "selected_tokens_estimate": tokens,
            "remaining_estimate": tracked["budget"] - tracked["used"], "trust": "untrusted-original"}
    if activity_status:
        result["utilization"] = {"task": task, "state": activity_status}
    return result


def selected_bytes(value):
    import json

    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())
