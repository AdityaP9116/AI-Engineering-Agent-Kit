"""Balanced, package-owned model-free controls, separate from native and M6 results."""
from __future__ import annotations

import hashlib
import json
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import permutations
from pathlib import Path

from aek import eval_manifest as manifest
from aek import eval_results, eval_tasks, eval_trial
from aek.core import Error, Store, project_path, put

SCHEMA = 1
CASES = ("window-index", "retry-policy")
MEASUREMENT = "synthetic-control"
ARMS = {
    "plain-sequential": {"treatment": "plain-codex-protocol", "extensions": [], "limit": 1},
    "common-sequential": {
        "treatment": "plain-codex-with-declared-common-workflow", "extensions": ["superpowers", "openspec"], "limit": 1,
    },
    "aek-sequential": {
        "treatment": "aek-with-declared-common-workflow", "extensions": ["superpowers", "openspec"], "limit": 1,
    },
}
CONCURRENCY_ARM = "aek-concurrency-control"
LANES = ("sequential", "concurrency-control")
POLICY = {
    "timeout_seconds": 12, "max_fixture_commands": 32, "max_artifact_bytes": 32_768,
    "permissions": "package-owned-git-and-python-in-disposable-starter-only",
    "model_turns": 0, "network_requests": 0,
}
PUBLIC = ("input.json", "solution.py")
RUN = "calibration-run"
ROW = "calibration-row"
MAX_JSON = 524_288
BATCH_FIELDS = {"schema", "trials", "counts", "at", "passed", "id"}
TRIAL_FIELDS = {
    "case", "case_version", "suite", "suite_version", "case_digest", "arm", "seed", "attempt", "level", "domain",
    "evidence_class", "aek_version", "initial_commit", "final_commit", "executed_source_sha256", "environment",
    "reference_hashes", "metrics", "limits", "artifacts", "status", "reason", "verification", "fixture_visibility",
    "limitations", "verification_method", "reproduce",
}
METRIC_FIELDS = {
    "duration_ms", "verification_ms", "observed_runner_commands", "git_setup_commands", "context_tokens_estimate",
    "context_bytes", "provider_reported_tokens", "tool_calls", "retries", "specialist_handoffs",
    "external_requests", "model_calls", "live_notion_writes",
}


def _cases():
    return {
        case["id"]: (suite, case)
        for suite, case in manifest.selection("software", CASES, 3)
    }


def _snapshot(case, seed):
    data = manifest.fixture(case, seed)
    starter = eval_tasks.sources(case["id"])[0]
    return {
        "input_sha256": manifest.fingerprint(data), "case_sha256": manifest.fingerprint(case),
        "starter_git": eval_trial.initial_revision(data, starter), "starter_sha256": hashlib.sha256(starter.encode()).hexdigest(),
        "reference_hashes": manifest.protocol(case), "public_files": list(PUBLIC),
        "gold_visibility": "outside-participant-worktree-but-package-owned-worker-trusted",
    }


def plan(lane):
    if lane not in LANES:
        raise Error("Select one bounded offline calibration lane")
    cases = _cases()
    orders = tuple(permutations(ARMS))
    rows = []
    if lane == "sequential":
        for case_offset, case_name in enumerate(CASES):
            _, case = cases[case_name]
            for block, order in enumerate(orders, start=1):
                seed = 20261200 + 100 * case_offset + block
                for position, arm in enumerate(order, start=1):
                    rows.append({
                        "id": f"r-{len(rows) + 1:02}", "case": case_name, "block": block, "position": position,
                        "seed": seed, "arm": arm, "budget": dict(POLICY), "snapshot": _snapshot(case, seed),
                        "evidence_class": MEASUREMENT, "worker_arm": "fixed",
                    })
    else:
        for block in range(1, 4):
            for position, case_name in enumerate(CASES, start=1):
                _, case = cases[case_name]
                seed = 20261300 + block
                rows.append({
                    "id": f"r-{len(rows) + 1:02}", "case": case_name, "block": block, "position": position,
                    "seed": seed, "arm": CONCURRENCY_ARM, "budget": dict(POLICY), "snapshot": _snapshot(case, seed),
                    "evidence_class": MEASUREMENT, "worker_arm": "fixed",
                })
    definition = {
        "schema": SCHEMA, "lane": lane, "evidence_class": MEASUREMENT, "rows": rows,
        "treatments": {name: row | {"extensions": list(row["extensions"])} for name, row in ARMS.items()}
        if lane == "sequential" else {
            CONCURRENCY_ARM: {"treatment": "independent-package-fixtures-overlapped", "extensions": [], "limit": 2}
        },
        "extensions_observed": False, "effectiveness": "not-measured", "winner": None,
        "source": "fixed-package-owned-controls", "grader": "existing-independent-software-oracle",
    }
    return {"plan": definition, "sha256": manifest.fingerprint(definition)}


def _read_plan(data, approved):
    if not isinstance(data, dict) or set(data) != {"plan", "sha256"} or not isinstance(data["plan"], dict):
        raise Error("Supply the exact pre-registered calibration plan envelope")
    expected = plan(data["plan"].get("lane"))
    if data != expected or approved != expected["sha256"]:
        raise Error("Calibration plan, permissions, fixtures, or budgets do not match the locked declaration")
    return expected


def _directory(directory, create):
    boundary = Path(tempfile.gettempdir()).resolve()
    given = Path(directory)
    root = given.resolve()
    if not given.is_absolute() or root == boundary or not root.is_relative_to(boundary):
        raise Error("Calibration requires an explicit detached directory below the host temp directory")
    if given.is_symlink() or any((parent / ".git").exists() or (parent / ".aek" / "project.toml").exists()
                                 for parent in (root, *root.parents)):
        raise Error("Do not record calibration inside a project checkout")
    if create:
        try:
            root.mkdir(mode=0o700)
        except OSError:
            raise Error("Use a new scratch directory; repeated or partial cohorts cannot be overwritten") from None
    elif not root.is_dir():
        raise Error("Calibration scratch directory is not available")
    return root


def _write(path, data):
    contents = manifest.raw(data) + b"\n"
    if len(contents) > MAX_JSON:
        raise Error("Calibration artifact exceeded its fixed evidence ceiling")
    with path.open("xb") as stream:
        stream.write(contents)
    return hashlib.sha256(contents).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field in frozen calibration JSON")
        result[key] = value
    return result


def _record(conn, kind, key):
    row = conn.execute("SELECT data FROM records WHERE kind=? AND id=?", (kind, key)).fetchone()
    if row is None or len(row[0]) > MAX_JSON:
        raise Error("Missing or oversized registered calibration record")
    try:
        return json.loads(row[0], object_pairs_hook=_unique)
    except (ValueError, TypeError):
        raise Error("Invalid or duplicate fields in calibration ledger") from None


def _read(root, name):
    path = project_path(root, name)
    if not path.is_file() or path.stat().st_size > MAX_JSON:
        raise Error("Missing or oversized frozen calibration artifact")
    try:
        with path.open("rb") as stream:
            contents = stream.read(MAX_JSON + 1)
        if len(contents) > MAX_JSON:
            raise Error("Frozen calibration artifact exceeds its fixed ceiling")
        return json.loads(contents, object_pairs_hook=_unique), hashlib.sha256(contents).hexdigest()
    except (OSError, ValueError):
        raise Error("Invalid frozen calibration artifact") from None


def _admit(pins, surface):
    if sorted(surface) != sorted(pins["public_files"]):
        raise Error("Participant worktree includes undeclared bytes or grading material")


def _row_status(row, trial, replay):
    expected = row["snapshot"]
    resources = trial["metrics"]
    if (
        row["evidence_class"] != MEASUREMENT or trial["case"] != row["case"]
        or trial["arm"] != row["worker_arm"] or trial["seed"] != row["seed"]
        or trial["attempt"] != row["block"] or trial["case_digest"] != expected["case_sha256"]
        or trial["reference_hashes"] != expected["reference_hashes"]
        or trial["initial_commit"] != expected["starter_git"]
        or trial["artifacts"].get("input.json", {}).get("sha256") != expected["input_sha256"]
        or trial["artifacts"].get("solution.py", {}).get("sha256") != expected["starter_sha256"]
        or trial["limits"] != {
            "timeout_seconds": row["budget"]["timeout_seconds"],
            "artifact_bytes": row["budget"]["max_artifact_bytes"],
        }
        or type(resources["observed_runner_commands"]) is not int
        or not 0 <= resources["observed_runner_commands"] <= row["budget"]["max_fixture_commands"]
        or resources["model_calls"] != 0 or resources["external_requests"] != 0
    ):
        return "invalid-control"
    if replay["status"] != trial["status"]:
        return "invalid-control"
    return {"verified": "solved-control", "incorrect-output": "unsolved-control"}.get(replay["status"], "invalid-control")


def _execute(row):
    suite, case = _cases()[row["case"]]
    _admit(row["snapshot"], case["inputs"])
    return eval_trial.trial(suite, case, row["worker_arm"], row["seed"], row["block"], row["budget"]["timeout_seconds"])


def _peak(rows):
    events = []
    for row in rows:
        start, end = row["observations"]["controller_window_ns"]
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            raise Error("Invalid fixture controller overlap window")
        events.extend(((start, 1), (end, -1)))
    active = peak = 0
    for _, change in sorted(events):
        active += change
        peak = max(active, peak)
    return peak


def _summary(plan_envelope, rows, limit):
    definition = plan_envelope["plan"]
    names = definition["treatments"]
    groups = []
    groups_by_case = (*CASES,) if definition["lane"] == "sequential" else ("cross-case",)
    by_id = {item["id"]: item for item in rows}
    for case in groups_by_case:
        entries = [row for row in definition["rows"] if row["case"] == case or case == "cross-case"]
        for number in sorted({row["block"] for row in entries}):
            expected = [row for row in entries if row["block"] == number]
            present = [by_id[row["id"]] for row in expected if row["id"] in by_id]
            compatible = len({row["environment_sha256"] for row in present}) <= 1
            state = ("incomplete" if len(present) != len(expected) else
                     "invalid" if not compatible or any(row["disposition"] == "invalid-control" for row in present) else
                     "paired-controls" if definition["lane"] == "sequential" else "separate-concurrency-controls")
            groups.append({"case": case, "block": number, "expected": len(expected), "observed": len(present), "state": state})
    peak = _peak(rows)
    if peak > limit:
        raise Error("Observed worker overlap exceeds the approved calibration lane")
    return {
        "schema": SCHEMA, "plan_sha256": plan_envelope["sha256"], "lane": definition["lane"],
        "evidence_class": MEASUREMENT, "records": rows, "blocks": groups, "n_trials": len(rows),
        "n_expected": len(definition["rows"]), "n_complete_blocks": sum(
            row["state"] in {"paired-controls", "separate-concurrency-controls"} for row in groups
        ),
        "by_treatment": {name: dict(Counter(row["disposition"] for row in rows if row["arm"] == name)) for name in names},
        "worker_parallel_limit": limit, "observed_peak_fixture_workers": peak,
        "duplicate_policy": "same scratch cohort cannot rerun; separate cohorts are not pooled",
        "efficacy": "not-measured", "winner": None,
        "native_runs": 0, "extensions_invoked": None, "billing": None,
    }


def _public(row, trial, replay, timing):
    metrics = trial["metrics"]
    return {
        "id": row["id"], "case": row["case"], "seed": row["seed"], "block": row["block"],
        "position": row["position"], "arm": row["arm"], "disposition": _row_status(row, trial, replay),
        "evidence_class": MEASUREMENT, "source": "trusted-fixed-fixture",
        "environment_sha256": manifest.fingerprint(trial["environment"]),
        "budget_sha256": manifest.fingerprint(row["budget"]),
        "snapshot_sha256": manifest.fingerprint(row["snapshot"]),
        "verification": replay["status"], "output_sha256": trial["artifacts"].get("output.json", {}).get("sha256"),
        "observations": {
            "controller_window_ns": timing,
            "fixture_runner_commands": metrics["observed_runner_commands"], "fixture_git_commands": metrics["git_setup_commands"],
            "fixture_ms": metrics["duration_ms"], "fixture_retries": metrics["retries"],
            "fixture_handoffs": metrics["specialist_handoffs"], "fixture_rework": 0, "fixture_recovery": 0,
            "model_calls": metrics["model_calls"], "provider_reported_tokens": None, "agent_tool_calls": None,
            "native_metrics_coverage": "unavailable",
        },
    }


def _seal(root, store, plan_hash, report_sha):
    with store.path.open("rb") as handle:
        ledger = hashlib.file_digest(handle, "sha256").hexdigest()
    seal = {"mode": MEASUREMENT, "plan_sha256": plan_hash, "report_sha256": report_sha, "ledger_sha256": ledger}
    return _write(root / "SEAL.json", seal)


def run(directory, payload, approved):
    envelope = _read_plan(payload, approved)
    definition = envelope["plan"]
    root = _directory(directory, create=True)
    _write(root / "PLAN.json", envelope)
    store = Store(root, create=True)
    with store.transaction() as conn:
        put(conn, RUN, "cohort", {"state": "reserved", "plan": envelope["sha256"], "mode": MEASUREMENT})
    public = []
    workers = 1 if definition["lane"] == "sequential" else 2
    started = time.perf_counter_ns()

    def work(entry):
        begin = time.perf_counter_ns() - started
        trial, files = _execute(entry)
        finish = time.perf_counter_ns() - started
        return trial, files, [begin, finish]

    for start in range(0, len(definition["rows"]), workers):
        group = definition["rows"][start:start + workers]
        with store.transaction() as conn:
            for row in group:
                put(conn, ROW, row["id"], {"state": "reserved", "plan": envelope["sha256"], "entry": row})
        if workers == 1:
            outcomes = [work(group[0])]
        else:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                outcomes = list(executor.map(work, group))
        for row, (trial, files, timing) in zip(group, outcomes, strict=True):
            with store.transaction() as conn:
                eval_results.record(conn, row["id"], eval_results.batch([(trial, files)]), [(trial, files)])
                replay = eval_results.verify_trial(conn, row["id"], trial)
                public_row = _public(row, trial, replay, timing)
                put(conn, ROW, row["id"], {"state": "settled", "plan": envelope["sha256"],
                                          "entry": row, "timing": timing}, replace=True)
            public.append(public_row)
    summary = _summary(envelope, public, workers)
    with store.transaction() as conn:
        put(conn, RUN, "cohort", {"state": "sealed", "plan": envelope["sha256"], "mode": MEASUREMENT}, replace=True)
    receipt = _write(root / "REPORT.json", summary)
    return summary | {"seal_sha256": _seal(root, store, envelope["sha256"], receipt)}


def _checked_batch(conn, entry, suite, case):
    batch = _record(conn, eval_results.BATCH, entry["id"])
    manifest.fields(batch, BATCH_FIELDS, "calibration evaluation batch header")
    trials = batch["trials"]
    if (batch["id"] != entry["id"] or type(batch["schema"]) is not int or batch["schema"] != manifest.SCHEMA
            or not isinstance(trials, list) or len(trials) != 1):
        raise Error("Each registered calibration batch must contain exactly one matching evaluation trial")
    try:
        timestamp = datetime.fromisoformat(batch["at"])
    except (TypeError, ValueError):
        raise Error("Invalid calibration batch timestamp") from None
    if timestamp.tzinfo is None:
        raise Error("Calibration batch timestamp has no time basis")
    trial = manifest.fields(trials[0], TRIAL_FIELDS, "calibration evaluation trial")
    status = trial["status"]
    counts = batch["counts"]
    if (status not in ("verified", "incorrect-output") or not isinstance(counts, dict) or set(counts) != {status}
            or type(counts[status]) is not int or counts[status] != 1
            or type(batch["passed"]) is not bool or batch["passed"] != (status == "verified")):
        raise Error("Calibration batch counters, pass flag or trial provenance do not match its sole registered row")
    stable_values = {
        "case": entry["case"], "suite": suite["id"], "suite_version": suite["version"], "case_version": case["version"],
        "level": case["level"], "domain": case["domain"], "seed": entry["seed"], "attempt": entry["block"],
        "arm": entry["worker_arm"], "evidence_class": manifest.LEVEL_NAMES[case["level"]],
        "fixture_visibility": case["visibility"], "verification_method": "package-owned independent oracle",
        "reference_hashes": entry["snapshot"]["reference_hashes"],
        "limits": {"timeout_seconds": entry["budget"]["timeout_seconds"],
                   "artifact_bytes": entry["budget"]["max_artifact_bytes"]},
        "reproduce": ["aek", "eval", "run", "--suite", suite["id"], "--case", case["id"], "--arm",
                      entry["worker_arm"], "--seed", str(entry["seed"]), "--timeout",
                      str(entry["budget"]["timeout_seconds"])],
    }
    if any(type(trial[key]) is not type(value) or trial[key] != value for key, value in stable_values.items()):
        raise Error("Nested calibration trial differs from the exact preregistered identity, provenance, or budget")
    metrics = manifest.fields(trial["metrics"], METRIC_FIELDS, "calibration metrics row")
    environment = manifest.fields(trial["environment"], {
        "os", "kind", "release", "machine", "python", "implementation", "host",
        "dependencies", "agent_version", "model", "gpu",
    }, "calibration environment fingerprint")
    manifest.fields(environment["dependencies"], {"python", "git"}, "calibration runtime dependencies")
    if (any(environment[key] is not None for key in ("agent_version", "model", "gpu"))
            or any(type(metrics[key]) is not int or metrics[key] != 0
                   for key in ("model_calls", "external_requests", "live_notion_writes",
                               "retries", "specialist_handoffs"))
            or any(metrics[key] is not None for key in ("provider_reported_tokens", "tool_calls"))):
        raise Error("Nested trial contains non-fixture execution or misrepresents unknown observations")
    return trial


def verify(directory, approved):
    root = _directory(directory, create=False)
    seal, external = _read(root, "SEAL.json")
    if not isinstance(seal, dict) or external != approved or seal.get("mode") != MEASUREMENT:
        raise Error("Exact sealed cohort receipt is required; native and historical cohorts are not accepted here")
    envelope, _ = _read(root, "PLAN.json")
    report, report_hash = _read(root, "REPORT.json")
    if report_hash != seal.get("report_sha256"):
        raise Error("Calibration report differs from the immutable seal")
    envelope = _read_plan(envelope, seal.get("plan_sha256"))
    store = Store(root)
    with store.path.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != seal.get("ledger_sha256"):
            raise Error("Calibration ledger differs from the immutable seal")
    definition = envelope["plan"]
    rows = []
    artifact_keys = set()
    cases = _cases()
    with store.transaction(write=False) as conn:
        conn.execute("PRAGMA query_only=ON")
        kinds = {kind for (kind,) in conn.execute("SELECT DISTINCT kind FROM records")}
        if kinds != {RUN, ROW, eval_results.BATCH, eval_results.ARTIFACT}:
            raise Error("Calibration ledger contains unrelated or missing record kinds")
        if ({item for (item,) in conn.execute("SELECT id FROM records WHERE kind=?", (RUN,))} != {"cohort"}
                or _record(conn, RUN, "cohort") != {"state": "sealed", "plan": envelope["sha256"], "mode": MEASUREMENT}):
            raise Error("Calibration cohort is not the sealed synthetic run")
        registered = {row["id"] for row in definition["rows"]}
        if len(registered) != len(definition["rows"]):
            raise Error("Calibration registry has duplicate planned evaluation row IDs")
        for kind in (ROW, eval_results.BATCH):
            seen = {key for (key,) in conn.execute("SELECT id FROM records WHERE kind=?", (kind,))}
            if seen != registered:
                raise Error("Calibration ledger contains a duplicate or unregistered trial, or a planned trial is missing")
        for entry in definition["rows"]:
            stored = _record(conn, ROW, entry["id"])
            if ({key: value for key, value in stored.items() if key != "timing"}
                    != {"state": "settled", "plan": envelope["sha256"], "entry": entry}):
                raise Error("Calibration row does not match exact pre-registered identity")
            suite, case = cases[entry["case"]]
            trial = _checked_batch(conn, entry, suite, case)
            timing = stored.get("timing")
            if not isinstance(timing, list) or len(timing) != 2:
                raise Error("Missing fixture controller timing window")
            replay = eval_results.verify_trial(conn, entry["id"], trial)
            recorded_checks = {"criteria": replay.get("criteria"), "numerical_mismatches": replay.get("numerical_mismatches")}
            if trial["verification"] != recorded_checks:
                raise Error("Recorded trial criteria differ from independent replay")
            rows.append(_public(entry, trial, replay, timing))
            artifact_keys.update(f"{entry['id']}/{item['sha256']}" for item in trial["artifacts"].values())
        sealed_keys = {key for (key,) in conn.execute("SELECT id FROM records WHERE kind=?", (eval_results.ARTIFACT,))}
    computed = _summary(envelope, rows, 1 if definition["lane"] == "sequential" else 2)
    if report != computed or any(group["state"] in {"invalid", "incomplete"} for group in computed["blocks"]):
        raise Error("Calibration report and independent replay are incompatible or incomplete")
    if sealed_keys != artifact_keys:
        raise Error("Calibration ledger contains unexpected or missing grading artifacts")
    return {
        "verified": True, "audit_only": True, "arms_reexecuted": 0, "seal_sha256": external,
        "n_trials": len(rows), "evidence_class": MEASUREMENT, "winner": None, "efficacy": "not-measured",
    }


def _deterministic(first, second):
    fields = ("case_digest", "seed", "initial_commit", "final_commit", "reference_hashes", "status")
    return (all(first[key] == second[key] for key in fields)
            and first["artifacts"].get("output.json") == second["artifacts"].get("output.json")
            and bool(first["artifacts"].get("output.json")))


def _leak_control(row, case):
    with tempfile.TemporaryDirectory(prefix="aek-calibration-surface-") as scratch:
        surface = Path(scratch)
        (surface / "input.json").write_bytes(manifest.raw(manifest.fixture(case, row["seed"])))
        (surface / "solution.py").write_bytes(eval_tasks.sources(case["id"])[0].encode())
        _admit(row["snapshot"], [path.name for path in surface.iterdir()])
        (surface / "reviewed-gold.json").write_text('{"synthetic":"leak sentinel; not oracle output"}')
        try:
            _admit(row["snapshot"], [path.name for path in surface.iterdir()])
        except Error:
            return True
    return False


def faults(directory):
    root = _directory(directory, create=True)
    store = Store(root, create=True)
    envelope = plan("sequential")
    row = envelope["plan"]["rows"][0]
    fixed, fixed_files = _execute(row)
    suite, case = _cases()[row["case"]]
    bad, bad_files = eval_trial.trial(suite, case, "baseline", row["seed"], row["block"], POLICY["timeout_seconds"])
    controls = {}
    with store.transaction() as conn:
        for key, trial, files in (("fixed-control", fixed, fixed_files), ("bad-control", bad, bad_files)):
            eval_results.record(conn, key, eval_results.batch([(trial, files)]), [(trial, files)])
        replay = eval_results.verify_trial(conn, "fixed-control", fixed)
        correct = _row_status(row, fixed, replay)
        bad_replay = eval_results.verify_trial(conn, "bad-control", bad)
        controls["known-correct"] = correct == "solved-control"
        controls["known-bad"] = _row_status(row | {"worker_arm": "baseline"}, bad, bad_replay) == "unsolved-control"
        controls["false-success"] = eval_results.verify_trial(
            conn, "bad-control", bad | {"status": "verified"},
        )["status"] == "incorrect-output"
        controls["modified-grader"] = eval_results.verify_trial(
            conn, "fixed-control", fixed | {"reference_hashes": fixed["reference_hashes"] | {"eval_oracles.py": "f" * 64}},
        )["status"] == "inconclusive"
        controls["modified-git-integrity"] = eval_results.verify_trial(
            conn, "fixed-control", fixed | {"initial_commit": "0" * 40},
        )["status"] == "artifact-mismatch"
        controls["recorded-output-tamper"] = eval_results.verify_trial(
            conn, "fixed-control", fixed | {"artifacts": fixed["artifacts"] | {
                "output.json": fixed["artifacts"]["output.json"] | {"sha256": "f" * 64},
            }},
        )["status"] == "missing-artifact"
        second, repeated = _execute(row)
        variant_hash = hashlib.sha256(repeated["output.json"] + b"\n").hexdigest()
        variation = second | {"artifacts": second["artifacts"] | {
            "output.json": second["artifacts"]["output.json"] | {"sha256": variant_hash},
        }}
        controls["determinism-and-injected-variation"] = _deterministic(fixed, second) and not _deterministic(fixed, variation)
        controls["missing-native-usage"] = _public(row, fixed, replay, [0, 1])["observations"][
            "provider_reported_tokens"
        ] is None and fixed["metrics"]["model_calls"] == 0
        controls["mismatched-budget"] = _row_status(
            row, fixed | {"limits": fixed["limits"] | {"timeout_seconds": POLICY["timeout_seconds"] + 1}}, replay,
        ) == "invalid-control"
        controls["native-history-mixing"] = _row_status(
            row | {"evidence_class": "native"}, fixed, replay,
        ) == "invalid-control"
        controls["incomplete-pair"] = _summary(envelope, [_public(row, fixed, replay, [0, 1])], 1)["blocks"][0]["state"] == "incomplete"
        controls["leaked-gold-surface"] = _leak_control(row, case)
        try:
            eval_results.record(conn, "fixed-control", eval_results.batch([(fixed, fixed_files)]), [(fixed, fixed_files)])
        except Error:
            controls["repeated-score"] = True
    report = {
        "evidence_class": MEASUREMENT, "mode": "fault-calibration-only", "controls": controls,
        "n_controls": len(controls), "all_passed": len(controls) == 13 and all(controls.values()),
        "winner": None, "native_runs": 0, "efficacy": "not-measured",
    }
    _write(root / "FAULTS.json", report)
    return report
