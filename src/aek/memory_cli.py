"""Command surface for memory with previewed writes and optional integration diagnostics."""

from __future__ import annotations

from pathlib import Path

from aek import memory_records as mr
from aek.core import MODES, Error, Store, get, identifier, put, records, settings, trusted_command
from aek.memory import TRUST, LocalMemory, select


def add_parsers(commands, data_arg):
    memory = commands.add_parser("memory", help="Manage reviewed project session memory")
    actions = memory.add_subparsers(dest="action", required=True)
    for action in ("status", "doctor", "sessions"):
        actions.add_parser(action)
    for action in ("start", "summarize", "promote"):
        item = data_arg(actions.add_parser(action), required=True)
        item.add_argument("key")
        if action == "promote":
            item.add_argument("--approve")
    for action in ("policy", "import"):
        data_arg(actions.add_parser(action), required=True).add_argument("--approve")
    show = actions.add_parser("show")
    show.add_argument("key")
    resume = actions.add_parser("resume")
    resume.add_argument("key")
    resume.add_argument("--query", default="")
    search = actions.add_parser("search")
    search.add_argument("query", nargs="?", default="")
    for field in ("session", "task", "file", "symbol", "category", "revision", "since"):
        search.add_argument(f"--{field}")
    search.add_argument("--related", action="append", type=Path, default=[])
    search.add_argument("--limit", type=int, default=10)
    search.add_argument("--budget", type=int)
    context = actions.add_parser("context")
    context.add_argument("query", nargs="?", default="")
    context.add_argument("--budget", type=int)
    for action in ("export", "delete"):
        cmd = actions.add_parser(action)
        cmd.add_argument("--id", action="append", default=[])
        cmd.add_argument("--session")
        if action == "export":
            cmd.add_argument("--reviewed-by", required=True)
        else:
            cmd.add_argument("--expired", action="store_true")
            cmd.add_argument("--approve")


def doctor(root, backend):
    registry = [row for row in records(backend.conn, "skill")
                if row.get("upstream") == mr.CLAUDE_MEM["repository"]]
    return {
        "local": {"status": backend.status(), "capture_source": "approved AEK workflow events",
                  "worker": False, "network": False, "observer_usage": 0, "embedding_usage": 0},
        "claude-mem": mr.CLAUDE_MEM | {
            "local_launcher_on_path": trusted_command("claude-mem", root) is not None,
            "registry_candidates": [candidate["id"] for candidate in registry],
            "interface": "reviewed host MCP results through structured import",
            "state": "manual-import" if backend.policy["allow_claude_mem_import"] else "disabled",
            "native_runtime_verified": False, "upstream_delete": "outside AEK",
            "observer_usage": None, "embedding_usage": None,
        },
        "basic-memory": {"state": "deferred", "version": "1.0.0",
                         "revision": "c9bd187b83baba549d5cd16bacc180f8023d51c8"},
    }


def _search(root, backend, args):
    limit = mr.number(args.limit, 1, 30, "Result limit")
    context = backend.cfg.get("context", {})
    default = MODES[backend.cfg["project"]["mode"]]["focused"]
    budget = mr.number(args.budget, 100, 100_000, "Token budget") if args.budget is not None else context.get(
        "focused", default)
    filters = {key: getattr(args, key) for key in ("session", "task", "category", "revision", "since", "file", "symbol")}
    rows = backend.ranked(args.query, **filters, limit=limit)
    admitted = {backend.project}
    if args.related and not args.query.strip():
        raise Error("Related-project searches require a focused query")
    if len(args.related) > 4:
        raise Error("Select at most four related projects")
    for path in dict.fromkeys(directory.resolve() for directory in args.related):
        if path == root or not mr.native(path):
            raise Error("Select a distinct native related project checkout")
        config = settings(path)
        project = config["project"]["id"]
        if project in admitted:
            raise Error("Related project identity is ambiguous")
        admitted.add(project)
        with Store(path).transaction(write=False) as conn:
            related = LocalMemory(path, config, conn)
            if not related.policy["enabled"] or backend.project not in related.policy["share_with"]:
                raise Error("The source project has not approved memory retrieval for this project")
            rows.extend(related.ranked(args.query, **filters, limit=limit))
    rows.sort(key=lambda pair: (pair[0], pair[1]["observed_at"], pair[1]["id"]), reverse=True)
    return {"results": select([row for _, row in rows], budget, limit), "budget_estimate": budget, "trust": TRUST}


def run(root, cfg, args, read_data):
    if not mr.native(root):
        raise Error("Use a separate native checkout for memory. Export and import reviewed records across environments")
    action = args.action
    approve = getattr(args, "approve", None)
    write = action in {"start", "summarize"} or approve is not None
    with Store(root).transaction(write=write) as conn:
        backend = LocalMemory(root, cfg, conn)
        def data():
            return read_data(backend.policy)

        if action == "status":
            return backend.status()
        if action == "doctor":
            return doctor(root, backend)
        if action == "policy":
            preview = mr.policy_preview(conn, backend.project, backend.owner, data())
            if approve is not None:
                mr.approve(preview, approve)
                put(conn, mr.OWNER, "current", backend.owner, replace=True)
                put(conn, mr.POLICY, "current", preview["after"], replace=True)
            return preview | {"applied": approve is not None}
        if action == "sessions":
            return backend.sessions()
        if action == "start":
            return backend.start(args.key, data())
        if action == "resume":
            return backend.resume(args.key, args.query)
        if action == "summarize":
            return backend.summarize(args.key, data())
        if action == "import":
            return backend.import_data(data(), approve)
        if action == "search":
            return _search(root, backend, args)
        if action == "context":
            return backend.context(args.query, budget=args.budget)
        if action == "show":
            backend.enabled()
            key = mr.fingerprint(args.key)
            summary = get(conn, mr.SUMMARY, key)
            if summary:
                backend.session(summary["session"])
                if not backend.retained(summary["closed_at"]):
                    raise Error("Summary exceeds the current retention period")
                for ref in summary["data"]["observations"]:
                    backend.observation(ref)
                return summary | {"trust": TRUST}
            return backend.show(key)
        if action == "promote":
            return backend.promote(args.key, data(), approve)
        session = identifier(args.session) if args.session else None
        mr.items(args.id, mr.BATCH, "selection IDs")
        if action == "export":
            return backend.export(args.id, session, args.reviewed_by)
        if approve is not None:
            conn.execute("PRAGMA secure_delete=ON")
        return backend.deletion(args.id, session, args.expired, approve)
