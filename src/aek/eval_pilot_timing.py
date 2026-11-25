"""Replay redacted operator timing receipts without launching a client or grader."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from contextlib import contextmanager
from pathlib import Path

from aek.core import Error

_PHASES = ("startup", "agent-turn", "teardown", "worktree-inspection", "grading", "verification")
_KINDS = ("planning", "implementation", "context", "transport", "tool", "subprocess", "build", "test")
_AGENT_KINDS = {"planning", "implementation", "context", "transport", "tool"}
_BASES = ("measured", "estimated")
_TOKEN_FIELDS = ("input", "cached_input", "output", "reasoning_output", "total")
_RETRY_FIELDS = ("attempts", "retries", "native_retry_notices", "transport_reconnects")
_RESOURCE_FIELDS = ("cpu_ns", "peak_memory_bytes", "read_bytes", "write_bytes", "scratch_peak_bytes")
_RETRIEVAL_KINDS = ("source", "index", "skill", "documentation", "verification")
_MAX_BYTES = 262_144
_MAX_EVENTS = 2_048
_MAX_INTEGER = 2**63 - 1


@contextmanager
def record_interval(interval):
    """Stamp a synthetic or operator-owned interval in one clock domain."""
    interval["start_ns"] = time.monotonic_ns()
    interval["end_ns"] = None
    try:
        yield
    finally:
        interval["end_ns"] = time.monotonic_ns()


def _matches_fields(value, fields):
    return isinstance(value, dict) and value.keys() == set(fields)


def _counter(value):
    return type(value) is int and 0 <= value <= _MAX_INTEGER


def _interval(record):
    start, end = record["start_ns"], record["end_ns"]
    if not _counter(start) or (end is not None and (not _counter(end) or end < start)):
        raise Error("Invalid monotonic interval")
    return start, end


def _duration(start, end):
    return None if end is None else end - start


def _coverage(intervals):
    if not intervals:
        return None
    total = 0
    covered_until = 0
    for start, end in sorted(intervals):
        total += max(0, end - max(start, covered_until))
        covered_until = max(covered_until, end)
    return total


def _token_summary(tokens):
    if tokens is None:
        return None
    if not _matches_fields(tokens, _TOKEN_FIELDS) or any(
        value is not None and not _counter(value) for value in tokens.values()
    ):
        raise Error("Invalid reported token counters")
    for part, whole in (("cached_input", "input"), ("reasoning_output", "output")):
        if tokens[part] is not None and tokens[whole] is not None and tokens[part] > tokens[whole]:
            raise Error("Reported token component exceeds its parent counter")
    uncached = None
    if tokens["input"] is not None and tokens["cached_input"] is not None:
        uncached = tokens["input"] - tokens["cached_input"]
    return {"reported": dict(tokens), "uncached_input": uncached}


def _counters(record, fields):
    if not _matches_fields(record, fields) or any(
        record[field] is not None and not _counter(record[field]) for field in fields
    ):
        raise Error("Invalid measurement counters")


def _retry_summary(record):
    if record is None:
        return None
    _counters(record, _RETRY_FIELDS)
    attempts, retries = record["attempts"], record["retries"]
    if attempts is not None and retries is not None and retries > attempts:
        raise Error("Retry count exceeds observed attempts")
    return {**record, "retry_fraction": retries / attempts if attempts and retries is not None else None}


def _resources(record):
    if record is None:
        return None
    if not _matches_fields(record, (*_RESOURCE_FIELDS, "scope")) or record["scope"] not in (
        "isolated-process", "dedicated-cgroup"
    ):
        raise Error("Resource counters require an explicit observation scope")
    _counters({field: record[field] for field in _RESOURCE_FIELDS}, _RESOURCE_FIELDS)
    return dict(record)


def _retrieval_summary(records):
    if records is None:
        return None
    if not isinstance(records, list) or len(records) > _MAX_EVENTS:
        raise Error("Invalid or excessive retrieval observations")
    seen = set()
    coverage = {}
    summary = {}
    for record in records:
        if not _matches_fields(record, ("kind", "identity_sha256", "start", "end")):
            raise Error("Invalid retrieval observation")
        kind, identity = record["kind"], record["identity_sha256"]
        if (kind not in _RETRIEVAL_KINDS or not isinstance(identity, str) or len(identity) != 64
                or any(digit not in "0123456789abcdef" for digit in identity)):
            raise Error("Retrieval needs a supported kind and opaque SHA-256 identity")
        start, end = record["start"], record["end"]
        ranged = start is not None or end is not None
        if ranged and (not _counter(start) or not _counter(end) or start >= end):
            raise Error("Retrieval needs a nonempty half-open range or no range")
        metrics = summary.setdefault(kind, {
            "observed": 0, "exact_repeats": 0, "overlapping": 0, "ranged_units": 0, "duplicate_units": 0,
        })
        metrics["observed"] += 1
        exact = (kind, identity, start, end)
        metrics["exact_repeats"] += exact in seen
        seen.add(exact)
        if ranged:
            prior = coverage.setdefault((kind, identity), [])
            repeated = sum(max(0, min(end, right) - max(start, left)) for left, right in prior)
            metrics["overlapping"] += repeated > 0
            metrics["ranged_units"] += end - start
            metrics["duplicate_units"] += repeated
            merged = []
            for left, right in sorted([*prior, (start, end)]):
                if merged and left <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(right, merged[-1][1]))
                else:
                    merged.append((left, right))
            coverage[kind, identity] = merged
    return summary


def _spans(spans, intervals):
    if spans is None:
        return None
    if not isinstance(spans, list) or len(spans) > _MAX_EVENTS:
        raise Error("Invalid or excessive timing spans")
    observed = {}
    for span in spans:
        if not _matches_fields(span, ("phase", "kind", "basis", "start_ns", "end_ns")):
            raise Error("Invalid timing span")
        phase, kind, basis = span["phase"], span["kind"], span["basis"]
        if (not isinstance(phase, str) or phase not in intervals or kind not in _KINDS
                or basis not in _BASES):
            raise Error("Timing span needs a recorded phase, supported kind and measurement basis")
        if kind in _AGENT_KINDS and phase not in _PHASES[:3]:
            raise Error("Agent timing span is outside the native host lifecycle")
        start, end = _interval(span)
        phase_start, phase_end = intervals[phase]
        if start < phase_start or (phase_end is not None and (
            start > phase_end or (end is not None and end > phase_end)
        )):
            raise Error("Timing span is outside its phase")
        observed.setdefault(phase, {}).setdefault((kind, basis), []).append((start, end))
    return observed


def _summarize_phase(interval, spans):
    elapsed = _duration(*interval)
    if spans is None:
        return {"elapsed_ns": elapsed, "spans": None, "unattributed_ns": None}
    counts = {}
    measured = []
    for (kind, basis), records in spans.items():
        closed = [(start, end) for start, end in records if end is not None]
        counts.setdefault(kind, {})[basis] = {
            "observed": len(records),
            "incomplete": len(records) - len(closed),
            "elapsed_union_ns": _coverage(closed),
            "elapsed_sum_ns": sum(end - start for start, end in closed) if closed else None,
        }
        if basis == "measured":
            measured.extend(closed)
    unexplained = elapsed - (_coverage(measured) or 0) if elapsed is not None else None
    return {"elapsed_ns": elapsed, "spans": counts, "unattributed_ns": unexplained}


def summarize_timing(receipt):
    """Summarize only captured intervals and one final reported usage snapshot."""
    if (not _matches_fields(
        receipt, ("schema", "evidence", "phases", "spans", "tokens", "retries", "resources", "retrievals")
    ) or type(receipt["schema"]) is not int or receipt["schema"] != 1
            or receipt["evidence"] not in ("operator", "synthetic")):
        raise Error("Invalid offline timing receipt")
    phases = receipt["phases"]
    if not isinstance(phases, dict) or phases.keys() - set(_PHASES):
        raise Error("Invalid timing phases")
    intervals = {}
    for phase, interval in phases.items():
        if not _matches_fields(interval, ("start_ns", "end_ns")):
            raise Error("Invalid phase interval")
        intervals[phase] = _interval(interval)

    observed = _spans(receipt["spans"], intervals)
    phases_out = {
        phase: _summarize_phase(intervals[phase], None if observed is None else observed.get(phase, {}))
        if phase in intervals else None
        for phase in _PHASES
    }
    return {
        "schema": 1, "evidence": receipt["evidence"], "phases": phases_out,
        "tokens": _token_summary(receipt["tokens"]), "retries": _retry_summary(receipt["retries"]),
        "resources": _resources(receipt["resources"]),
        "retrievals": _retrieval_summary(receipt["retrievals"]),
    }


def _unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Error("Duplicate timing receipt field")
    return obj


def replay(payload: bytes):
    if len(payload) > _MAX_BYTES:
        raise Error("Timing receipt exceeds the byte limit")
    try:
        receipt = json.loads(payload, object_pairs_hook=_unique_fields)
    except Error:
        raise
    except (ValueError, RecursionError) as err:
        raise Error("Timing receipt must be valid JSON") from err
    result = summarize_timing(receipt)
    result["input_sha256"] = hashlib.sha256(payload).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, help="redacted operator JSON file")
    args = parser.parse_args()
    try:
        if not args.receipt.is_file():
            raise Error("Timing receipt must be a regular file")
        with args.receipt.open("rb") as file:
            result = replay(file.read(_MAX_BYTES + 1))
    except (Error, OSError) as err:
        parser.exit(2, f"timing replay: {err if isinstance(err, Error) else 'could not read receipt'}\n")
    print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
