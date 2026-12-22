"""Research workbench commands layered onto the existing research phases."""

from __future__ import annotations

from aek import environment_registry as env
from aek import knowledge, research, scholarly, workflow
from aek import research_corpus as corpus
from aek import scientific_records as science
from aek.core import MODES, Error, Store, get, identifier, now, put, records, required
from aek.scientific_evidence import EvidenceReview
from aek.workspace import digest

LIMITS = {
    "economy": (3, 6, 3, 750_000, 8, 8, 2),
    "balanced": (6, 16, 8, 2_000_000, 14, 12, 4),
    "deep-research": (12, 32, 16, 4_000_000, 24, 18, 8),
}
METRICS = ("external_requests", "sources", "documents", "corpus_bytes", "expansions", "timeout_seconds", "iterations")
ACTIONS = {"plan", "discover", "corpus", "search", "evidence", "compare", "citations", "implement", "synthesize", "doctor"}


def defaults(cfg):
    mode = cfg["project"]["mode"]
    return dict(zip(METRICS, LIMITS[mode], strict=True)) | {
        "context_tokens": MODES[mode]["focused"], "specialists": MODES[mode]["specialists"],
    }


def budget(cfg, phase):
    caps = defaults(cfg)
    selected = phase.get("research_plan", {}).get("budget", caps)
    return {key: min(maximum, selected.get(key, maximum)) for key, maximum in caps.items()}


def _list(data, field, limit=10):
    return [scholarly.text(value, field, 360)
            for value in scholarly.items(data.get(field, []), limit, field)]


def plan(conn, cfg, phase, data, approval):
    labels = ("questions", "criteria", "include", "exclude", "search_terms", "evidence_requirements",
              "comparisons", "uncertainties", "deliverables", "methods", "planned_experiments", "assumptions")
    scholarly.fields(data, {*labels, "budget", "motivation", "scope", "stopping_condition",
                            "prior_knowledge", "reviewed_by", "revision_reason"}, "research plan")
    maximum = defaults(cfg)
    override = scholarly.fields(data.get("budget", {}), maximum, "research budget")
    selected = maximum | {key: scholarly.integer(value, 0 if key in {"external_requests", "specialists"} else 1,
                                                   maximum[key], key) for key, value in override.items()}
    previous = phase.get("research_plan")
    version = (previous or {}).get("version", 0) + 1
    if version > selected["iterations"]:
        raise Error("The approved phase refinement limit is reached")
    if phase["stage"] == "COMPLETE":
        raise Error("Start a linked phase before revising its research plan")
    values = {key: _list(data, key) for key in labels}
    values["questions"] = values["questions"] or phase["questions"]
    if previous:
        values["revision_reason"] = scholarly.text(data.get("revision_reason"), "scope or revision rationale")
    record = values | {"version": version, "phase": phase["id"], "project": cfg["project"]["id"],
                       "objective": phase["objective"], "budget": selected,
                       "prior_knowledge": knowledge.source_list(data.get("prior_knowledge", [])),
                       "previous": (previous or {}).get("digest"),
                       **{field: scholarly.text(data.get(field), field)
                          for field in ("motivation", "scope", "stopping_condition", "reviewed_by")}}
    preview = record | {"digest": digest(record)}
    if approval is None:
        return preview | {"applied": False}
    if approval != preview["digest"]:
        raise Error("Approve the exact research plan and scope preview")
    saved = preview | {"approved_at": now()}
    put(conn, "phase", phase["id"], phase | {"research_plan": saved, "updated_at": now()}, replace=True)
    return saved | {"applied": True}


def connected_sources(conn, phase):
    return {row["id"]: row for row in research.phase_items(conn, phase) if row["kind"] == "source"}


def current_guidance(cfg, phase):
    plan = phase.get("research_plan")
    approval = "not-recorded"
    if plan:
        observed = digest({key: value for key, value in plan.items() if key not in {"digest", "approved_at"}})
        binding = (plan.get("project"), plan.get("phase"), plan.get("objective"))
        approval = "approved" if plan.get("approved_at") and plan.get("digest") == observed and binding == (
            cfg["project"]["id"], phase["id"], phase["objective"],
        ) else "stale"
    stage = phase["stage"]
    if stage == "COMPLETE":
        action = "Inspect the completed synthesis or start a linked phase for new work."
    elif approval == "stale":
        action = "Review the changed research plan and approve a fresh scoped preview."
    elif approval == "not-recorded":
        action = "Review a scoped research plan before using operations that require plan approval."
    else:
        action = {
            "DISCOVERY": "Gather evidence within the approved research scope.",
            "ANALYSIS": "Assess sources and record evidence-backed findings.",
            "EXPERIMENTS": "Review experiment requirements and obtain applicable execution approval.",
            "SYNTHESIS": "Review freshness and limitations, then record the synthesis.",
        }[stage]
    return {"plan_approval": approval, "next_action": action}


def guidance_view(cfg, phase):
    guidance = current_guidance(cfg, phase)
    return {"recorded_next_action": phase["next_action"], "next_action": guidance["next_action"],
            "current_guidance": guidance}


def search(root, cfg, conn, phase, args, selected, *, current_only=False):
    query = scholarly.text(args.query, "research query", 240)
    requested = min(8, selected["expansions"]) if args.limit is None else args.limit
    limit = scholarly.integer(requested, 1, selected["expansions"], "Result limit")
    terms = set(knowledge.WORDS.findall(query.casefold()))
    sources = connected_sources(conn, phase["id"])
    review = EvidenceReview(root, conn, phase["id"])
    matches = []
    if not any((args.source, args.author, args.year, args.document)):
        base = knowledge.brief(cfg, conn, query, budget=max(100, selected["context_tokens"]))
        for row in base["records"]:
            if row["status"] == "validated" and row["project"] == cfg["project"]["id"]:
                matches.append(row)
    eligible = set()
    for key, row in sources.items():
        metadata = row.get("bibliography") or {}
        if args.source and key != args.source:
            continue
        if args.year is not None and metadata.get("year") != args.year:
            continue
        if args.author and not any(args.author.casefold() in value.casefold() for value in metadata.get("authors", [])):
            continue
        eligible.add(key)
        fields = (row["title"], row["method"], row["limitations"], metadata.get("abstract", ""),
                  metadata.get("venue", ""), *metadata.get("authors", []))
        if terms & set(knowledge.WORDS.findall(" ".join(fields).casefold())) or args.source:
            match = {"id": key, "kind": "source", "title": row["title"], "reference": row["reference"],
                     "abstract": metadata.get("abstract", "")[:420], "citation_state": science.required_status(conn, row)}
            if state := review.check(row):
                match["evidence_freshness"] = state
            matches.append(match)
    if not (args.author or args.year or args.document or args.source):
        for row in research.phase_items(conn, phase["id"]):
            if row["kind"] == "finding" and terms & set(knowledge.WORDS.findall(row["claim"].casefold())):
                entry = {"id": row["id"], "kind": "finding", "claim": row["claim"][:420],
                         "basis": row["basis"], "evidence": row["evidence"]}
                if state := review.check(row):
                    entry["evidence_freshness"] = state
                matches.append(entry)
    memory_status = "not-requested"
    if args.memory and not any((args.source, args.author, args.year, args.document)):
        from aek.memory import LocalMemory

        try:
            memory = LocalMemory(root, cfg, conn)
            matches.extend({"kind": "episodic", **item} for _, item in memory.ranked(query, limit=min(4, limit)))
            memory_status = "available"
        except (Error, OSError):
            memory_status = "unavailable"
    stale = []
    if args.level > 1:
        if args.level == 4 and not args.document:
            raise Error("Select one document for level 4 examination")
        indexed = [row for row in records(conn, corpus.DOCUMENT) if row["phase"] == phase["id"]
                   and row["source"] in eligible and (not args.document or args.document == row["id"])]
        if args.document and not indexed:
            raise Error("Document is unavailable in this phase and source selection")
        excerpts, stale = corpus.match_passages(root, indexed, query, args.level)
        matches.extend(review.passage(row, sources[row["source"]]) for row in excerpts)
    omitted = 0
    if current_only:
        current = [row for row in matches if row.get("evidence_freshness", {}).get("state") != "historical-only"]
        omitted = len(matches) - len(current)
        matches = current
    result, cost = [], 0
    for match in matches:
        amount = knowledge.estimated_tokens(match) + 1
        if cost + amount + 2 <= selected["context_tokens"]:
            result.append(match)
            cost += amount
        if len(result) == limit:
            break
    return {"phase": phase["id"], "matches": result, "stale_documents": stale,
            "context_tokens_estimate": knowledge.estimated_tokens(result), "context_limit": selected["context_tokens"],
            "memory": memory_status, "external_requests": 0, "trust": corpus.TRUST,
            **({"historical_matches_omitted": omitted} if current_only else {})}


def bibliography(conn, phase, bibtex):
    rows = [{"id": row["id"], "title": row["title"], "reference": row["reference"],
             "state": science.required_status(conn, row), "bibliography": row.get("bibliography") or {}}
            for row in connected_sources(conn, phase).values()]
    result = {"phase": phase, "sources": rows}
    if bibtex:
        entries = []
        for item in rows:
            data = item["bibliography"]
            fields = {"title": item["title"], "url": data.get("url", item["reference"])}
            if data.get("authors"):
                fields["author"] = " and ".join(data["authors"])
            fields.update({label: str(data[key]) for label, key in (("year", "year"), ("doi", "doi"),
                                                                   ("journal", "venue")) if key in data})
            escaped = [value.translate(str.maketrans({c: "\\" + c for c in "{}%_&#$\\~^"}))
                       for value in fields.values()]
            body = ",\n".join(f"  {key} = {{{value}}}" for key, value in zip(fields, escaped, strict=True))
            entries.append(f"@misc{{{phase}-{item['id']},\n{body}\n}}")
        result["bibtex"] = "\n\n".join(entries)
    return result


def implement(root, cfg, conn, phase, experiment, data, approval):
    scholarly.fields(data, {"task", "change", "criteria", "requirements", "reviewed_by"}, "engineering handoff")
    experiment = research._item(conn, phase["id"], experiment, {"experiment"})
    recipe = experiment.get("reproducibility")
    if not recipe:
        raise Error("The selected experiment has no reproducibility manifest")
    key, change = identifier(data.get("task")), identifier(data.get("change"))
    accepted = required(conn, "plan", change)
    if accepted["fingerprint"] != workflow.openspec_fingerprint(root, change):
        raise Error("Engineering OpenSpec differs from the existing approval")
    criteria = _list(data, "criteria")
    if not criteria:
        raise Error("Provide engineering acceptance criteria")
    requirements = env.requirements(data.get("requirements", {}))
    recommendation = env.rank(records(conn, env.KIND), cfg["project"]["id"], requirements)
    link = {"phase": phase["id"], "experiment": experiment["id"], "hypothesis": experiment["hypothesis"]}
    spec = {"task": key, "change": change, "plan": accepted["fingerprint"], "link": link, "criteria": criteria,
            "requirements": requirements, "manifest": recipe, "project": cfg["project"]["id"],
            "reviewed_by": scholarly.text(data.get("reviewed_by"), "handoff reviewer", 100)}
    preview = spec | {"digest": digest(spec), "environment_recommendation": recommendation}
    if approval is None:
        return preview
    if preview["digest"] != approval:
        raise Error("Approve the exact experiment handoff")
    old = get(conn, "workflow", key)
    if old and old.get("research_approval") == approval:
        return old | {"reused": True}
    task = workflow.create(conn, key, phase["objective"], criteria, {"category": "implementation"}, change,
                           project=cfg["project"]["id"])
    return put(conn, "workflow", key, task | {"research": link, "research_approval": approval}, replace=True)


def synthesize(root, conn, phase):
    review = EvidenceReview(root, conn, phase["id"])
    rows = [review.annotate(row) for row in research.phase_items(conn, phase["id"])]
    selected = research.synthesis_references(phase)
    states = {row["id"]: row["evidence_freshness"] for row in rows
              if row["id"] in selected and "evidence_freshness" in row}
    result = {"phase": phase["id"], "stage": phase["stage"], "question": phase["questions"],
              "objective": phase["objective"], "plan": phase.get("research_plan"),
              "summary": phase.get("synthesis"), "limitations": phase.get("limitations"),
              "confidence": phase.get("confidence"), "evidence": phase.get("synthesis_evidence", []),
              "gaps": phase.get("research_gaps", []), "next_action": phase["next_action"],
              "records": rows, "references": bibliography(conn, phase["id"], False)["sources"],
              "evidence_freshness": states, "evidence_at_completion": phase.get("evidence_at_completion", {}),
              "evidence_limitations": phase.get("evidence_limitations", {})}
    lines = [f"# {phase['objective']}", f"Stage {phase['stage']}", "", *phase["questions"]]
    if result["summary"]:
        for key, state in states.items():
            if state["state"] == "historical-only":
                limitation = result["evidence_limitations"].get(key, "Review or replace the affected evidence.")
                lines.append(f"- Historical evidence only ({key}). {limitation}")
        lines.extend(["", result["summary"], "", result["limitations"], f"Confidence {result['confidence']}"])
    for row in rows:
        if row["kind"] == "finding":
            linked = ", ".join(row["evidence"])
            state = row.get("evidence_freshness", {}).get("state")
            label = "Historical evidence only. " if state == "historical-only" else ""
            lines.append(f"- {label}{row['claim']} ({row['basis']}, {row['confidence']}). Evidence {linked}.")
    for gap in result["gaps"]:
        lines.append(f"- Research gap ({gap['basis']}). {gap['statement']}")
    for ref in result["references"]:
        lines.append(f"- {ref['title']} ({ref['state']}). {ref['reference']}")
    return result | {"markdown": "\n".join(lines), "trust": corpus.TRUST}


def add_parsers(commands, data_arg):
    for action in ("plan", "corpus", "compare", "implement"):
        item = data_arg(commands.add_parser(action), required=action != "corpus")
        item.add_argument("phase")
        if action in {"plan", "corpus", "implement"}:
            item.add_argument("--approve")
        if action in {"corpus", "implement"}:
            item.add_argument("key", nargs="?" if action == "corpus" else None)
    discover = commands.add_parser("discover")
    discover.add_argument("phase")
    query = discover.add_mutually_exclusive_group(required=True)
    query.add_argument("--public-query")
    query.add_argument("--doi")
    discover.add_argument("--limit", type=int)
    discover.add_argument("--approve")
    finder = commands.add_parser("search")
    finder.add_argument("phase")
    finder.add_argument("query")
    finder.add_argument("--level", type=int, choices=range(1, 5), default=2)
    for field in ("source", "author", "document"):
        finder.add_argument(f"--{field}")
    finder.add_argument("--year", type=int)
    finder.add_argument("--limit", type=int)
    finder.add_argument("--memory", action="store_true")
    evidence = commands.add_parser("evidence")
    evidence.add_argument("phase")
    evidence.add_argument("document")
    evidence.add_argument("location")
    citations = commands.add_parser("citations")
    citations.add_argument("phase")
    citations.add_argument("--source")
    citations.add_argument("--receipt")
    citations.add_argument("--bibtex", action="store_true")
    commands.add_parser("synthesize").add_argument("phase")
    commands.add_parser("doctor")


def run(root, cfg, args, data):
    action = args.action
    if action == "doctor":
        return {"mode": cfg["project"]["mode"], "limits": defaults(cfg), "scholarly": ["crossref", "manual"],
                "pdf": "approved local UTF-8 extraction with PDF fingerprint",
                "paperqa": {"pinned": corpus.PAPERQA_VERSION, "interface": "reviewed evidence import", "execution": "disabled"},
                "model_calls": 0, "embedding_calls": 0, "trust": corpus.TRUST}
    store = Store(root)
    token = getattr(args, "approve", None)
    write = (action in {"plan", "corpus", "implement"} and token is not None) or (
        action == "citations" and args.receipt is not None)
    with store.transaction(write=write) as conn:
        phase = required(conn, "phase", identifier(args.phase))
        phase_id, selected = phase["id"], budget(cfg, phase)
        if action == "plan":
            return plan(conn, cfg, phase, data, token)
        if action == "corpus":
            if args.key is None and args.data is None and token is None:
                return {"phase": phase_id, "documents": [corpus.metadata(row) for row in records(conn, corpus.DOCUMENT)
                                                         if row["phase"] == phase_id]}
            if args.key is None or args.data is None:
                raise Error("Supply a document ID and reviewed corpus input together")
            return corpus.ingest(root, conn, phase, args.key, data, token, selected)
        if action == "search":
            return search(root, cfg, conn, phase, args, selected)
        if action == "evidence":
            located = corpus.locate(root, conn, phase_id, args.document, args.location)
            source = research._item(conn, phase_id, located["source"], {"source"})
            return EvidenceReview(root, conn, phase_id).passage(located, source)
        if action == "compare":
            return science.compare(conn, phase_id, data)
        if action == "citations":
            if args.source is None and args.receipt is None:
                return bibliography(conn, phase_id, args.bibtex)
            if args.source is None or args.receipt is None or args.bibtex:
                raise Error("Verify a source using both its ID and an exact DOI receipt")
            return scholarly.citation(conn, research._item(conn, phase_id, args.source, {"source"}), args.receipt)
        if action == "implement":
            return implement(root, cfg, conn, phase, args.key, data, token)
        if action == "synthesize":
            return synthesize(root, conn, phase) | guidance_view(cfg, phase)
        requested = min(5, selected["sources"]) if args.limit is None else args.limit
        limit = 1 if args.doi else scholarly.integer(requested, 1, selected["sources"], "Discovery result limit")
        request = scholarly.preview(cfg["project"]["id"], phase_id, phase.get("research_plan", {}).get("digest"),
                                    args.public_query, args.doi, limit, selected["timeout_seconds"])
    return scholarly.discover(store, request, token, selected["external_requests"])
