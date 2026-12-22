"""Recording and reporting commands beside the six legacy AEK evaluations."""


def add_parsers(actions, data_arg):
    from aek import eval_calibration_cli, eval_pilot_cli

    eval_pilot_cli.add_parsers(actions, data_arg)
    eval_calibration_cli.add_parsers(actions, data_arg)
    actions.add_parser("list", help="List the built-in evaluation suites")
    inspect = actions.add_parser("inspect", help="Show a reviewed fixture contract")
    inspect.add_argument("case")
    inspect.add_argument("--starter", action="store_true", help="Emit only public software starter files")
    inspect.add_argument("--seed", type=int)
    run = actions.add_parser("run")
    run.add_argument("--suite")
    run.add_argument("--case", action="append", default=[])
    run.add_argument("--arm")
    run.add_argument("--level", type=int, choices=(1, 2, 3))
    run.add_argument("--seed", type=int)
    run.add_argument("--timeout", type=int)
    run.add_argument("--repeat", type=int)
    run.add_argument("--record", metavar="ID")
    sensitivity = actions.add_parser("sensitivity", help="Run benign controlled faults against independent oracles")
    sensitivity.add_argument("--suite", default="all")
    sensitivity.add_argument("--case", action="append", default=[])
    sensitivity.add_argument("--seed", type=int)
    report = actions.add_parser("report", help="Export a recorded local evaluation")
    report.add_argument("key")
    report.add_argument("--artifact", metavar="SHA256")
    actions.add_parser("verify", help="Check recorded bytes and run the independent oracle").add_argument("key")
    compare = actions.add_parser("compare", help="Compare matched, verified local trials")
    compare.add_argument("left")
    compare.add_argument("right")
    native = data_arg(actions.add_parser("native-plan", help="Preview or record an exact manual native plan"),
                      required=True)
    native.add_argument("key")
    native.add_argument("--approve", metavar="DIGEST")


def run(root, args, document):
    from aek.core import Error

    action = args.action
    if action == "calibration":
        from aek import eval_calibration_cli

        return eval_calibration_cli.run(root, args, document)
    if action == "pilot":
        from aek import eval_pilot_cli

        return eval_pilot_cli.run(root, args, document)
    if action == "run" and args.suite is None:
        if args.case or any(value is not None for value in
                            (args.arm, args.level, args.seed, args.timeout, args.repeat, args.record)):
            raise Error("Select --suite for a comprehensive evaluation")
        from aek.evaluation import run_evaluation

        return run_evaluation()

    from aek import environment_registry as env
    from aek import eval_manifest as manifest
    from aek import eval_native, eval_results
    from aek.core import Store, get, identifier, settings

    if action == "list":
        return {"schema": manifest.SCHEMA, "legacy": "aek eval run", "suites": [
            {"id": row["id"], "version": row["version"], "cases": [
                {key: case[key] for key in ("id", "domain", "level", "arms", "native")}
                for case in row["cases"]
            ]} for row in manifest.catalog().values()
        ]}
    if action == "inspect":
        _, case = manifest.selection("all", (identifier(args.case),))[0]
        if args.starter:
            return eval_native.starter(case, manifest.DEFAULT_SEED if args.seed is None else args.seed)
        if args.seed is not None:
            raise Error("Use --seed with --starter or run")
        return manifest.inspect(case)
    if action in {"run", "sensitivity"}:
        seed = manifest.DEFAULT_SEED if args.seed is None else args.seed
        cases = manifest.selection(args.suite, tuple(args.case), getattr(args, "level", None) or 3)
        if action == "sensitivity":
            selected = [(suite, case, "fault" if "fault" in case["arms"] else "baseline")
                        for suite, case in cases if "fault" in case["arms"] or case["native"]]
            if not selected or args.case and len(selected) != len(cases):
                raise Error("Select cases with reviewed controlled faults")
            values = [eval_results.run([(suite, case)], arm=arm, seed=seed, repeats=1, timeout=None)[0][0]
                      for suite, case, arm in selected]
            detected = sum(row["status"] == "incorrect-output" for row in values)
            return {"schema": manifest.SCHEMA, "faults": len(values), "detected": detected,
                    "passed": detected == len(values), "trials": values}
        store, key = None, None
        if args.record is not None:
            key = identifier(args.record)
            root = env.safe_path(root)
            cfg = settings(root)
            store = Store(root)
            with store.transaction(write=False) as conn:
                if get(conn, eval_results.BATCH, key) or get(conn, eval_native.KIND, key):
                    raise Error("Evaluation ID already exists. Use a distinct ID for a retry")
        trials = eval_results.run(cases, arm=args.arm, seed=seed,
                                  repeats=1 if args.repeat is None else args.repeat, timeout=args.timeout)
        summary = eval_results.batch(trials)
        if store:
            with store.transaction() as conn:
                return eval_results.record(conn, key, summary | {"project": cfg["project"]["id"]}, trials)
        return summary
    root = env.safe_path(root)
    cfg = settings(root)
    store = Store(root)
    with store.transaction(write=action == "native-plan" and args.approve is not None) as conn:
        if action == "report":
            if plan := get(conn, eval_native.KIND, identifier(args.key)):
                if args.artifact:
                    raise Error("A pending native plan has no output artifacts")
                return {"native_plan": plan}
            return eval_results.report(conn, args.key, args.artifact)
        if action == "verify":
            return eval_results.verify(conn, args.key)
        if action == "compare":
            return eval_results.compare(conn, args.left, args.right)
        if get(conn, eval_results.BATCH, identifier(args.key)):
            raise Error("Evaluation ID already exists")
        return eval_native.preview(cfg, conn, args.key, document(root, args.data), args.approve)
