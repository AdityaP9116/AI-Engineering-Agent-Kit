"""Operator status and receipt surface for the synthetic read-only adapter."""
import sys

from aek import native_readonly
from aek.core import Store


def add_parsers(commands, data_arg):
    group = commands.add_parser("native-readonly", help="Inspect or attest a synthetic read-only fixture")
    actions = group.add_subparsers(dest="action", required=True)
    actions.add_parser("profile")
    wire = actions.add_parser("replay-0114", help="Decode an injected Codex 0.114.0 JSONL fixture from stdin")
    wire.add_argument("graph")
    wire.add_argument("node")
    wire.add_argument("--attempt", required=True, type=int)
    wire.add_argument("--launch-id", required=True)
    wire.add_argument("--request-id", required=True, type=int)
    wire.add_argument("--thread-id", required=True)
    wire.add_argument("--turn-id", required=True)
    for action in ("bind", "event", "status", "rehearse"):
        command = actions.add_parser(action)
        command.add_argument("graph")
        command.add_argument("node")
        if action == "status":
            command.add_argument("--attempt", type=int, help="Inspect a particular claim or prior attempt")
        if action in {"bind", "event"}:
            data_arg(command, required=True)
        if action == "rehearse":
            from aek.native_fixture import SCENARIOS

            command.add_argument("--scenario", choices=SCENARIOS, required=True)


def run(root, cfg, args, data):
    if args.action == "profile":
        return native_readonly.profile()
    if args.action == "replay-0114":
        from aek import codex_wire_0114

        return codex_wire_0114.cli_replay(root, cfg, args, sys.stdin.fileno())
    if args.action == "rehearse":
        from aek import native_fixture

        return native_fixture.rehearse(root, cfg, args.graph, args.node, args.scenario)
    with Store(root).transaction(write=args.action != "status") as conn:
        if args.action == "status":
            return native_readonly.status(conn, args.graph, args.node, args.attempt)
        operation = native_readonly.bind if args.action == "bind" else native_readonly.event
        return operation(root, conn, cfg["project"]["id"], args.graph, args.node, data)
