"""CLI for task context selection and local evidence operations."""

import os
import platform
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from aek import context_artifacts as artifacts
from aek import context_docs, intelligence, knowledge, task_utilization
from aek import context_selection as selection
from aek import intelligence_source as source
from aek.core import Error, Store, get, identifier, records, redact, required, trusted_command
from aek.environment_registry import active_kind, storage

PINS = {"context-mode": "2.2.1", "context7": "4.7.3", "repomix": "1.19.0"}
ACTIONS = {"route", "retrieve", "expand", "package", "doctor", "report", "purge"}

REASONS = {
    "project": ("knowledge", "Use project snapshot, active workflow, approved plan and Git state"),
    "failure": ("log", "Use prioritized evidence from the existing local artifact without rerunning the command"),
    "documentation": ("local-docs", "Check the installed version and local documentation"),
    "history": ("knowledge", "Prefer reviewed project knowledge and fall back to eligible session history"),
    "science": ("science", "Use the selected local research phase and current source evidence"),
    "handoff": ("knowledge", "Use the latest relevant handoff and project history; select Git for a scoped diff"),
}


def add_parsers(commands):
    for action in ("route", "retrieve"):
        cmd = commands.add_parser(action, help="Select the narrowest useful evidence")
        cmd.add_argument("query", nargs="?", default="")
        cmd.add_argument("--intent", choices=selection.INTENTS)
        cmd.add_argument("--backend", choices=selection.BACKENDS)
        cmd.add_argument("--path")
        cmd.add_argument("--artifact", help="Existing project-relative log")
        cmd.add_argument("--exit-status", type=int)
        cmd.add_argument("--cache", action="store_true", help="Reuse local log line indexes")
        cmd.add_argument("--phase")
        cmd.add_argument("--workflow")
        cmd.add_argument("--level", type=int, choices=(0, 1, 2), default=2)
        if action == "retrieve":
            cmd.add_argument("--review-evidence", action="store_true", help="Bind full local evidence to a task receipt")
            cmd.add_argument("--review-retry", metavar="ASSIGNMENT", help="Collect approved sources for a pending reviewer retry")
            cmd.add_argument("--representation", choices=("full", "compact"), default="full")
        cmd.add_argument("--limit", type=int, default=8)
        cmd.add_argument("--backend-limit", type=int, default=12)
        cmd.add_argument("--budget", type=int)
        cmd.add_argument("--receipt")
        cmd.add_argument("--allow-notion", action="store_true")
        cmd.add_argument("--host-tool", action="append", choices=intelligence.serena.TOOLS.values(), default=[])
        cmd.add_argument("--language", choices=sorted(set(intelligence.serena.LANGUAGES.values())))
        cmd.add_argument("--serena-result")
        cmd.add_argument("--library", help="Installed distribution name")
        cmd.add_argument("--version", help="Exact requested documentation version")
        cmd.add_argument("--local-version", help="Operator-reported version of the local document")
        cmd.add_argument("--official-url")
        cmd.add_argument("--library-id", help="Reviewed public Context7 ID such as /psf/requests")
        cmd.add_argument("--request-id", help="Unique identifier for an approved Context7 request")
        cmd.add_argument("--approved-digest")
    expand = commands.add_parser("expand", help="Read verified surrounding lines from a tracked result")
    expand.add_argument("receipt")
    expand.add_argument("item")
    expand.add_argument("--radius", type=int, default=8)
    pack = commands.add_parser("package", help="Produce a bounded local source bundle at level 4")
    pack.add_argument("paths", nargs="+")
    pack.add_argument("--why", required=True)
    pack.add_argument("--budget", type=int)
    pack.add_argument("--max-files", type=int, default=12)
    pack.add_argument("--max-bytes", type=int, default=128_000)
    pack.add_argument("--diff", action="store_true")
    commands.add_parser("doctor")
    commands.add_parser("report").add_argument("--workflow", help="Include observed activity for one task")
    purge = commands.add_parser("purge", help="Clear local context receipts, log indexes or task observations")
    purge.add_argument("kind", choices=("cache", "receipts", "utilization"))


def route(root, cfg, args, budget, attempted):
    if args.backend == "git":
        if args.intent != "handoff":
            raise Error("Select --intent handoff for a Git diff")
        return {"backend": "git", "reason": "Use a targeted worktree diff for source transfer"}
    if args.intent in {"project", "failure", "documentation", "history", "handoff", "science"} and (
        args.backend is None or args.backend not in {"native", "graphify", "serena", "notion"}
    ):
        backend, reason = REASONS[args.intent]
        if args.intent == "documentation" and not args.path:
            backend = "context7" if args.library_id else "official-manual"
            reason = "Review an exact public Context7 request" if args.library_id else "Use the applicable official page"
        return {"backend": args.backend or backend, "reason": reason if not args.backend else
                f"Explicit {args.backend} selection. {reason}"}
    if args.backend and args.backend not in intelligence.BACKENDS:
        raise Error("Backend cannot satisfy the selected context intent")
    plan = selection.intelligence_args(args, budget, attempted)
    plan.action = "route"
    return intelligence.run(root, cfg, plan)


def collect(root, cfg, store, args, budget, attempted, reserve):
    if args.level == 0:
        return [], {"backend": "knowledge", "reason": "Orientation only"}
    if args.intent == "documentation":
        request = type(args)(**(vars(args) | {"limit": min(args.limit, args.backend_limit)}))
        backend, rows, detail = context_docs.retrieve(root, cfg, request, reserve)
        return [(backend, row) for row in rows], {"backend": backend, **detail}
    if args.intent == "failure":
        if not args.artifact:
            raise Error("Supply an approved existing --artifact for failure evidence")
        rows, detail = artifacts.summarize(root, cfg, args.artifact, args.query,
                                          args.backend_limit, args.exit_status, args.cache)
        return [("log", row) for row in rows], {"backend": "log", **detail}
    if args.backend == "git":
        if args.intent != "handoff" or not args.path:
            raise Error("Git handoff requires --intent handoff and an exact --path")
        result = artifacts.pack(root, cfg, [args.path], budget, max_files=1, diff=True)
        return [("git", row | {"kind": "git-diff"}) for row in result["files"] if row["text"]], {
            "backend": "git", "raw_bytes": result["raw_bytes"],
        }
    if args.intent in {"project", "history", "handoff", "science"} and args.backend in {None, "knowledge", "memory", "science"}:
        with store.transaction(write=False) as conn:
            rows, detail = selection.local_candidates(root, cfg, conn, args, budget)
        return rows, {"backend": rows[0][0] if rows else args.backend or REASONS[args.intent][0], **detail}
    plan = selection.intelligence_args(args, budget, attempted)
    if args.serena_result:
        knowledge.evidence_path(root, args.serena_result)
    result = intelligence.run(root, cfg, plan, before_notion=reserve)
    backend = result["backend"]
    detail = {key: result[key] for key in ("backend", "reason", "operation", "mode", "truncated", "limitation", "freshness")
              if key in result}
    if args.intent == "source" and backend == "native" and result.get("files_skipped"):
        detail["files_skipped"] = result["files_skipped"]
    if backend == "serena" and result.get("mode") == "host-action":
        # Preview the host action and return native evidence without requiring a host round trip.
        plan.backend = "native"
        fallback = intelligence.run(root, cfg, plan)
        return [("native", row) for row in fallback["records"]], detail | {
            "backend": "native", "reason": "Serena requires a host result. Returned native evidence with the host action",
            "truncated": fallback["truncated"],
        }
    if backend == "serena":
        hits, unavailable = selection.verified_symbol_lines(root, result["records"], result["revision"])
        return hits, detail | {"source_anchors_unavailable": unavailable}
    failed = []
    if backend == "native" and "graphify" in result["reason"].casefold():
        failed.append("graphify")
    if backend == "native" and "serena" in result["reason"].casefold():
        failed.append("serena")
    detail["optional_attempts"] = failed
    if args.backend == "notion":
        detail["external_operations"] = int(backend == "notion" or result["reason"].startswith("Notion retrieval"))
        if detail["external_operations"]:
            detail["external_request_count"] = None
    return [(backend, row) for row in result["records"]], detail


def retrieve(root, cfg, args):
    started = perf_counter()
    args.intent = selection.intent_for(args)
    selection.validate(args)
    caps = selection.budgets(cfg, args.budget)
    if args.action == "route":
        result = route(root, cfg, args, caps["total"], [])
        # Keep the route preview compact and omit backend index internals.
        return {key: value for key, value in result.items()
                if key in {"backend", "mode", "reason", "operation", "limitation"}} | {
            "intent": args.intent, "limits": caps, "external_requests": 0,
        }
    store = Store(root)
    project = cfg["project"]["id"]
    owner = selection.scope(root, cfg)
    snapshot = tracked = None
    activity = None
    activity_status = None
    review_task = None
    compact = getattr(args, "representation", "full") == "compact"
    with store.transaction(write=False) as conn:
        retry_name = getattr(args, "review_retry", None)
        if retry_name is not None and not getattr(args, "review_evidence", False):
            raise Error("--review-retry requires --review-evidence")
        if getattr(args, "review_evidence", False):
            if not (args.workflow and args.receipt and args.level == 2 and args.backend == "native"
                    and args.intent == "source" and not compact):
                raise Error("Review evidence requires full level-2 native source retrieval with --workflow and --receipt")
            review_task = required(conn, "workflow", identifier(args.workflow))
            if retry_name is not None:
                from aek import coordination, review_packet

                entry = required(conn, coordination.KIND, identifier(retry_name))
                if (entry["task_id"] != review_task["id"] or entry["state"] != "approved"
                        or coordination.REVIEW_RETRY not in entry
                        or f"git:{args.path}" not in entry["sources"]):
                    raise Error("Review retry evidence requires a pending retry and an approved source path")
                review_packet.binding(root, conn, entry)
            elif review_task["stage"] not in {"EXECUTE", "VERIFY"}:
                raise Error("Review evidence requires a workflow in EXECUTE or VERIFY")
        if args.receipt:
            key = identifier(args.receipt)
            snapshot = get(conn, selection.RECEIPT, key)
            tracked = selection.receipt(snapshot, key, owner, caps["total"])
        try:
            current = source.revision(root)
        except Error:
            if args.intent not in {"project", "history", "handoff", "documentation", "failure", "science"}:
                raise
            current = {}
        orient, omitted_orientation = selection.orientation(root, conn, cfg, args, caps["orientation"], current)
        if task_utilization.enabled(cfg) and args.workflow and args.level > 0:
            task = task_utilization.current_task(conn, cfg, args.workflow)
            if task and task["stage"] != "COMPLETE":
                activity = uuid4().hex
    orient_key = selection.digest(["orientation", orient])
    if tracked and orient_key in tracked["items"]:
        orient = {}
    spent = tracked["used"] if tracked else 0
    orientation_cost = knowledge.estimated_tokens(orient) if orient else 0
    if orientation_cost > caps["total"] - spent:
        orient, orientation_cost = {}, 0
        omitted_orientation.append("remaining receipt budget")
    available = caps["total"] - spent - orientation_cost
    previously = tracked["attempted"] if tracked else []
    reserved = None

    def reserve(register=None):
        nonlocal reserved
        if tracked or register is not None:
            with store.transaction() as conn:
                pending = selection.reserve_external(conn, tracked, snapshot) if tracked else None
                if register is not None:
                    register(conn)
            reserved = pending

    try:
        if available < 80:
            candidates, detail = [], {"reason": "Shared budget exhausted or too small for another result"}
        else:
            candidates, detail = collect(root, cfg, store, args, max(100, available), previously, reserve)
        already = ()
        if tracked:
            already = tracked["focused"] if args.level == 2 else tracked["items"]
        chosen, omitted = selection.selection(candidates, args.query, args.path, project, current, args.level, available,
                                               args.limit, already)
        if (args.intent == "source" and args.level > 0 and not args.path
                and args.backend in {None, "native"} and detail.get("backend") == "native"
                and not candidates and not detail.get("truncated") and not detail.get("files_skipped")
                and not detail.get("optional_attempts")):
            detail["local_source"] = "no-local-match"
            detail["fallback"] = (
                "Retry with --path and a known tracked project-relative file, or use "
                "--intent symbol --backend native with an exact symbol name from the project."
            )
        chosen_cost = knowledge.estimated_tokens(chosen) if chosen else 0
        used = orientation_cost + chosen_cost
        upstream_omitted = detail.get("historical_matches_omitted", 0)
        omitted["historical"] += upstream_omitted
        metrics = {"items_retrieved": len(candidates) + upstream_omitted, "items_selected": len(chosen),
                   "items_deduplicated": omitted["duplicate"], "items_excluded": sum(omitted.values()) - omitted["duplicate"],
                   "selected_bytes": (selection.selected_bytes(chosen) if chosen else 0) +
                   (selection.selected_bytes(orient) if orient else 0),
                   "selected_tokens_estimate": used, "retrieval_operations": int(available >= 80 and args.level > 0),
                   "external_requests": detail.get("external_requests", 0) if not detail.get("external_operations") else None,
                   "external_operations": detail.get("external_operations", detail.get("external_requests", 0)),
                   "raw_bytes": detail.get("raw_bytes", 0),
                   "cache_hits": detail.get("cache_hits", 0), "cache_misses": detail.get("cache_misses", 0)}
        rendered = [selection.compact(item) for item in chosen] if compact else chosen
        rendered_metrics = {
            "selected_bytes": (selection.selected_bytes(rendered) if rendered else 0)
            + (selection.selected_bytes(orient) if orient else 0),
            "selected_tokens_estimate": orientation_cost + (knowledge.estimated_tokens(rendered) if rendered else 0),
        } if compact else {}
        event = None
        if activity and metrics["retrieval_operations"]:
            event = task_utilization.observation(
                root, cfg, activity, args.workflow, "retrieve", "completed", args.receipt,
                detail.get("backend"), metrics | rendered_metrics | {"already_returned": omitted["already_returned"]},
                perf_counter() - started, (item["id"] for item in chosen),
            )
        if tracked:
            with store.transaction() as conn:
                actual = selection.unchanged_receipt(conn, tracked["id"], reserved or snapshot) or tracked
                actual.pop("external_reservation", None)
                if orient:
                    actual["items"][orient_key] = None
                if len(actual["items"]) + len(chosen) > 128:
                    raise Error("Receipt reached its item limit. Use a new receipt")
                if args.level == 2:
                    actual["focused"] = sorted(set(actual["focused"]) | {item["id"] for item in chosen})
                if review_task and get(conn, "workflow", args.workflow) != review_task:
                    raise Error("Workflow changed during review evidence retrieval")
                selection.remember(
                    conn, actual, chosen, used, metrics, detail.get("optional_attempts", []),
                    task=args.workflow if event else None,
                    review_task=review_task["id"] if review_task else None,
                )
                if event:
                    activity_status = task_utilization.observe(conn, cfg, event)
        elif event:
            activity_status = task_utilization.write(store, cfg, event)
        reserved = None
    except (Error, OSError):
        if activity:
            event = task_utilization.observation(
                root, cfg, activity, args.workflow, "retrieve", "failed", args.receipt,
                None, {}, perf_counter() - started,
            )
            task_utilization.write(store, cfg, event)
        raise
    finally:
        if reserved is not None:
            selection.release_external(store, reserved)
    result = {"intent": args.intent, "level": args.level, "orientation": orient, "omitted_orientation": omitted_orientation,
              "items": rendered, "omitted": omitted, "limits": caps, "receipt": args.receipt, "metrics": metrics | {
                "retrieval_ms": round((perf_counter() - started) * 1000, 3),
                "reported_provider_tokens": None,
              }, "remaining_estimate": caps["total"] - spent - used, "route": detail}
    if activity_status:
        result["utilization"] = {"task": args.workflow, "state": activity_status}
    if compact:
        result["representation"] = {"kind": "compact", "rendered": rendered_metrics,
                                    "budget_basis": "full-selection"}
    return result


def run(root, cfg, args):
    if args.action in {"route", "retrieve"}:
        return retrieve(root, cfg, args)
    if args.action == "expand":
        return selection.expand(root, cfg, args)
    if args.action == "package":
        if not args.why.strip() or len(args.why) > 240 or redact(args.why) != args.why:
            raise Error("Give a short justification for the broader source package")
        budget = selection.budgets(cfg, args.budget)["total"]
        result = artifacts.pack(root, cfg, args.paths, budget, max_files=args.max_files,
                                max_bytes=args.max_bytes, diff=args.diff)
        return result | {"project": cfg["project"]["id"], "level": 4, "justification": args.why}
    if args.action == "doctor":
        kind = active_kind()
        system = f"{platform.system().casefold()}-{kind}"
        node = trusted_command("node", root)
        native_node = bool(node and Path(node).suffix.casefold() not in {".cmd", ".bat", ".ps1"}
                           and storage(Path(node).resolve(), kind) != "windows-mount")
        return {"environment": system, "providers": cfg["project"]["providers"], "pins": PINS, "native": "available",
                "local_node_on_path": native_node,
                "context-mode": "native AEK log fallback; optional host runtime unverified",
                "context7": "credential configured; retrieval unverified" if os.environ.get("CONTEXT7_API_KEY")
                else "credential missing; local and manual documentation available",
                "repomix": "native AEK source packaging; optional runtime unverified",
                "host_discovery_verified": False, "model_activation_verified": False}
    with Store(root).transaction(write=args.action == "purge") as conn:
        if args.action == "purge":
            if args.kind == "utilization":
                return {"deleted": task_utilization.purge(root, cfg, conn), "kind": args.kind}
            kind = artifacts.CACHE if args.kind == "cache" else selection.RECEIPT
            conn.execute("PRAGMA secure_delete=ON")
            deleted = conn.execute("DELETE FROM records WHERE kind=?", (kind,)).rowcount
            return {"deleted": deleted, "kind": args.kind}
        result = {"local_receipts": [{key: row[key] for key in (
            "id", "budget", "used", "expansion_used", "operations", "summary", "saved",
        )} for row in records(conn, selection.RECEIPT) if row["scope"] == selection.scope(root, cfg)],
                "log_indexes": len(records(conn, artifacts.CACHE)),
                "provider_usage": knowledge.usage_report(conn, root=root, cfg=cfg,
                                                         task=identifier(args.workflow) if args.workflow else None),
                "native_context_window": None}
        if args.workflow:
            result["task_utilization"] = task_utilization.report(root, cfg, conn, identifier(args.workflow))
        return result
