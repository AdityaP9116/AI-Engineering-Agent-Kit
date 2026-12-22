"""Public commands for detached package-owned offline calibration."""
from pathlib import Path

from aek import eval_calibration


def add_parsers(commands, data_arg):
    group = commands.add_parser("calibration", help="Run bounded preregistered model-free controls")
    actions = group.add_subparsers(dest="calibration_action", required=True)
    plan = actions.add_parser("plan")
    plan.add_argument("--lane", choices=eval_calibration.LANES, default="sequential")
    for action in ("run", "verify", "faults"):
        command = actions.add_parser(action)
        command.add_argument("directory", type=Path)
        if action in {"run", "verify"}:
            command.add_argument("--sha256", required=True)
        if action == "run":
            data_arg(command, required=True)


def run(root, args, document):
    if args.calibration_action == "plan":
        return eval_calibration.plan(args.lane)
    if args.calibration_action == "run":
        return eval_calibration.run(args.directory, document(root, args.data), args.sha256)
    if args.calibration_action == "verify":
        return eval_calibration.verify(args.directory, args.sha256)
    return eval_calibration.faults(args.directory)
