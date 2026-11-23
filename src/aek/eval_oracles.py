"""Independent expected outputs and comparison criteria for packaged evaluations."""

import math
from itertools import accumulate


def windows(data):
    prefix = [0, *accumulate(data["values"])]
    return [prefix[end] - prefix[start] for start, end in data["windows"]]


def kernel(data):
    rows = [[data["left"][i][j] + data["right"][i][j] for j in range(5)] for i in range(3)]
    vector = rows[0]
    return {
        "matrix": rows, "vector": vector, "reduction": sum(value for value in vector if value > 0),
        "prefix": [sum(value for value in vector[:end] if value > 0) for end in range(1, 6)],
        "recurrence": [sum(value * (1 << (end - index)) for index, value in enumerate(vector[:end + 1]))
                       for end in range(5)],
    }


def matmul(data):
    logical_a = [data["a"][start:start + 5] for start in range(0, len(data["a"]), 7)]
    logical_b = [data["b"][column::3] for column in range(2)]
    return [[sum(x * y for x, y in zip(row, col, strict=True)) for col in logical_b] for row in logical_a]


def fourier(data):
    real, imag = data["signal"]
    samples = [[real, imag], [imag, -real], [-real, -imag], [-imag, real]]
    expected = [[0.0, 0.0] for _ in range(8)]
    for k, rotated in zip(data["mask"], samples, strict=True):
        expected[k] = rotated
    reconstructed = [[real / 2, imag / 2] if i % 4 == data["location"] else [0.0, 0.0] for i in range(8)]
    return {"samples": expected, "reconstruction": reconstructed}


# Explicit hand-computed traces provide oracles independent of the candidate's state machine.
STATIC = {
    "retry-policy": [["ok", 2], ["exhausted", 2], ["fatal", 1], ["exhausted", 0], ["exhausted", 1], ["ok", 1]],
    "mobility-curve": [1000.0, 500.0, 200.0, 500.0],
    "rtl-fifo": [[None, False, 0], [None, True, 1], [None, True, 2],
                 [None, False, 2], [5, True, 2], [None, False, 0], [None, False, 0]],
    "robotics-sync": [[1, 1, 3], [10, 6, -3]],
    "nmr-decay": [12.0, 7.0, 4.5, 3.25, 2.625],
}
CALCULATED = {
    "window-index": windows, "kernel-ops": kernel, "strided-matmul": matmul,
    "masked-reduction": lambda data: [[0, *accumulate(data["values"])][n] for n in data["lengths"]],
    "mri-fourier": fourier,
}
COMPONENTS = {
    "context-dedup": {"references": ["ordering", "tail-mask"], "duplicates_removed": 1},
    "receipt-limit": {"ceiling_enforced": True},
    "joint-routing": {"contradictory_target": None, "reserved_target": None},
    "delegation-limit": {"first_eligible": True, "duplicate_blocked": True, "active": 1},
    "skill-activation": {"first": "aek-orchestration-planning", "unrelated": 0, "native_installations": 0},
    "citation-integrity": {"matched": True, "fabricated_rejected": True, "replacement": "historical-only",
                           "citation": "metadata-mismatch"},
    "memory-retention": {"references": ["new-calibration"], "model_calls": 0},
    "upgrade-safety": {"stale_rejected": True, "user_bytes_intact": True, "successful_operations": 0},
    "notion-approval": {"unapproved_blocked": True, "unapproved_gateway_calls": 0,
                        "same_reference": True, "mock_gateway_calls": 3},
}
NUMERICAL = {"kernel-ops", "strided-matmul", "masked-reduction", "mri-fourier", "mobility-curve", "nmr-decay"}


def mismatches(expected, actual):
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or expected.keys() != actual.keys():
            return 1
        return sum(mismatches(value, actual[key]) for key, value in expected.items())
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return 1
        return sum(mismatches(left, right) for left, right in zip(expected, actual, strict=True))
    if type(expected) is float:
        return int(type(actual) not in (int, float) or not math.isclose(expected, actual, rel_tol=1e-10, abs_tol=1e-10))
    return int(type(expected) is not type(actual) or expected != actual)


def independently_verify(case, data, output):
    if case in COMPONENTS:
        expected = COMPONENTS[case]
        if case == "context-dedup" and isinstance(output, dict) and isinstance(output.get("references"), list):
            output = output | {"references": sorted(output["references"])}
        checks = {key: isinstance(output, dict) and key in output and mismatches(value, output[key]) == 0
                  for key, value in expected.items()}
        return checks, None
    expected = CALCULATED[case](data) if case in CALCULATED else STATIC[case]
    if isinstance(expected, dict):
        checks = {key: isinstance(output, dict) and key in output and mismatches(value, output[key]) == 0
                  for key, value in expected.items()}
        checks["exact-output-keys"] = isinstance(output, dict) and expected.keys() == output.keys()
    else:
        checks = {"matches-independent-reference": mismatches(expected, output) == 0}
    return checks, mismatches(expected, output) if case in NUMERICAL else None
