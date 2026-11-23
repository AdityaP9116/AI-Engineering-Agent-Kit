"""Real-project study commands within the existing eval group."""

from statistics import median

from aek import eval_pilot_spec as spec
from aek import eval_pilots as pilots
from aek.core import Error, Store, identifier, settings
from aek.environment_registry import safe_path


def add_parsers(actions, data_arg):
    pilot = actions.add_parser("pilot", help="Prepare and review real-project effectiveness pilots")
    commands = pilot.add_subparsers(dest="pilot_action", required=True)
    commands.add_parser("list")
    commands.add_parser("inspect").add_argument("task")
    prepare = data_arg(commands.add_parser("prepare"), required=True)
    prepare.add_argument("key")
    prepare.add_argument("task")
    prepare.add_argument("arm", choices=tuple(spec.ARMS))
    prepare.add_argument("--source", required=True, help="Separate local source cache, absolute path")
    prepare.add_argument("--workspace", required=True, help="New trial directory, absolute path")
    prepare.add_argument("--openspec-skills", help="Reviewed OpenSpec 2.1.1 project output, absolute path")
    prepare.add_argument("--build-scratch", help="New external disposable Cargo output path, absolute")
    plan = data_arg(commands.add_parser("plan"))
    plan.add_argument("key")
    plan.add_argument("--approve", metavar="DIGEST")
    inspection = commands.add_parser("inspect-final")
    inspection.add_argument("key")
    inspection.add_argument("--artifacts", required=True, help="Private patch and commit, outside the trial")
    inspection.add_argument("--stopped-at", required=True, help="Attested UTC time all trial processes stopped")
    result = data_arg(commands.add_parser("import"), required=True)
    result.add_argument("key")
    result.add_argument("--artifacts", required=True, help="Private result files, outside the trial")
    result.add_argument("--approve", metavar="DIGEST")
    grade = commands.add_parser("grade-prepare")
    grade.add_argument("key")
    grade.add_argument("--artifacts", required=True)
    grade.add_argument("--workspace", required=True)
    for action in ("report", "verify"):
        commands.add_parser(action).add_argument("key")
    compare = commands.add_parser("compare")
    compare.add_argument("keys", nargs="+")


def _group_key(prep):
    from aek.eval_manifest import fingerprint

    return fingerprint({
        "project": prep["project"], "task": prep["task"],
        "controls": prep["controls"], "prompt": prep["files"]["PILOT-TASK.md"],
    })


def compare(root, conn, keys):
    if not 2 <= len(keys) <= 48 or len(set(keys)) != len(keys):
        raise Error("Choose two to 48 distinct reviewed pilot results")
    groups = {}
    cohorts = set()
    for key in keys:
        row = pilots.verify(root, conn, key)
        prep = pilots.plan_for(conn, key)["preparation"]
        controls = prep["controls"]
        cohorts.add(tuple(controls[name] for name in ("host", "evidence_class", "study", "model",
                                                      "effort", "host_version", "environment", "hardware")))
        arms = groups.setdefault(_group_key(prep), {})
        if prep["arm"] in arms:
            raise Error("One result per arm for each matched task and repeat")
        arms[prep["arm"]] = {"id": key, "task": prep["task"]["id"], "arm": prep["arm"],
                            "repeat": controls["repeat"], "position": prep["position"],
                            "state": row["state"], "grade": row["grade"],
                            "final_worktree_integrity": row["final_worktree_integrity"],
                            "final_worktree_reason": (row.get("final_worktree") or {}).get("reason"),
                            "metrics": row["metrics"], "limitations": row["result"]["limitations"]}
    if len(cohorts) != 1 or any(len(arms) < 2 for arms in groups.values()):
        raise Error("Compare matched controls and one provider, evidence class and study at a time")
    comparisons = []
    for arms in groups.values():
        for earlier, later in (("a", "b"), ("b", "c"), ("c", "d"), ("a", "d")):
            if earlier not in arms or later not in arms:
                continue
            left, right = arms[earlier], arms[later]
            graded = {"verified", "failed"}
            correctness = None
            if (left["state"] in graded and right["state"] in graded
                    and left["grade"] and right["grade"]
                    and all(row["final_worktree_integrity"] == "passed" for row in (left, right))):
                correctness = int(right["state"] == "verified") - int(left["state"] == "verified")
            deltas = {metric: (right["metrics"][metric] - left["metrics"][metric]
                               if right["metrics"][metric] is not None and left["metrics"][metric] is not None
                               else None) for metric in sorted(pilots.METRICS)}
            comparisons.append({"task": left["task"], "repeat": left["repeat"], "from": earlier,
                                "to": later, "correctness_delta": correctness, "metric_deltas": deltas})
    if not comparisons:
        raise Error("Use at least one supported arm contrast, A/B, B/C, C/D or A/D")
    trials = [row for arms in groups.values() for row in arms.values()]
    overview = {}
    for arm in spec.ARMS:
        values = [row for row in trials if row["arm"] == arm]
        if values:
            durations = [row["metrics"]["wall_ms"] for row in values if row["metrics"]["wall_ms"] is not None]
            overview[arm] = {
                "trials": len(values),
                "correct": sum(row["state"] == "verified" and row["final_worktree_integrity"] == "passed"
                               for row in values),
                "unverified_worktree": sum(row["final_worktree_integrity"] != "passed" for row in values),
                "failed": sum(row["state"] == "failed" for row in values),
                "pending_or_other": sum(row["state"] not in {"verified", "failed"} for row in values),
                "wall_ms_observations": len(durations), "median_wall_ms": median(durations) if durations else None,
                "range_wall_ms": [min(durations), max(durations)] if durations else None,
            }
    provider, evidence_class, study, model, effort, host_version, _, _ = cohorts.pop()
    return {"provider": provider, "evidence_class": evidence_class, "study": study,
            "model": model, "effort": effort, "host_version": host_version,
            "trial_count": len(trials), "task_count": len({row["task"] for row in trials}),
            "overview": overview, "trials": trials, "contrasts": comparisons,
            "limitations": "Descriptive matched outcomes. Intervals require more independent repeats."}


def run(root, args, document):
    action = args.pilot_action
    if action == "inspect":
        return spec.case(args.task) | {"arms": spec.ARMS}
    if action == "list":
        conn_path = root / ".aek/local/state.sqlite3"
        prepared = []
        if conn_path.is_file():
            with Store(safe_path(root)).transaction(write=False) as conn:
                prepared = pilots.list_prepared(conn)
        return {"cases": list(spec.catalog().values()), "arms": spec.ARMS, "prepared": prepared}
    root = safe_path(root)
    cfg = settings(root)
    key = identifier(args.key) if hasattr(args, "key") else None
    data = document(root, args.data) if getattr(args, "data", None) else None
    write = action in {"prepare", "inspect-final"} or action in {"plan", "import"} and args.approve is not None
    with Store(root).transaction(write=write) as conn:
        if action == "prepare":
            return pilots.prepare(root, cfg, conn, key, args.task, args.arm, data,
                                  args.source, args.workspace, args.openspec_skills, args.build_scratch)
        if action == "plan":
            return pilots.approval(cfg, conn, key, data, args.approve)
        if action == "inspect-final":
            return pilots.inspect_final(root, conn, key, args.artifacts, args.stopped_at)
        if action == "import":
            return pilots.import_result(root, conn, key, data, args.artifacts, args.approve)
        if action == "grade-prepare":
            return pilots.grade_checkout(root, conn, key, args.artifacts, args.workspace)
        if action == "verify":
            return pilots.verify(root, conn, key)
        if action == "compare":
            return compare(root, conn, [identifier(key) for key in args.keys])
        return pilots.report(conn, key)
