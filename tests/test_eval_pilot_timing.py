import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from aek import eval_pilot_timing as timing
from aek.core import Error

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "phase11-timing-sample.json"


def _sample():
    return json.loads(SAMPLE.read_bytes())


def test_replay_publishes_elapsed_union_attribution_and_independent_verification():
    payload = SAMPLE.read_bytes()
    report = timing.replay(payload)
    assert report["input_sha256"] == hashlib.sha256(payload).hexdigest()
    assert report["evidence"] == "synthetic"
    phase = report["phases"]["agent-turn"]
    assert phase["spans"]["tool"]["measured"] == {
        "observed": 2, "incomplete": 0, "elapsed_union_ns": 230_000_000,
        "elapsed_sum_ns": 250_000_000,
    }
    assert phase["spans"]["planning"]["estimated"]["elapsed_union_ns"] == 160_000_000
    assert phase["spans"]["transport"]["measured"]["elapsed_union_ns"] is None
    assert phase["spans"]["transport"]["measured"]["incomplete"] == 1
    assert phase["unattributed_ns"] == 210_000_000
    assert report["phases"]["grading"]["unattributed_ns"] == 10_000
    assert report["phases"]["grading"]["elapsed_ns"] == 40_000
    assert report["phases"]["worktree-inspection"] is None


def test_usage_retries_resources_and_duplicate_ranges():
    report = timing.summarize_timing(_sample())
    assert report["tokens"]["uncached_input"] == 200
    assert report["tokens"]["reported"]["total"] == 850
    assert report["retries"]["retry_fraction"] == 0.25
    assert report["retries"]["native_retry_notices"] == 2
    assert report["resources"]["read_bytes"] is None
    assert report["resources"]["cpu_ns"] == 275_000_000
    assert report["retrievals"]["source"] == {
        "observed": 3, "exact_repeats": 1, "overlapping": 2,
        "ranged_units": 120, "duplicate_units": 60,
    }


def test_missing_data_cannot_be_interpreted_as_zero():
    record = _sample()
    record.update(spans=None, resources=None, retrievals=None, tokens=None, retries=None)
    report = timing.summarize_timing(record)
    assert report["phases"]["agent-turn"]["unattributed_ns"] is None
    assert all(report[key] is None for key in ("tokens", "resources", "retrievals", "retries"))
    record["tokens"] = {
        "input": 800, "cached_input": None, "output": 50, "reasoning_output": None, "total": 850,
    }
    record["retries"] = {
        "attempts": None, "retries": None, "native_retry_notices": 5, "transport_reconnects": None,
    }
    assert timing.summarize_timing(record)["tokens"]["uncached_input"] is None
    assert timing.summarize_timing(record)["retries"]["retry_fraction"] is None


def test_new_retrieval_identity_or_kind_never_inherits_history():
    record = _sample()
    reading = record["retrievals"][0]
    record["retrievals"] = [
        reading, {**reading, "identity_sha256": "b" * 64}, {**reading, "kind": "documentation"},
        {**reading, "kind": "index", "start": None, "end": None},
        {**reading, "kind": "index", "start": None, "end": None},
    ]
    report = timing.summarize_timing(record)["retrievals"]
    assert report["source"]["duplicate_units"] == report["documentation"]["duplicate_units"] == 0
    assert report["index"]["exact_repeats"] == 1
    assert report["index"]["ranged_units"] == 0


def test_recorder_uses_monotonic_clock_and_records_exception_boundary(monkeypatch):
    ticks = iter([10, 20, 30, 40])
    monkeypatch.setattr(timing.time, "monotonic_ns", lambda: next(ticks))
    phase, operation = {}, {}
    with timing.record_interval(phase), pytest.raises(RuntimeError), timing.record_interval(operation):
        assert phase == {"start_ns": 10, "end_ns": None}
        raise RuntimeError("fixture fault")
    # The recorder must observe both ends even if the operation fails.
    assert operation == {"start_ns": 20, "end_ns": 30}
    assert phase["end_ns"] == 40


def test_model_free_pipe_measures_transport_and_process_cpu():
    receipt = _sample()
    phase = {}
    transport = {"phase": "agent-turn", "kind": "transport", "basis": "measured"}
    start_cpu = time.process_time_ns()
    with timing.record_interval(phase), timing.record_interval(transport):
        completed = subprocess.run(
            [sys.executable, "-I", "-c", "import sys; sys.stdout.write(sys.stdin.read())"],
            input="synthetic measurement fixture", capture_output=True, text=True,
            timeout=10, check=True,
        )
    assert completed.stdout == "synthetic measurement fixture"
    receipt.update(phases={"agent-turn": phase}, spans=[transport], tokens=None, retries=None)
    receipt["resources"].update(scope="isolated-process", cpu_ns=time.process_time_ns() - start_cpu)
    receipt["resources"].update(peak_memory_bytes=None, scratch_peak_bytes=None)
    result = timing.summarize_timing(receipt)
    enclosing = result["phases"]["agent-turn"]
    measured = enclosing["spans"]["transport"]["measured"]["elapsed_union_ns"]
    assert 0 <= measured <= enclosing["elapsed_ns"]
    assert enclosing["elapsed_ns"] == measured + enclosing["unattributed_ns"]
    assert result["resources"]["cpu_ns"] >= 0


@pytest.mark.parametrize(
    ("key", "replacement", "message"),
    [
        ("schema", True, "receipt"),
        ("phases", {"startup": {"start_ns": 1, "end_ns": 0}}, "interval"),
        ("spans", [{"phase": "grading", "kind": "tool", "basis": "measured",
                    "start_ns": 10_000, "end_ns": 12_000}], "outside the native"),
        ("spans", [{"phase": "grading", "kind": "subprocess", "basis": "measured",
                    "start_ns": 10_000, "end_ns": 51_000}], "outside its phase"),
        ("tokens", {
            "input": 1, "cached_input": 2, "output": None, "reasoning_output": None, "total": None,
        }, "exceeds"),
        ("retries", {
            "attempts": 1, "retries": 2, "native_retry_notices": 2, "transport_reconnects": 0,
        }, "exceeds"),
        ("resources", {"cpu_ns": 1}, "observation scope"),
        ("retrievals", [{"kind": "documentation", "identity_sha256": "a" * 64,
                         "start": 0, "end": 0}], "nonempty"),
    ],
)
def test_replay_rejects_unusable_instrumentation(key, replacement, message):
    record = _sample()
    record[key] = replacement
    with pytest.raises(Error, match=message):
        timing.summarize_timing(record)


def test_parser_limits_and_cli():
    with pytest.raises(Error, match="Duplicate"):
        timing.replay(b'{"schema": 1, "schema": 1}')
    with pytest.raises(Error, match="byte limit"):
        timing.replay(b" " * 262_145)
    process = subprocess.run(
        [sys.executable, "-m", "aek.eval_pilot_timing", str(SAMPLE)],
        check=True, capture_output=True, timeout=10,
    )
    assert json.loads(process.stdout) == timing.replay(SAMPLE.read_bytes())
