"""Command-line entry points for AEK."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from aek import (
    installation,
    knowledge,
    model_api,
    notion,
    notion_records,
    notion_sync,
    notion_v2,
    research,
    routing,
    workflow,
)
from aek.core import (
    LOCAL,
    MODES,
    PROFILES,
    Error,
    Store,
    get,
    identifier,
    main_with,
    now,
    put,
    records,
    redact,
    required,
    settings,
)
from aek.environment import doctor


def document(root: Path, source: str | None) -> dict:
    if source is None:
        return {}
    if source == "-":
        raw = sys.stdin.buffer.read(1_000_001)
    else:
        with knowledge.evidence_path(root, source).open("rb") as handle:
            raw = handle.read(1_000_001)
    if len(raw) > 1_000_000:
        raise Error("Input exceeds 1 MB")
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError):
        raise Error("Input must be a UTF-8 JSON object") from None
    if not isinstance(value, dict):
        raise Error("Input must be a JSON object")
    return value


def _commands(parent):
    return parent.add_subparsers(dest="action", required=True)


def _data(parser, *, required=False):
    parser.add_argument("--data", required=required, help="Project-relative JSON file or - for stdin")
    return parser


def parser() -> argparse.ArgumentParser:
    from aek import management_cli, project_upgrade

    cli = argparse.ArgumentParser(prog="aek", description="Engineering and research workflow toolkit")
    cli.add_argument("--version", action="version", version=f"AEK {project_upgrade.release()}")
    cli.add_argument("--root", type=Path, default=Path.cwd(), help="Project directory (default: cwd)")
    commands = cli.add_subparsers(dest="command", required=True)
    doctor_parser = commands.add_parser("doctor", help="Check host compatibility")
    commands.add_parser("validate", help="Verify generated files and registration")
    init = commands.add_parser(
        "init", aliases=["install", "new-project"], help="Apply or inspect a project installation"
    )
    init.add_argument("--id", dest="key")
    init.add_argument("--name")
    init.add_argument("--profile", choices=PROFILES)
    init.add_argument("--mode", choices=MODES)
    init.add_argument("--provider", dest="providers", action="append", choices=routing.PROVIDERS)
    init.add_argument("--skill", dest="skills", action="append", metavar="NAME",
                      help="Also install this bundled skill. Repeat for more")
    init.add_argument("--notion-mcp", action=argparse.BooleanOptionalAction, default=None)
    init.add_argument("--github-url")
    init.add_argument("--owner")
    init.add_argument("--dry-run", action="store_true")
    init.add_argument("--show-file", help="Preview one generated file without writing")
    target = init.add_mutually_exclusive_group()
    target.add_argument("--notion-link")
    target.add_argument("--notion-parent")
    init.add_argument("--approve-write", action="store_true")
    init.add_argument("--registry-directory", type=Path)
    management_cli.add_parsers(commands, doctor_parser, init)

    _commands(commands.add_parser("profile", help="List project templates and routing modes")).add_parser("list")
    models = _commands(commands.add_parser("models"))
    models.add_parser("list")
    route = _data(models.add_parser("recommend"))
    route.add_argument("--host", choices=routing.PROVIDERS)
    route.add_argument("--current")
    route.add_argument("--allow-paid", action="store_true")
    route.add_argument("--approval", help="User approval reference for a billable recommendation")
    route.add_argument("--record", help="Save the recommendation by a local record ID")
    for action in ("api-preview", "api-run"):
        api = _data(models.add_parser(action), required=True)
        api.add_argument("key", help="Unique request ID")
        api.add_argument("model")
        api.add_argument("--provider", choices=model_api.ENDPOINTS, required=True)
        api.add_argument("--max-output-tokens", type=int, required=True)
        if action == "api-run":
            api.add_argument("--approved-digest", required=True)
            api.add_argument("--approval-ref", required=True)
    models.add_parser("api-status").add_argument("key")

    work = _commands(commands.add_parser("workflow"))
    from aek import workflow_modules

    start = _data(work.add_parser("start"))
    start.add_argument("key")
    start.add_argument("--objective", required=True)
    start.add_argument("--criterion", action="append", required=True)
    start.add_argument("--change")
    workflow_selection = start.add_mutually_exclusive_group()
    workflow_selection.add_argument("--module", choices=workflow_modules.MODULES)
    workflow_selection.add_argument("--recipe", choices=workflow_modules.RECIPES)
    workflow_selection.add_argument("--small", action="store_true",
                                    help="Start a small job with its plan: one criterion and one to three --step")
    start.add_argument("--step", dest="steps", action="append", metavar="STEP", help="Planned step of a small job")
    approve = work.add_parser("approve", help="Preview the plan, or store the owner's yes to it")
    approve.add_argument("key")
    approve.add_argument("--reviewer", action="store_true", help="Also ask for a separate verifier on a small job")
    approve.add_argument("--approve", metavar="DIGEST")
    approve.add_argument("--approved-by")
    work.add_parser("catalog", help="List module contracts and recipes")
    work.add_parser("list", help="List project tasks and their current state")
    work_context = work.add_parser("context", help="Show scoped context and capability guidance")
    work_context.add_argument("key")
    work_context.add_argument("--resume", action="store_true", help="Check the task handoff and current evidence")
    work_artifact = work.add_parser("artifact", help="Read one local artifact and check its identity")
    work_artifact.add_argument("reference")
    work_artifact.add_argument("--task", help="Require the artifact to be linked to this task")
    show = work.add_parser("show")
    show.add_argument("key")
    step = _data(work.add_parser("step"), required=True)
    step.add_argument("key")
    step.add_argument("event", choices=[
        "understand", "diagnose", "plan", "execute", "verify",
        "review", "record", "block", "resume", "rediagnose", "submit", "next",
    ])
    step.add_argument("--as", dest="agent", metavar="TASK/SEAT.TURN", help="Required once agents have joined the task")
    spec = _commands(commands.add_parser("openspec"))
    approve = spec.add_parser("approve")
    approve.add_argument("change")
    approve.add_argument("--approved-by", required=True)
    check = spec.add_parser("check")
    check.add_argument("change")

    from aek import checks

    checks.add_parsers(commands, _data)
    from aek import merge

    merge.add_parser(commands)

    context = _commands(commands.add_parser("context"))
    brief = context.add_parser("brief")
    brief.add_argument("query", nargs="?", default="")
    brief.add_argument("--level", type=int, choices=[1, 2], default=2)
    brief.add_argument("--budget", type=int)
    brief.add_argument("--related", action="append", type=Path, default=[])
    _data(context.add_parser("snapshot"), required=True)
    context_show = context.add_parser("show")
    context_show.add_argument("kind", choices=["knowledge", "handoff"])
    context_show.add_argument("key")
    for action in ("summarize", "original"):
        evidence = context.add_parser(action)
        evidence.add_argument("file")
        evidence.add_argument("--limit", type=int, default=12 if action == "summarize" else 30)
        if action == "original":
            evidence.add_argument("--start", type=int, default=1)
    from aek import context_cli

    context_cli.add_parsers(context)
    _data(_commands(commands.add_parser("knowledge")).add_parser("add"), required=True).add_argument("key")
    handoffs = _commands(commands.add_parser("handoff"))
    _data(handoffs.add_parser("create"), required=True).add_argument("key")
    handoffs.add_parser("list")

    phases = _commands(commands.add_parser("research"))
    for action in ("new-phase", "advance", "show"):
        phase = phases.add_parser(action)
        phase.add_argument("key")
        if action != "show":
            _data(phase, required=True)
        else:
            phase.add_argument("--item", help="Read one evidence record with its current freshness")
            phase.add_argument("--review", action="store_true", help="Report evidence chronology and refresh needs")
    phases.add_parser("list")
    item = _data(phases.add_parser("add"), required=True)
    item.add_argument("phase")
    item.add_argument("kind", choices=research.ITEMS)
    item.add_argument("key")
    from aek import scientific

    scientific.add_parsers(phases, _data)
    usage = _commands(commands.add_parser("usage"))
    usage_record = _data(usage.add_parser("record"), required=True)
    usage_record.add_argument("key")
    usage_record.add_argument("--format", choices=("reviewed", "codex-0.171.0"), default="reviewed")
    usage.add_parser("report").add_argument("--workflow", help="Scope explicit usage observations to one task")
    usage.add_parser("purge-observations", help="Remove explicit usage observations for this checkout")

    sync = _commands(commands.add_parser("notion"))
    sync.add_parser("status")
    sync.add_parser("schema", help="Preview the V2 database schema offline")
    setup = sync.add_parser("setup", help="Create or attach a V2 knowledge portfolio")
    destination = setup.add_mutually_exclusive_group()
    destination.add_argument("--parent", help="Parent for a new portfolio")
    destination.add_argument("--portfolio", help="Existing portfolio for a dedicated V2 page")
    setup.add_argument("--approve-write", action="store_true")
    publish_row = _data(sync.add_parser("sync", help="Synchronize a structured local record"))
    publish_row.add_argument("kind", choices=notion_records.KINDS)
    publish_row.add_argument("key")
    publish_row.add_argument("--related", type=Path, action="append", default=[])
    publish_row.add_argument("--dry-run", action="store_true")
    publish_row.add_argument("--approve-write", action="store_true")
    query = sync.add_parser("query", help="Read selected structured records")
    query.add_argument("kind", choices=notion_records.KINDS)
    query.add_argument("--key")
    query.add_argument("--status", dest="state")
    query.add_argument("--text")
    query.add_argument("--limit", type=int, default=10)
    query.add_argument("--include-details", action="store_true")
    remote_brief = sync.add_parser("brief")
    remote_brief.add_argument("query", nargs="?", default="")
    remote_brief.add_argument("--page", help="Direct child page ID or URL")
    remote_brief.add_argument("--budget", type=int, default=1200)
    link = sync.add_parser("link")
    link.add_argument("url")
    link.add_argument("--verify", action="store_true")
    create = sync.add_parser("create")
    create.add_argument("--parent", required=True)
    create.add_argument("--approve-write", action="store_true")
    reconcile = sync.add_parser("reconcile")
    reconcile.add_argument("operation")
    reconcile.add_argument("url")
    publish = sync.add_parser("publish")
    publish.add_argument("kind", choices=["phase", "handoff"])
    publish.add_argument("key")
    publish.add_argument("--approve-write", action="store_true")
    registry = _commands(commands.add_parser("registry"))
    registry.add_parser("list").add_argument("--directory", type=Path)
    registry.add_parser("sync").add_argument("--directory", type=Path, required=True)
    from aek import intelligence

    intelligence.add_parser(commands)
    from aek import eval_cli

    eval_cli.add_parsers(_commands(commands.add_parser("eval")), _data)
    from aek import memory_cli, notes_cli, orchestration_cli, skills
    from aek.coordination import add_parsers

    orchestration_cli.add_parsers(commands, _data)
    add_parsers(commands)
    skills.add_parsers(commands)
    memory_cli.add_parsers(commands, _data)
    notes_cli.add_parsers(commands)
    return cli


def _registry(root, directory, project):
    if not directory.is_dir():
        raise Error("Registry directory must already exist")
    with Store(root).transaction(write=False) as conn:
        entry = required(conn, "project", project)
        entry["research_phases"] = [
            {"id": phase["id"], "status": phase["stage"]} for phase in records(conn, "phase")
        ]
    installation.apply_files(
        directory.resolve(), {f"{LOCAL}/.gitignore": "*\n!.gitignore\n"}, False,
    )
    with Store(directory.resolve(), create=True).transaction() as conn:
        old = get(conn, "project", project)
        if old and old["github_url"] != entry["github_url"]:
            raise Error("Registry ID already maps to a different project")
        if any(
            item["id"] != project and entry["github_url"] and item["github_url"] == entry["github_url"]
            for item in records(conn, "project")
        ):
            raise Error("GitHub repository is already registered under another project ID")
        return put(conn, "project", project, entry | {"registered_at": now()}, replace=True)


def _init(args):
    from aek import environment_registry, management_cli

    root = environment_registry.safe_path(args.root.absolute())
    if args.notion_link:
        notion.page_id(args.notion_link)
    if args.notion_parent:
        notion.page_id(args.notion_parent)
        if not args.approve_write and not args.dry_run and args.show_file is None:
            raise Error("Notion portfolio creation requires --approve-write")
    if args.registry_directory is not None and not args.registry_directory.is_dir():
        raise Error("Registry directory must already exist")
    result = management_cli.initialize(args, root, {
        name: getattr(args, name) for name in (
            "key", "name", "profile", "mode", "providers", "notion_mcp", "skills",
            "github_url", "owner", "dry_run", "show_file",
        )
    })
    if args.show_file is not None:
        return result
    if result["dry_run"]:
        if args.notion_link or args.notion_parent:
            result["notion"] = "Would link or create the selected portfolio"
        return result
    key = result["project"]["id"]
    if args.notion_link or args.notion_parent:
        store = Store(root)
        result["notion"] = (
            notion.attach(store, key, args.notion_link) if args.notion_link else
            notion.create_portfolio(
                store, key, args.notion_parent, notion.NotionApi.from_env(), approve=True
            )
        )
    if args.registry_directory is not None:
        result["registry"] = _registry(root, args.registry_directory, key)
    return result


def _notion(args, store, project, root):
    action = args.action
    if action == "status":
        with store.transaction(write=False) as conn:
            return {
                "project": project, "portfolio": get(conn, "notion", project),
                "knowledge_v2": notion_v2.status(conn, project),
                "operations": [
                    entry for entry in records(conn, "notion")
                    if entry["id"].startswith(f"{project}/")
                ],
            }
    if action == "sync" and args.dry_run:
        return notion_sync.preview(store, project, args.kind, args.key, document(root, args.data))
    if action == "link":
        return notion.attach(
            store, project, args.url, notion.NotionApi.from_env() if args.verify else None
        )
    if action in {"create", "publish", "setup", "sync"} and not args.approve_write:
        raise Error("Notion writes require --approve-write")
    gateway = notion.NotionApi.from_env()
    if action == "setup":
        return notion_v2.setup(
            store, project, gateway, parent=args.parent, portfolio=args.portfolio, approve=True,
        )
    if action == "sync":
        related = {}
        for directory in dict.fromkeys(path.resolve() for path in args.related):
            related_id = settings(directory)["project"]["id"]
            if related_id == project or related_id in related:
                raise Error("Select at most one checkout per other project ID")
            related[related_id] = Store(directory)
        data = document(root, args.data)
        return notion_sync.sync(store, project, args.kind, args.key, data, gateway, related=related, approve=True)
    if action == "query":
        return notion_sync.query(
            store, project, args.kind, gateway, key=args.key, state=args.state, text=args.text,
            limit=args.limit, include_details=args.include_details,
        )
    if action == "brief":
        return notion.brief(store, project, gateway, args.query, args.page, args.budget)
    if action == "create":
        return notion.create_portfolio(store, project, args.parent, gateway, approve=True)
    if action == "reconcile":
        return notion.reconcile(store, project, args.operation, args.url, gateway)
    return notion.publish(store, project, args.kind, args.key, gateway, approve=True)


def _related(roots, root):
    output = []
    for directory in dict.fromkeys(path.resolve() for path in roots):
        if directory == root:
            continue
        project = settings(directory)["project"]["id"]
        with Store(directory).transaction(write=False) as conn:
            output.append((project, records(conn, "knowledge")))
    return tuple(output)


def _state_command(args, root, cfg):
    name, action = args.command, args.action
    project = cfg["project"]["id"]
    if name == "registry" and action == "sync":
        return _registry(root, args.directory, project)
    if name == "registry" and args.directory is not None:
        with Store(args.directory.resolve()).transaction(write=False) as conn:
            return records(conn, "project")
    agent, checkout = getattr(args, "agent", None), str(root)
    if agent:
        from aek import notes_cli

        store, checkout = notes_cli.acting_store(root)
    else:
        store = Store(root)
    if name == "notion":
        return _notion(args, store, project, root)
    data = document(root, getattr(args, "data", None))
    if name == "context" and action == "brief" and args.level == 1 and args.related:
        raise Error("Cross-project retrieval requires focused context level 2")
    related = _related(args.related, root) if name == "context" and action == "brief" else ()
    read_only = action in {"show", "list", "report", "brief", "context", "artifact"}
    if name == "workflow" and action == "step":
        from aek import notes
        from aek.memory import capture_workflow

        if agent and args.event == "record":
            notes_cli.before_finish(root)
        with store.transaction() as conn:
            notes.guard_workflow(conn, args.key, args.event, agent, checkout)
            result = workflow.advance(conn, root, args.key, args.event, data)
        capture = capture_workflow(root, cfg, store, args.event, result)
        if agent:
            result |= notes_cli.after_step(store, result, args.event)
        return result | {"memory_capture": capture} if capture else result
    with store.transaction(write=not read_only) as conn:
        if name == "workflow":
            from aek import workflow_modules

            if action == "start":
                contract = None
                if args.small:
                    if args.change:
                        raise Error("A small job has no OpenSpec change. Start it without --small")
                    return workflow.create_small(conn, root, args.key, args.objective, args.criterion, args.steps or [],
                                                 data, project=project)
                if args.steps:
                    raise Error("Only a small job names its steps at the start. Add --small, or plan with workflow step")
                if args.module or args.recipe:
                    contract = workflow_modules.create_contract(
                        root, conn, project, args.module, args.recipe, data.pop("contract", {}),
                    )
                return workflow.create(
                    conn, args.key, args.objective, args.criterion, data, args.change, contract=contract,
                    project=project,
                )
            if action == "approve":
                from aek import plan_yes

                return plan_yes.approve(root, conn, project, args.key, reviewer=args.reviewer,
                                        approver=args.approved_by, approval=args.approve)
            if action == "list":
                return [{key: row[key] for key in ("id", "objective", "stage", "change")} | {
                    "module": workflow_modules.current(row["contract"]) if "contract" in row else None,
                    "dependencies": row.get("contract", {}).get("dependencies", []),
                } for row in records(conn, "workflow")]
            if action == "context":
                task = required(conn, "workflow", identifier(args.key))
                if args.resume:
                    from aek.workflow_continuity import resume

                    return resume(root, conn, project, task)
                return workflow_modules.task_context(root, cfg, conn, task)
            if action == "artifact":
                from aek.workflow_continuity import artifact

                return artifact(root, conn, project, args.reference, args.task)
            return required(conn, "workflow", identifier(args.key))
        if name == "openspec":
            return workflow.approve_plan(conn, root, args.change, args.approved_by)
        if name == "context":
            if action == "snapshot":
                return knowledge.snapshot(conn, data)
            if action == "show":
                return required(conn, args.kind, identifier(args.key))
            return knowledge.brief(cfg, conn, args.query, budget=args.budget, level=args.level, related=related)
        if name == "knowledge":
            return knowledge.knowledge(conn, args.key, data)
        if name == "handoff":
            return (knowledge.handoff(conn, args.key, data, root=root, project=project)
                    if action == "create" else records(conn, "handoff"))
        if name == "research":
            if action == "new-phase":
                return research.new_phase(conn, args.key, data)
            if action == "advance":
                return research.advance(conn, args.key, data, root=root)
            if action == "add":
                return research.add_item(conn, args.phase, args.kind, args.key, data, root=root, cfg=cfg)
            if action == "show":
                phase = required(conn, "phase", identifier(args.key))
                from aek.scientific import guidance_view
                from aek.scientific_evidence import EvidenceReview

                review = EvidenceReview(root, conn, args.key)
                if args.item:
                    item = required(conn, "research", f"{args.key}/{identifier(args.item)}")
                    return review.report(phase, [item]) if args.review else review.annotate(item)
                rows = research.phase_items(conn, args.key)
                if args.review:
                    return review.report(phase, rows)
                return phase | guidance_view(cfg, phase) | {
                    "records": [review.annotate(row) for row in rows],
                }
            return records(conn, "phase")
        if name == "usage":
            if action == "record":
                if args.format == "codex-0.171.0":
                    from aek.usage_observations import codex_snapshot

                    data = codex_snapshot(data)
                return knowledge.usage(conn, args.key, data, root=root, cfg=cfg)
            if action == "purge-observations":
                from aek import usage_observations

                return {"deleted": usage_observations.purge(root, cfg, conn)}
            return knowledge.usage_report(conn, root=root, cfg=cfg, task=identifier(args.workflow) if args.workflow else None)
        return records(conn, "project")


def run(args):
    from aek import management_cli

    name = args.command
    if name == "workflow" and args.action == "catalog":
        from aek import workflow_modules

        return workflow_modules.catalog()
    if name in management_cli.COMMANDS or (name == "doctor" and args.global_status):
        return management_cli.run(args)
    if name in {"init", "install", "new-project"}:
        return _init(args)
    root = args.root.resolve()
    if name in {"agent", "note", "vault"}:
        from aek import notes_cli

        return notes_cli.run(root, args)
    if name == "doctor":
        if args.inspect:
            raise Error("Use --global to inspect a selected checkout")
        return doctor(root)
    if name == "notion" and args.action == "schema":
        return notion_v2.info()
    if name == "validate":
        return installation.validate(root)
    if name == "profile":
        return {"default_mode": "balanced", "modes": MODES, "profiles": PROFILES,
                "templates": installation.TEMPLATES}
    if name == "eval":
        from aek import eval_cli

        return eval_cli.run(args.root.absolute(), args, document)
    if name == "openspec" and args.action == "check":
        return workflow.check_openspec(root, args.change)
    if name == "context" and args.action == "summarize":
        return knowledge.summarize(root, args.file, args.limit)
    if name == "context" and args.action == "original":
        return knowledge.original(root, args.file, args.start, args.limit)
    if name == "intelligence" and args.action == "understand":
        from aek import codebase_understanding

        return codebase_understanding.run(root, args)
    if name == "context" and args.action == "brief" and (main := main_with(root, f"{LOCAL}/state.sqlite3")):
        # Every agent is told to start with this, and it only reads the record.
        from aek import protect

        return _state_command(args, main, settings(main)) | protect.look(main, Store(main)) | {"read_from": str(main)}
    cfg = settings(root)
    if name == "check":
        from aek import checks

        return checks.command(root, cfg["project"]["id"], args, document(root, getattr(args, "data", None)))
    if name == "merge":
        from aek import merge

        return merge.command(root, cfg["project"]["id"], args)
    if name == "context":
        from aek import context_cli

        if args.action in context_cli.ACTIONS:
            return context_cli.run(root, cfg, args)
    if name == "research":
        from aek import scientific

        if args.action in scientific.ACTIONS:
            return scientific.run(root, cfg, args, document(root, getattr(args, "data", None)))
    if name == "memory":
        from aek import memory_cli
        from aek.memory_records import check_input_path

        def memory_data(selected):
            check_input_path(root, args.data, selected)
            return document(root, args.data)

        return memory_cli.run(root, cfg, args, memory_data)
    if name == "skills":
        from aek import skills

        return skills.run(root, cfg, args, document(root, getattr(args, "data", None)))
    if name in {"environments", "delegate", "workspace"}:
        from aek import coordination

        return coordination.run(root, cfg, args, document(root, getattr(args, "data", None)))
    if name == "orchestration":
        from aek import orchestration_cli

        return orchestration_cli.run(root, cfg, args, document(root, getattr(args, "data", None)))
    if name == "intelligence":
        from aek import intelligence

        return intelligence.run(root, cfg, args)
    if name == "models":
        models = cfg.get("models", [])
        if args.action == "list":
            return models
        if args.action == "api-status":
            with Store(root).transaction(write=False) as conn:
                return required(conn, "api-request", identifier(args.key))
        if args.action in {"api-preview", "api-run"}:
            data = document(root, args.data)
            fields = (cfg, args.key, args.provider, args.model, args.max_output_tokens, data)
            if args.action == "api-preview":
                return model_api.preview(*fields)
            return model_api.dispatch(
                Store(root), *fields, approval_digest=args.approved_digest, approval_ref=args.approval_ref,
            )
        task = document(root, args.data)
        result = routing.recommend(
            task, models, cfg["project"]["mode"], host=args.host,
            current=args.current, allow_paid=args.allow_paid, approval=args.approval,
        )
        if args.record is not None:
            key = identifier(args.record)
            with Store(root).transaction() as conn:
                put(conn, "routing", key, {
                    "id": key, "recorded_at": now(), "task": routing.task_profile(task),
                    "mode": cfg["project"]["mode"], "decision": result,
                })
        return result
    if name == "context" and args.action == "brief":
        from aek import protect

        return _state_command(args, root, cfg) | protect.look(root, Store(root))
    return _state_command(args, root, cfg)


def main(argv=None) -> int:
    from aek import notes_cli

    args = parser().parse_args(argv)
    code = _main(args)
    notes_cli.remind(args)
    return code


def _main(args) -> int:
    try:
        result = run(args)
    except (Error, ValueError, OSError, sqlite3.Error, TypeError) as exc:
        message = str(exc) if isinstance(exc, Error) else f"{type(exc).__name__}. Inspect input or project state"
        print(f"aek: {redact(message)}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=True))
    if isinstance(result, dict) and (result.get("valid") is False or result.get("passed") is False):
        return 1
    if isinstance(result, dict) and isinstance(result.get("files"), dict) and "conflict" in result["files"].values():
        return 1
    return 0
