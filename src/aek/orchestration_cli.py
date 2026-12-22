"""CLI for local recommendations, evidence and existing delegation previews."""

from aek import coordination, orchestration, orchestration_models, orchestration_outcomes
from aek import environment_registry as env
from aek.core import Error, Store, identifier, required


def add_parsers(commands, data_arg):
    group = commands.add_parser("orchestration", help="Recommend compatible native work without dispatch")
    actions = group.add_subparsers(dest="action", required=True)
    recommend = data_arg(actions.add_parser("recommend"), required=True)
    recommend.add_argument("--record", metavar="KEY", help="Explicitly write a local recommendation receipt")
    preview = data_arg(actions.add_parser("preview-handoff"), required=True)
    preview.add_argument("key", help="Proposed assignment ID")
    preview.add_argument("--recommendation", required=True)
    observe = data_arg(actions.add_parser("observe"), required=True)
    observe.add_argument("key", help="Exact configured model identifier")
    observe.add_argument("--host", choices=env.AGENTS, required=True)
    observe.add_argument("--environment", required=True)
    data_arg(actions.add_parser("outcome"), required=True).add_argument("key")
    report = actions.add_parser("report")
    report.add_argument("key", nargs="?")
    report.add_argument("--workflow", help="Show task activity, reviewed assignments, and imported native receipt coverage")


def run(root, cfg, args, data):
    root = env.safe_path(root)
    action = args.action
    writes = action in {"observe", "outcome"} or bool(getattr(args, "record", None))
    with Store(root).transaction(write=writes) as conn:
        if action == "recommend":
            if args.record is not None:
                return orchestration.record(root, cfg, conn, args.record, data)
            return orchestration.decide(root, cfg, conn, data)
        if action == "report":
            if args.workflow:
                if args.key:
                    raise Error("Choose a recommendation key or a workflow")
                return orchestration_outcomes.task_activity(root, cfg, conn, identifier(args.workflow))
            return orchestration_outcomes.report(conn, args.key)
        if action == "observe":
            target = required(conn, env.KIND, identifier(args.environment))
            return orchestration_models.observe(cfg, conn, target, args.host, args.key, data)
        if action == "preview-handoff":
            request = orchestration.delegation_request(root, cfg, conn, args.recommendation, data)
            result = coordination.propose(root, cfg, conn, args.key, request)
            return result | {"request": request, "recorded": False,
                             "handoff_packet": coordination._packet(result["contract"])
                             if result["state"] == "recommended" else None}
        return orchestration_outcomes.record(cfg, conn, args.key, data)
