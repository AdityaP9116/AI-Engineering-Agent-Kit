import hashlib
import io
import json
import shutil
from collections import Counter
from pathlib import Path

import pytest

from aek import cli, eval_results
from aek import eval_calibration as calibration
from aek.core import Error, Store, put, required


def content_id(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    return {file.relative_to(root).as_posix(): content_id(file) for file in root.rglob("*") if file.is_file()}


@pytest.fixture(scope="module")
def sequential(tmp_path_factory):
    base = tmp_path_factory.mktemp("calibration")
    directory = base / "sequential"
    pinned = calibration.plan("sequential")
    return directory, pinned, calibration.run(directory, pinned, pinned["sha256"])


def test_balanced_counterbalanced_registration():
    declared = calibration.plan("sequential")
    assert calibration.plan("sequential") == declared
    plan = declared["plan"]
    assert len(plan["rows"]) == 36 and len({row["id"] for row in plan["rows"]}) == 36
    for task in calibration.CASES:
        rows = [row for row in plan["rows"] if row["case"] == task]
        position = Counter((row["arm"], row["position"]) for row in rows)
        assert len(position) == 9 and set(position.values()) == {2}
        for block in range(1, 7):
            match = [row for row in rows if row["block"] == block]
            assert len({row["seed"] for row in match}) == 1
            assert all(row["snapshot"] == match[0]["snapshot"] and row["budget"] == calibration.POLICY for row in match)
    assert plan["treatments"]["common-sequential"]["extensions"] == ["superpowers", "openspec"]
    assert plan["treatments"]["aek-sequential"]["extensions"] == ["superpowers", "openspec"]
    assert not plan["extensions_observed"] and plan["winner"] is None


def test_cli_control_evidence_verify_is_read_only_and_never_reruns(sequential, capsys, monkeypatch):
    directory, pinned, summary = sequential
    assert summary["n_trials"] == summary["n_expected"] == 36
    assert summary["n_complete_blocks"] == 12 and summary["observed_peak_fixture_workers"] == 1
    assert set(summary["records"][0]["observations"]) >= {
        "fixture_git_commands", "fixture_recovery", "fixture_rework", "provider_reported_tokens", "agent_tool_calls",
    }
    assert all(row["disposition"] == "solved-control" and row["observations"]["model_calls"] == 0
               and row["observations"]["provider_reported_tokens"] is None for row in summary["records"])
    assert summary["winner"] is summary["extensions_invoked"] is summary["billing"] is None
    before = inventory(directory)
    def unexpected(_):
        pytest.fail("Read-only verify must not execute an arm")
    monkeypatch.setattr(calibration, "_execute", unexpected)
    args = ["eval", "calibration", "verify", str(directory), "--sha256", summary["seal_sha256"]]
    assert cli.main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["verified"] and result["audit_only"] and result["arms_reexecuted"] == 0
    assert inventory(directory) == before
    with pytest.raises(Error, match="cannot be overwritten"):
        calibration.run(directory, pinned, pinned["sha256"])
    assert inventory(directory) == before


@pytest.mark.parametrize("changed", ["unequal-budget", "gold", "network", "native", "duplicate"])
def test_recomputed_plan_digest_cannot_authorize_unregistered_variant(tmp_path, changed, capsys, monkeypatch):
    pinned = calibration.plan("sequential")
    plan = pinned["plan"]
    first = plan["rows"][0]
    if changed == "unequal-budget":
        first["budget"] = first["budget"] | {"timeout_seconds": 13}
    elif changed == "gold":
        first["snapshot"]["public_files"].append("reviewed-gold.json")
    elif changed == "network":
        first["budget"] = first["budget"] | {"network_requests": 1, "command": "unsupported"}
    elif changed == "native":
        first["evidence_class"] = "native"
    else:
        plan["rows"][1] = first
    pinned["sha256"] = calibration.manifest.fingerprint(plan)
    packet = json.dumps(pinned).encode()
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(packet)))
    directory = tmp_path / "rehashed"
    args = ["eval", "calibration", "run", str(directory), "--sha256", pinned["sha256"], "--data", "-"]
    assert cli.main(args) == 2
    assert "locked declaration" in capsys.readouterr().err
    assert not directory.exists()


def _recompute_outer_seal(directory):
    target = directory / "SEAL.json"
    data = json.loads(target.read_text())
    data["report_sha256"] = content_id(directory / "REPORT.json")
    data["ledger_sha256"] = content_id(Store(directory).path)
    target.write_bytes(calibration.manifest.raw(data) + b"\n")
    return content_id(target)


def test_falsified_output_cannot_pass_independent_grade_with_recomputed_seal(sequential, tmp_path):
    original, _, summary = sequential
    forged = shutil.copytree(original, tmp_path / "forged")
    database = Store(forged)
    with database.transaction() as conn:
        batch = required(conn, eval_results.BATCH, "r-01")
        artifact = b'{"answers":[]}'
        artifact_sha = eval_results.store_artifact(conn, "r-01", artifact)
        batch["trials"][0]["artifacts"]["output.json"] = {"sha256": artifact_sha, "bytes": len(artifact)}
        put(conn, eval_results.BATCH, "r-01", batch, replace=True)
    report = json.loads((forged / "REPORT.json").read_text())
    report["records"][0]["output_sha256"] = artifact_sha
    (forged / "REPORT.json").write_bytes(calibration.manifest.raw(report) + b"\n")
    forged_seal = _recompute_outer_seal(forged)
    assert forged_seal != summary["seal_sha256"]
    with pytest.raises(Error, match="independent replay"):
        calibration.verify(forged, forged_seal)


def test_dropped_trial_and_modified_report_cannot_be_audited_as_complete(sequential, tmp_path):
    original, _, summary = sequential
    truncated = shutil.copytree(original, tmp_path / "truncated")
    report = json.loads((truncated / "REPORT.json").read_text())
    report["records"].pop()
    (truncated / "REPORT.json").write_text(json.dumps(report))
    with pytest.raises(Error, match="immutable seal"):
        calibration.verify(truncated, summary["seal_sha256"])
    forged_seal = _recompute_outer_seal(truncated)
    with pytest.raises(Error, match="incompatible or incomplete"):
        calibration.verify(truncated, forged_seal)


def test_concurrency_controls_are_separate_and_measure_overlap(tmp_path):
    expected = calibration.plan("concurrency-control")
    result = calibration.run(tmp_path / "concurrency", expected, expected["sha256"])
    assert result["n_trials"] == 6 and result["n_complete_blocks"] == 3
    assert result["worker_parallel_limit"] == 2 and result["observed_peak_fixture_workers"] == 2
    assert result["winner"] is None and result["efficacy"] == "not-measured"
    assert set(result["by_treatment"]) == {"aek-concurrency-control"}
    assert {block["state"] for block in result["blocks"]} == {"separate-concurrency-controls"}
    assert not set(calibration.ARMS).intersection(result["by_treatment"])


def test_detects_curated_faults_and_retains_only_synthetic_controls(tmp_path):
    scratch = tmp_path / "faults"
    result = calibration.faults(scratch)
    assert result["n_controls"] == 13 and result["all_passed"] and all(result["controls"].values())
    assert result["winner"] is None and result["native_runs"] == 0
    assert [item.name for item in scratch.iterdir() if item.is_file()] == ["FAULTS.json"]
    with pytest.raises(Error, match="cannot be overwritten"):
        calibration.faults(scratch)


def test_calibration_refuses_project_tree_and_non_temp_destination(tmp_path):
    (tmp_path / ".git").mkdir()
    with pytest.raises(Error, match="inside a project"):
        calibration.faults(tmp_path / "would-write")
    assert not (tmp_path / "would-write").exists()
    with pytest.raises(Error, match="below the host temp"):
        calibration.faults(Path("relative-report"))


def test_extra_trial_cannot_hide_in_rehashed_ledger(sequential, tmp_path):
    original, _, _ = sequential
    forged = shutil.copytree(original, tmp_path / "extra")
    with Store(forged).transaction() as conn:
        extra = required(conn, calibration.ROW, "r-01")
        put(conn, calibration.ROW, "r-unregistered", extra)
    with pytest.raises(Error, match="unregistered trial"):
        calibration.verify(forged, _recompute_outer_seal(forged))


@pytest.mark.parametrize("variant", ["duplicate", "missing", "id", "counts", "passed", "budget", "origin", "usage"])
def test_forged_nested_trial_and_header_rejected_even_with_rehashed_outer_seal(sequential, tmp_path, variant):
    original, _, _ = sequential
    forged = shutil.copytree(original, tmp_path / "nested")
    with Store(forged).transaction() as conn:
        batch = required(conn, eval_results.BATCH, "r-01")
        trial = batch["trials"][0]
        if variant == "duplicate":
            batch["trials"].append(trial)
            batch["counts"][trial["status"]] = 2
        elif variant == "missing":
            batch["trials"] = []
            batch["counts"] = {}
        elif variant == "id":
            batch["id"] = "foreign-batch"
        elif variant == "counts":
            batch["counts"] = {"verified": 2}
        elif variant == "passed":
            batch["passed"] = False
        elif variant == "budget":
            trial["limits"]["timeout_seconds"] += 1
        elif variant == "origin":
            trial["evidence_class"] = "native-reported"
        elif variant == "usage":
            trial["metrics"]["provider_reported_tokens"] = 0
        put(conn, eval_results.BATCH, "r-01", batch, replace=True)
    match = {
        "duplicate": "exactly one", "missing": "exactly one", "id": "exactly one",
        "counts": "counters", "passed": "counters", "budget": "preregistered",
        "origin": "preregistered", "usage": "misrepresents unknown",
    }
    with pytest.raises(Error, match=match[variant]):
        calibration.verify(forged, _recompute_outer_seal(forged))


@pytest.mark.parametrize("kind, identity", [
    ("unregistered-audit-fixture", "extra"), (calibration.RUN, "another-cohort"),
])
def test_unregistered_kind_and_extra_cohort_are_refused(sequential, tmp_path, kind, identity):
    original, _, _ = sequential
    forged = shutil.copytree(original, tmp_path / "kind")
    with Store(forged).transaction() as conn:
        put(conn, kind, identity, {"synthetic": True})
    with pytest.raises(Error, match="unrelated or missing|not the sealed synthetic run"):
        calibration.verify(forged, _recompute_outer_seal(forged))
