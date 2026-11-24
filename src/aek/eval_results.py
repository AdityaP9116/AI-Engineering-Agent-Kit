"""Private trial recording, independent re-verification and matched comparisons."""

import base64
import json
from collections import Counter
from statistics import median

from aek import eval_manifest as manifest
from aek import eval_oracles, eval_tasks, eval_trial
from aek.core import Error, get, identifier, now, put, required
from aek.intelligence_source import digest as hash_bytes

BATCH = "evaluation-batch"
ARTIFACT = "evaluation-artifact"
MAX_TRIALS = 48
MAX_BATCH_BYTES = 524_288


def run(cases, *, arm, seed, repeats, timeout):
    manifest.integer(seed, 0, 2**32 - 1, "Seed")
    manifest.integer(repeats, 1, 8, "Repeat count")
    if len(cases) * repeats > MAX_TRIALS:
        raise Error("Select at most 48 trials per run")
    if arm is not None and any(arm not in case["arms"] for _, case in cases):
        raise Error("The selected arm must exist for every selected case")
    if timeout is not None:
        manifest.integer(timeout, 1, min(case["timeout"] for _, case in cases), "Timeout seconds")
    return [
        eval_trial.trial(suite, case, arm or case["default_arm"], seed, number, timeout or case["timeout"])
        for suite, case in cases for number in range(1, repeats + 1)
    ]


def batch(trials):
    values = [record for record, _ in trials]
    return {"schema": manifest.SCHEMA, "trials": values,
            "counts": dict(Counter(row["status"] for row in values)), "at": now(),
            "passed": bool(values and all(row["status"] == "verified" for row in values))}


def record(conn, key, row, trials):
    key = identifier(key)
    if get(conn, BATCH, key):
        raise Error("Evaluation ID already exists. Use a new ID for an explicit retry")
    payloads = {hash_bytes(blob): blob for _, evidence in trials for blob in evidence.values()}
    if sum(map(len, payloads.values())) > MAX_BATCH_BYTES:
        raise Error("Evaluation artifacts exceed the batch limit. Select fewer trials")
    for contents in payloads.values():
        store_artifact(conn, key, contents)
    return put(conn, BATCH, key, row | {"id": key})


def store_artifact(conn, key, content):
    if len(content) > manifest.MAX_ARTIFACT:
        raise Error("Artifact exceeds the evaluation byte limit")
    sha = hash_bytes(content)
    artifact_key = f"{key}/{sha}"
    if get(conn, ARTIFACT, artifact_key) is None:
        put(conn, ARTIFACT, artifact_key, {"encoding": "base64", "data": base64.b64encode(content).decode()})
    elif read_artifact(conn, key, sha) != content:
        raise Error("Recorded artifact conflict")
    return sha


def read_artifact(conn, key, sha):
    if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise Error("Use an exact SHA-256 from the evaluation report")
    row = get(conn, ARTIFACT, f"{key}/{sha}")
    if row is None:
        raise eval_trial.TrialFailure("missing-artifact", "Recorded artifact is unavailable")
    try:
        if row.get("encoding") != "base64" or len(row["data"]) > 4 * manifest.MAX_ARTIFACT // 3 + 4:
            raise ValueError
        content = base64.b64decode(row["data"], validate=True)
    except (ValueError, TypeError, KeyError):
        raise eval_trial.TrialFailure("artifact-mismatch", "Recorded artifact encoding is invalid") from None
    if len(content) > manifest.MAX_ARTIFACT or hash_bytes(content) != sha:
        raise eval_trial.TrialFailure("artifact-mismatch", "Artifact bytes differ from the recorded SHA-256")
    return content


def _current(suite, case, trial):
    return (suite["version"] == trial["suite_version"] and case["version"] == trial["case_version"]
            and manifest.fingerprint(case) == trial["case_digest"] and manifest.protocol(case) == trial["reference_hashes"])


def verify_trial(conn, key, trial):
    started = eval_trial.perf_counter_ns()
    result = {field: trial[field] for field in ("case", "suite", "arm", "attempt")}
    try:
        suite, case = manifest.selection(trial["suite"], (trial["case"],))[0]
        if not _current(suite, case, trial):
            raise eval_trial.TrialFailure("inconclusive", "The recorded fixture or reference revision differs")
        expected_names = set(case["inputs"] + case["outputs"])
        if set(trial["artifacts"]) - expected_names:
            raise eval_trial.TrialFailure("artifact-mismatch", "Unexpected artifact outside the case manifest")
        files = {name: read_artifact(conn, key, info["sha256"]) for name, info in trial["artifacts"].items()}
        if any(len(contents) != trial["artifacts"][name]["bytes"] for name, contents in files.items()):
            raise eval_trial.TrialFailure("artifact-mismatch", "An artifact differs from its recorded length")
        data = manifest.fixture(case, trial["seed"])
        if files.get("input.json") != manifest.raw(data):
            raise eval_trial.TrialFailure("artifact-mismatch", "Input differs from the pinned fixture and seed")
        if trial["status"] in {"verified", "incorrect-output"}:
            required_names = {"input.json", "output.json"}
            if case["native"]:
                required_names.update(("solution.py", "executed-solution.py"))
                if trial["arm"] == "fixed":
                    required_names.add("solution.patch")
            if required_names - files.keys():
                raise eval_trial.TrialFailure("missing-artifact", "An executed trial lacks required evidence")
            if case["native"]:
                starter, fixed = eval_tasks.sources(case["id"])
                initial = eval_trial.initial_revision(data, starter)
                selected = fixed if trial["arm"] == "fixed" else starter
                final = eval_trial.revision(data, fixed, parent=initial) if trial["arm"] == "fixed" else initial
                patch = eval_tasks.patch(case["id"], trial["arm"])
                executed = files["executed-solution.py"]
                if (files["solution.py"] != starter.encode() or trial["initial_commit"] != initial
                        or trial["final_commit"] != final or executed != selected.encode()
                        or trial.get("executed_source_sha256") != hash_bytes(executed)
                        or files.get("solution.patch") != (patch.encode() if patch else None)):
                    raise eval_trial.TrialFailure(
                        "artifact-mismatch", "Software starter, patch or executed source differs from its pin",
                    )
            checks, numerical = eval_oracles.independently_verify(case["id"], data, json.loads(files["output.json"]))
            current = "verified" if checks and all(checks.values()) else "incorrect-output"
            return result | {"status": current, "criteria": checks, "numerical_mismatches": numerical,
                             "verification_ms": eval_trial.elapsed(started), "hashes_verified": len(files)}
        return result | {"status": trial["status"], "reason": trial["reason"], "hashes_verified": len(files)}
    except eval_trial.TrialFailure as exc:
        return result | {"status": exc.status, "reason": str(exc), "hashes_verified": None}
    except (Error, ValueError, TypeError, KeyError):
        return result | {"status": "inconclusive", "reason": "Recorded case or evidence cannot be replayed",
                         "hashes_verified": None}


def verify(conn, key):
    key = identifier(key)
    evidence = required(conn, BATCH, key)
    trials = [verify_trial(conn, key, row) for row in evidence["trials"]]
    return {"id": key, "trials": trials, "passed": all(row["status"] == "verified" for row in trials)}


def report(conn, key, artifact=None):
    key = identifier(key)
    row = required(conn, BATCH, key)
    if artifact is None:
        return {"evaluation": row, "by_domain": {
            domain: dict(Counter(trial["status"] for trial in row["trials"] if trial["domain"] == domain))
            for domain in sorted({trial["domain"] for trial in row["trials"]})
        }}
    if not any(info["sha256"] == artifact for trial in row["trials"] for info in trial["artifacts"].values()):
        raise Error("Artifact is outside the selected evaluation")
    content = read_artifact(conn, key, artifact).decode()
    return {"evaluation": key, "sha256": artifact, "contents": content}


def _paired_key(row):
    return row["suite"], row["case"], row["attempt"]


def _mismatch(a, b):
    immutable = ("case_version", "suite_version", "case_digest", "seed", "level", "evidence_class",
                 "reference_hashes", "aek_version", "initial_commit", "environment", "limits", "fixture_visibility")
    reasons = [key for key in immutable if a[key] != b[key]]
    if a["artifacts"]["input.json"] != b["artifacts"]["input.json"]:
        reasons.append("input artifact")
    if a["arm"] == b["arm"]:
        reasons.append("same experimental arm")
    return reasons


def compare(conn, left, right):
    left, right = identifier(left), identifier(right)
    if left == right:
        raise Error("Select two separate evaluation IDs")
    a, b = (required(conn, BATCH, key) for key in (left, right))
    arms = [{_paired_key(row): row for row in batch_["trials"]} for batch_ in (a, b)]
    pairs = []
    for key in sorted(set(arms[0]) | set(arms[1])):
        row = {"suite": key[0], "case": key[1], "attempt": key[2]}
        first, second = [group.get(key) for group in arms]
        if not first or not second:
            pairs.append(row | {"state": "unpaired", "statuses": [item["status"] if item else None
                                                                  for item in (first, second)]})
            continue
        status_a = verify_trial(conn, left, first)["status"]
        status_b = verify_trial(conn, right, second)["status"]
        row["statuses"] = [status_a, status_b]
        reasons = _mismatch(first, second)
        if reasons or {status_a, status_b} - {"verified", "incorrect-output"}:
            pairs.append(row | {"state": "ineligible", "reasons": reasons or ["Verified artifact evidence required"]})
            continue
        both_correct = status_a == status_b == "verified"
        duration = round(second["metrics"]["duration_ms"] - first["metrics"]["duration_ms"], 3) if both_correct else None
        pairs.append(row | {"state": "paired", "arms": [first["arm"], second["arm"]],
                            "correctness_delta": int(status_b == "verified") - int(status_a == "verified"),
                            "duration_ms_delta": duration})
    groups = {}
    for pair in pairs:
        if pair.get("state") == "paired":
            groups.setdefault(pair["case"], []).append(pair)
    by_case = {}
    for key, values in groups.items():
        durations = [item["duration_ms_delta"] for item in values if item["duration_ms_delta"] is not None]
        by_case[key] = {"pairs": len(values), "left_successes": sum(item["statuses"][0] == "verified" for item in values),
                        "right_successes": sum(item["statuses"][1] == "verified" for item in values),
                        "timed_pairs": len(durations), "median_duration_delta_ms": median(durations) if durations else None,
                        "duration_delta_range_ms": [min(durations), max(durations)] if durations else None}
    return {"left": left, "right": right, "pairs": pairs, "by_case": by_case,
            "counts": {"left": a["counts"], "right": b["counts"]},
            "inference": "Descriptive matched fixtures. No significance or productivity claim."}
