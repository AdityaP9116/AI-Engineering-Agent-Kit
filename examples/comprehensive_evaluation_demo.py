"""Run and export a disposable offline evaluation and representative comparisons."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from time import perf_counter


def call(root, *argv, expected_code=0):
    command = [sys.executable, "-m", "aek", "--root", str(root), *argv]
    started = perf_counter()
    response = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8", check=False, timeout=280)
    if response.returncode != expected_code:
        raise RuntimeError(response.stderr or response.stdout[-3000:])
    return json.loads(response.stdout), round((perf_counter() - started) * 1000, 3)


def evaluate(root):
    root.mkdir(parents=True, exist_ok=False)
    call(root, "init", "--no-central", "--id", "benchmark-demo", "--provider", "codex")
    baseline, legacy_ms = call(root, "eval", "run")
    database = root / ".aek/local/state.sqlite3"
    before = database.stat().st_size
    full, full_ms = call(root, "eval", "run", "--suite", "all", "--record", "all-fixed")
    faults, fault_ms = call(root, "eval", "sensitivity")
    assert baseline["passed"] and full["passed"] and faults["passed"]
    assert all(row["metrics"]["model_calls"] == row["metrics"]["live_notion_writes"] ==
               row["metrics"]["external_requests"] == 0 for row in full["trials"])
    report, _ = call(root, "eval", "report", "all-fixed")
    reviewed, _ = call(root, "eval", "verify", "all-fixed")
    assert reviewed["passed"]
    (root / "evaluation-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    stored = database.stat().st_size - before
    scoped = ("eval", "run", "--suite", "all")
    selection = tuple(item for case in ("window-index", "context-dedup", "memory-retention",
                                        "joint-routing", "citation-integrity") for item in ("--case", case))
    prior, _ = call(root, *scoped, *selection, "--arm", "baseline", "--record", "baseline-arm", expected_code=1)
    improved, _ = call(root, *scoped, *selection, "--record", "verified-arm")
    pair, _ = call(root, "eval", "compare", "baseline-arm", "verified-arm")
    assert len(pair["pairs"]) == 5 and all(row["correctness_delta"] == 1 for row in pair["pairs"])
    fixture = next(row for row in full["trials"] if row["case"] == "window-index")
    executable, *replay = fixture["reproduce"]
    assert executable == "aek"
    repeated, _ = call(root, *replay, "--record", "repeated")
    again = repeated["trials"][0]
    assert fixture["initial_commit"] == again["initial_commit"] and fixture["artifacts"] == again["artifacts"]
    sha = fixture["artifacts"]["solution.patch"]["sha256"]
    patch, _ = call(root, "eval", "report", "all-fixed", "--artifact", sha)
    assert "+++ b/solution.py" in patch["contents"]
    context = [[row["metrics"][name] for name in ("context_bytes", "context_tokens_estimate")]
               for trial in (prior, improved) for row in trial["trials"] if row["case"] == "context-dedup"]
    return {
        "legacy_scenarios": len(baseline["scenarios"]), "case_counts": report["by_domain"],
        "correct_trials": len(reviewed["trials"]), "hashes_verified": sum(row["hashes_verified"] for row in reviewed["trials"]),
        "faults_detected": [faults["detected"], faults["faults"]],
        "controlled_faults": [row["case"] for row in faults["trials"]],
        "paired_correctness_delta": {row["case"]: row["correctness_delta"] for row in pair["pairs"]},
        "recorded_database_growth": stored, "report_bytes": (root / "evaluation-report.json").stat().st_size,
        "context_baseline_and_verified": context, "observed_runner_commands": sum(
            row["metrics"]["observed_runner_commands"] for row in full["trials"]),
        "wall_ms": {"legacy_cli": legacy_ms, "comprehensive_cli": full_ms, "sensitivity_cli": fault_ms},
        "source_patch_sha256": sha, "software_initial_commit": fixture["initial_commit"],
        "same_replay_artifacts": True, "external_requests": 0, "provider_reported_tokens": None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="A new disposable directory")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.directory.absolute()), indent=2))
