"""Public local CLI for the deterministic fake-worker scheduler."""
from aek import scheduler
from aek.core import Store
from aek.workspace import digest


def add_parsers(commands, data_arg):
    group = commands.add_parser("scheduler", help="Simulate a durable read-only graph without launching workers")
    actions = group.add_subparsers(dest="action", required=True)
    for name in ("preview", "freeze", "status", "launch", "receipt", "complete", "verify", "retry", "tick", "finish"):
        command = actions.add_parser(name)
        command.add_argument("key")
        if name in {"preview", "freeze"}:
            command.add_argument("--workflow", required=True)
        if name in {"receipt", "complete", "verify", "retry"}:
            command.add_argument("node")
        if name in {"preview", "freeze", "receipt", "complete", "verify", "retry", "tick"}:
            data_arg(command, required=True)


def run(root, cfg, args, data):
    action, project = args.action, cfg["project"]["id"]
    with Store(root).transaction(write=action not in {"preview", "status"}) as conn:
        if action == "preview":
            graph = scheduler.preview(root, conn, project, args.key, args.workflow, data)
            return graph | {"approval_digest": digest(graph)}
        if action == "freeze":
            return scheduler.freeze(root, conn, project, args.key, args.workflow, data)
        if action == "status":
            return scheduler.status(root, conn, project, args.key)
        return scheduler.update(root, conn, project, args.key, action, getattr(args, "node", None), data)
