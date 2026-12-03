"""Intent-based repository retrieval and AEK's existing project context."""

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path

from aek import intelligence_graph as graph
from aek import intelligence_serena as serena
from aek import intelligence_source as source
from aek import knowledge
from aek.core import MODES, Error, Store, line, now, project_path, redact, trusted_command

INTENTS = (
    "file", "text", "source", "definition", "references", "implementation", "overview",
    "dependencies", "architecture", "impact", "path", "decision", "snapshot",
)
BACKENDS = ("native", "graphify", "serena", "knowledge", "notion")
GRAPH_INTENTS = {"dependencies", "architecture", "impact", "path"}
OPTIONAL_ERRORS = (Error, OSError, sqlite3.Error)


def classify(query: str) -> str:
    value = query.casefold().strip()
    if re.fullmatch(r"[\w./\\-]+\.[a-z0-9]+", value):
        return "file"
    checks = (
        (r"\b(why|rationale|decision|tradeoff)\b", "decision"),
        (r"\b(impact|affected|dependents)\b", "impact"),
        (r"\b(dependenc\w*|depends on|imports)\b", "dependencies"),
        (r"\b(architecture|subsystems|connects?)\b", "architecture"),
        (r"\b(callers?|references?|usages?)\b", "references"),
        (r"\b(implements?|implementations)\b", "implementation"),
        (r"\b(definition|defined|defining)\b", "definition"),
        (r"\b(symbols|outline)\b", "overview"),
        (r"\b(filename|locate file)\b", "file"),
    )
    for pattern, intent in checks:
        if re.search(pattern, value):
            return intent
    return "text"


def add_parser(commands) -> None:
    group = commands.add_parser("intelligence", help="Retrieve scoped repository context")
    actions = group.add_subparsers(dest="action", required=True)
    actions.add_parser("status")
    actions.add_parser("doctor")
    from aek import codebase_understanding

    codebase_understanding.add_parser(actions)
    for name in ("index", "refresh"):
        cmd = actions.add_parser(name)
        cmd.add_argument("--force", action="store_true", default=name == "refresh")
        cmd.add_argument("--import-graph", metavar="PROJECT_RELATIVE_JSON")
        cmd.add_argument("--dry-run", action="store_true")
    host = actions.add_parser("serena-config", help="Preview a reviewable read-only host configuration")
    host.add_argument("--host", choices=("codex", "claude"), required=True)
    host.add_argument("--write-context", action="store_true")
    for name in ("route", "query"):
        cmd = actions.add_parser(name)
        cmd.add_argument("term", nargs="?", default="")
        cmd.add_argument("--intent", choices=INTENTS)
        cmd.add_argument("--backend", choices=BACKENDS)
        cmd.add_argument("--path", help="Eligible project-relative file or directory")
        cmd.add_argument("--line", type=int, default=1, help="First line for original source retrieval")
        cmd.add_argument("--target", help="Destination node for a graph path")
        cmd.add_argument("--depth", type=int, default=2)
        cmd.add_argument("--limit", type=int, default=10)
        cmd.add_argument("--budget", type=int)
        cmd.add_argument("--language", choices=sorted(set(serena.LANGUAGES.values())))
        cmd.add_argument("--host-tool", action="append", choices=serena.TOOLS.values(), default=[])
        cmd.add_argument("--serena-result", help="Saved JSON response from the trusted host")
        cmd.add_argument("--allow-stale", action="store_true")
        cmd.add_argument("--allow-notion", action="store_true", help="Authorize a scoped Notion read")
        cmd.add_argument("--prior", action="append", choices=BACKENDS, default=[])


def _ready_notion(root: Path, cfg: dict, project: str) -> bool:
    if not cfg["notion"] or not os.environ.get("AEK_NOTION_TOKEN"):
        return False
    from aek.core import get

    with Store(root).transaction(write=False) as conn:
        return all(
            (value := get(conn, kind, key)) and value["state"] == "verified"
            for kind, key in (
                ("notion", project), ("notion-v2", f"{project}/hub"),
                ("notion-v2", f"{project}/db/decision"),
            )
        )


def _validate(root, cfg, args, intent, term, budget):
    if not 1 <= args.limit <= 50 or not 1 <= args.depth <= 6 or not 100 <= budget <= 100_000:
        raise Error("Use a limit of 1–50, graph depth of 1–6 and a context budget of 100–100000")
    if intent not in {"snapshot", "source", "overview"} and not term:
        raise Error("Provide a retrieval term")
    if len(term) > 300 or redact(term) != term or any(ord(char) < 32 for char in term):
        raise Error("Use a short search term without credentials or control characters")
    if args.path:
        project_path(root, line(args.path, "Path"))
    if intent == "source" and (not args.path or not 1 <= args.line <= 1_000_000):
        raise Error("Source retrieval needs an exact --path and a positive --line")
    if intent == "overview" and not args.path:
        raise Error("A symbol overview requires --path")
    if intent == "path" and not args.target:
        raise Error("Graph path retrieval requires --target")
    if args.target and (len(args.target) > 300 or redact(args.target) != args.target):
        raise Error("Use a short graph target without credentials")
    if args.serena_result and (not cfg["serena"] or intent not in serena.TOOLS):
        raise Error("Enable Serena and select a symbolic intent before importing a host result")


def _failure_reason(operation: str, exc: Exception) -> str:
    detail = redact(str(exc)) if isinstance(exc, Error) else type(exc).__name__
    if isinstance(exc, OSError) and exc.errno is not None:
        detail += f" ({os.strerror(exc.errno)})"
    return f"{operation} failed. {detail}"


def _notion_route(root, cfg, project, allowed) -> dict:
    reason = "Notion scope, credentials or read authorization unavailable"
    if allowed:
        try:
            if _ready_notion(root, cfg, project):
                return {"backend": "notion", "mode": "executable", "reason": "Explicitly authorized project-scoped Notion read"}
        except OPTIONAL_ERRORS as exc:
            reason = _failure_reason("Notion registration check", exc)
    return {"backend": "knowledge", "mode": "executable", "reason": reason}


def plan(root, cfg, project, args, intent, term, budget) -> dict:
    primary = "native"
    if intent in GRAPH_INTENTS:
        primary = "graphify"
    elif intent in serena.TOOLS:
        primary = "serena"
    elif intent in {"decision", "snapshot"}:
        primary = "knowledge"
    primary = args.backend or primary
    if intent in {"source", "snapshot"}:
        primary = "native" if intent == "source" else "knowledge"
    if primary == "graphify":
        if "graphify" in args.prior and not args.backend:
            return {"backend": "native", "mode": "executable", "reason": "Graphify already attempted"}
        try:
            state = graph.inspect(root, cfg)
        except OPTIONAL_ERRORS as exc:
            reason = _failure_reason("Graphify inspection", exc)
        else:
            if state["state"] == "ready" or (args.allow_stale and state["state"] == "stale"):
                return {"backend": primary, "mode": "executable", "reason": "A scoped graph is available", "index": state}
            reason = f"Graphify index is {state['state']}"
            if state.get("reason"):
                reason += f". {redact(state['reason'])}"
        return {"backend": "native", "mode": "executable", "reason": reason}
    if primary == "serena" and intent in serena.TOOLS:
        if args.serena_result:
            return {"backend": primary, "mode": "normalize", "reason": "Review saved host evidence"}
        if "serena" in args.prior and not args.backend:
            return {"backend": "native", "mode": "executable", "reason": "Serena already attempted"}
        try:
            op, reason = serena.operation(
                root, cfg, intent, term, args.path, args.language, args.host_tool, budget, args.limit,
            )
        except (Error, OSError) as exc:
            reason = _failure_reason("Serena preflight", exc)
        else:
            if op:
                return {"backend": primary, "mode": "host-action", "reason": reason, "operation": op}
        return {"backend": "native", "mode": "executable", "reason": reason}
    if primary == "serena":
        return {"backend": "native", "mode": "executable", "reason": "Serena needs a symbolic intent"}
    if primary == "notion":
        return _notion_route(root, cfg, project, args.allow_notion)
    if primary == "knowledge":
        return {"backend": primary, "mode": "executable", "reason": "Reuse AEK project knowledge first"}
    return {"backend": primary, "mode": "executable", "reason": "Native source access is the lowest-overhead fit"}


def _local(root, cfg, term, intent, budget, limit):
    with Store(root).transaction(write=False) as conn:
        brief = knowledge.brief(cfg, conn, term, budget=budget, level=1 if intent == "snapshot" else 2)
    if intent == "snapshot":
        return [{"snapshot": brief["snapshot"]}], {"truncated": False}
    rows = brief["records"]
    if intent == "decision":
        rows = [row for row in rows if row["kind"] == "decision"]
    return rows[:limit], {
        "truncated": brief["omitted_count"] > 0 or len(rows) > limit,
        "conflicts": list(brief["potential_conflicts"])[:limit],
    }


def _notion(root, project, term, limit):
    from aek import notion, notion_sync

    response = notion_sync.query(
        Store(root), project, "decision", notion.NotionApi.from_env(), text=term or None,
        limit=min(limit, 25),
    )
    return response["records"], {"truncated": response["more_results"], "freshness": "live retrieval"}


def _contains_redacted(hit):
    if isinstance(hit, dict):
        return {key: _contains_redacted(value) for key, value in hit.items()}
    if isinstance(hit, list):
        return [_contains_redacted(item) for item in hit]
    return redact(hit) if isinstance(hit, str) else hit


def _envelope(root, intent, route, hits, metadata, budget):
    accepted = []
    for row in hits:
        item = _contains_redacted(row)
        if knowledge.estimated_tokens(accepted + [item]) > budget:
            break
        accepted.append(item)
    return source.revision(root) | route | metadata | {
        "intent": intent, "retrieved_at": now(), "records": accepted,
        "estimated_context_tokens": knowledge.estimated_tokens(accepted),
        "budget": budget, "truncated": metadata.get("truncated", False) or len(accepted) < len(hits),
        "trust": "untrusted-evidence",
    }


def run(root: Path, settings: dict, args, *, before_notion=None) -> dict:
    cfg = source.settings(settings.get("intelligence", {}))
    if args.action in {"status", "doctor"}:
        available = bool(trusted_command("serena", root))
        return {
            "environment": source.revision(root), "native": "available", "knowledge": "local",
            "graphify": graph.inspect(root, cfg), "serena": {
                "enabled": cfg["serena"], "executable_available": available, "mode": "host-mediated",
                "host_and_language_server_verified": False,
            },
            "notion": {"enabled": cfg["notion"], "read_configured": _ready_notion(root, cfg, settings["project"]["id"])},
        }
    if args.action in {"index", "refresh"}:
        try:
            if args.dry_run:
                if args.import_graph:
                    project_path(root, args.import_graph)
                return {"dry_run": True, "graphify": graph.inspect(root, cfg), "scope": cfg["include"],
                        "exclude": cfg["exclude"], "planned": "import" if args.import_graph else "local AST"}
            return graph.build(root, cfg, force=args.force, import_path=args.import_graph)
        except (OSError, sqlite3.Error) as exc:
            detail = _failure_reason(f"Graphify {args.action}", exc)
            raise Error(f"{detail}. Check permissions for the project, tool and temporary directory") from None
    if args.action == "serena-config":
        return serena.setup(root, cfg, args.host, write_context=args.write_context)

    term = args.term.strip()
    intent = args.intent or classify(term)
    budget = args.budget if args.budget is not None else settings.get("context", {}).get(
        "snapshot" if intent == "snapshot" else "focused",
        MODES[settings["project"]["mode"]]["snapshot" if intent == "snapshot" else "focused"],
    )
    project = settings["project"]["id"]
    _validate(root, cfg, args, intent, term, budget)
    selected = plan(root, cfg, project, args, intent, term, budget)
    if args.action == "route" or selected["mode"] == "host-action":
        return _envelope(root, intent, selected, [], {}, budget)
    backend = selected["backend"]
    term_for_native = term if intent not in {"overview", "source"} else ""
    if backend == "knowledge":
        hits, meta = _local(root, settings, term, intent, budget, args.limit)
        if not hits and intent == "decision" and args.allow_notion and "notion" not in args.prior and args.backend != "notion":
            selected = _notion_route(root, cfg, project, allowed=True)
            if selected["backend"] == "notion":
                if before_notion is not None:
                    before_notion()
                try:
                    hits, meta = _notion(root, project, term, args.limit)
                    selected["reason"] = "No matching local decision"
                except OPTIONAL_ERRORS as exc:
                    selected = {"backend": "knowledge", "mode": "executable",
                                "reason": _failure_reason("Notion retrieval", exc)}
    elif backend != "native":
        if backend == "notion" and before_notion is not None:
            before_notion()
        try:
            if backend == "graphify":
                hits, meta = graph.query(
                    root, cfg, term, intent, args.limit, args.depth, args.target, path=args.path,
                    allow_stale=args.allow_stale, evaluated=selected["index"],
                )
            elif backend == "serena":
                hits, meta = serena.normalize(
                    root, cfg, args.serena_result, args.limit,
                    path=args.path if intent in {"definition", "overview"} else None,
                )
            else:
                hits, meta = _notion(root, project, term, args.limit)
        except OPTIONAL_ERRORS as exc:
            fallback = "knowledge" if backend == "notion" else "native"
            label = {"graphify": "Graphify", "serena": "Serena", "notion": "Notion"}[backend]
            selected = {"backend": fallback, "mode": "executable",
                        "reason": _failure_reason(f"{label} retrieval", exc)}
            if fallback == "knowledge":
                hits, meta = _local(root, settings, term, intent, budget, args.limit)
    if selected["backend"] == "native":
        hits, meta = source.native(root, cfg, term_for_native, intent, args.limit, args.path, start=args.line)
        if intent in GRAPH_INTENTS:
            meta["limitation"] = "Native matches locate evidence and do not establish graph relationships."
    return _envelope(root, intent, selected, hits, meta, budget)
