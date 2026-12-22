"""Offline read-only monitoring surface."""
from aek import monitoring
from aek.core import Store


def add_parsers(commands):
    group = commands.add_parser("monitor", help="Read minimized offline orchestration evidence")
    actions = group.add_subparsers(dest="action", required=True)
    report = actions.add_parser("report")
    target = report.add_mutually_exclusive_group()
    target.add_argument("--graph")
    target.add_argument("--workflow")


def run(root, cfg, args):
    with Store(root).transaction(write=False) as conn:
        conn.execute("PRAGMA query_only=ON")
        return monitoring.report(root, cfg, conn, args.graph, args.workflow)
