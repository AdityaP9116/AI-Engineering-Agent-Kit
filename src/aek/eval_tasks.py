"""Trusted executable engineering fixtures. Only these candidates may run."""

import cmath
import inspect
import math
from collections import deque
from difflib import unified_diff
from random import Random


def fixtures(case, seed):
    rng = Random(seed)
    if case == "window-index":
        return {"values": [rng.randrange(-9, 10) for _ in range(11)],
                "windows": [[0, 0], [0, 1], [1, 6], [9, 11], [0, 11], [11, 11]]}
    if case == "retry-policy":
        return {"attempts": [[3, ["retry", "ok"]], [2, ["retry", "retry", "ok"]],
                             [5, ["fatal", "ok"]], [0, ["ok"]], [4, ["retry"]], [1, ["ok"]]]}
    if case in {"kernel-ops", "strided-matmul", "masked-reduction"}:
        rows = [[rng.randint(-30, 30) for _ in range(5)] for _ in range(3)]
        other = [[rng.randint(-15, 15) for _ in range(5)] for _ in range(3)]
        if case == "kernel-ops":
            return {"left": rows, "right": other}
        if case == "strided-matmul":
            return {"a": [value for row in rows for value in [*row, 161, 162]],
                    "b": [value for row in zip(*other[:2], strict=True) for value in [*row, 170]],
                    "rows": 3, "inner": 5, "cols": 2, "stride_a": 7, "stride_b": 3}
        return {"values": [*rows[0], 2**32, -(2**32), 98], "lengths": [0, 1, 5, 7],
                "padding": 873_432_104}
    if case == "mri-fourier":
        return {"n": 8, "location": 1, "signal": [2.0, -1.0], "mask": [0, 2, 4, 6]}
    if case == "mobility-curve":
        return {"fields_v_per_cm": [0.0, 500.0, 1000.0, -500.0], "scale_v_per_cm": 500.0,
                "mobility_cm2_per_vs": 1000.0}
    if case == "rtl-fifo":
        return {"depth": 2, "cycles": [[False, None, True], [False, 5, False], [False, 8, False],
                                      [False, 9, False], [False, 2, True], [True, 4, True],
                                      [False, None, True]]}
    if case == "robotics-sync":
        return {"sensor": [[1, 2, 0], [10, -1, 3], [15, 4, 2]], "poses": [[0, 1, 1], [10, 9, -2]],
                "tolerance_ms": 2}
    if case == "nmr-decay":
        return {"amplitude": 10.0, "offset": 2.0, "decay": 0.5, "samples": 5}
    raise KeyError(case)


def window_fix(data):
    return [sum(data["values"][start:end]) for start, end in data["windows"]]


def window_fault(data):
    return [sum(data["values"][start:end + 1]) for start, end in data["windows"]]


def retry_fix(data):
    result = []
    for budget, responses in data["attempts"]:
        answer = ["exhausted", 0]
        for used, response in enumerate(responses[:budget], 1):
            answer = [response if response != "retry" else "exhausted", used]
            if response != "retry":
                break
        result.append(answer)
    return result


def retry_fault(data):
    result = []
    for budget, responses in data["attempts"]:
        answer = ["exhausted", 0]
        for used, response in enumerate(responses[:budget + 1], 1):
            answer = [response if response != "retry" else "exhausted", used]
            if response != "retry":
                break
        result.append(answer)
    return result


def kernel_ops(data, faulty):
    left, right = data["left"], data["right"]
    matrix = [[a + b for a, b in zip(row, other, strict=True)] for row, other in zip(left, right, strict=True)]
    vector = matrix[0]
    prefix, recurrence = [], []
    total = last = 0
    for value in vector[:-1] if faulty else vector:
        total += max(value, 0)
        last = 2 * last + value
        prefix.append(total)
        recurrence.append(last)
    return {"matrix": matrix, "vector": vector, "prefix": prefix, "recurrence": recurrence,
            "reduction": total}


def strided(data, faulty):
    a, b = data["a"], data["b"]
    stride = data["inner"] if faulty else data["stride_a"]
    return [[sum(a[i * stride + k] * b[k * data["stride_b"] + j] for k in range(data["inner"]))
             for j in range(data["cols"])] for i in range(data["rows"])]


def masked(data, faulty):
    return [sum([*data["values"], data["padding"]][:n + int(faulty)]) for n in data["lengths"]]


def mri(data, faulty):
    n = data["n"]
    signal = [0j] * n
    signal[data["location"]] = complex(*data["signal"])
    spectrum = [sum(s * cmath.exp(-2j * math.pi * k * j / n) for j, s in enumerate(signal)) for k in range(n)]
    selected = [value if k in data["mask"] else 0j for k, value in enumerate(spectrum)]
    scale = 1 if faulty else n
    recovered = [sum(s * cmath.exp(2j * math.pi * k * j / n) for k, s in enumerate(selected)) / scale
                 for j in range(n)]
    return {"samples": [[value.real, value.imag] for value in selected],
            "reconstruction": [[value.real, value.imag] for value in recovered]}


def mobility(data, faulty):
    scale = data["scale_v_per_cm"]
    return [data["mobility_cm2_per_vs"] / (1 + (field / scale) ** (1 if faulty else 2))
            for field in (abs(value) for value in data["fields_v_per_cm"])]


def fifo(data, faulty):
    queue = deque()
    trace = []
    for reset, incoming, ready in data["cycles"]:
        if reset:
            queue.clear()
            if not faulty:
                trace.append([None, False, 0])
                continue
        outgoing = queue.popleft() if queue and ready else None
        accepting = incoming is not None and len(queue) < data["depth"]
        if accepting:
            queue.append(incoming)
        trace.append([outgoing, accepting, len(queue)])
    return trace


def robotics(data, faulty):
    result = []
    for stamp, x, y in data["sensor"]:
        pose, tx, ty = min(data["poses"], key=lambda row: abs(row[0] - stamp))
        if abs(pose - stamp) <= data["tolerance_ms"] or faulty:
            result.append([stamp, tx - y, ty + x])
    return result


def nmr(data, faulty):
    return [data["amplitude"] * data["decay"]**i + (0 if faulty else data["offset"])
            for i in range(data["samples"])]


SOFTWARE = {"window-index": (window_fault, window_fix), "retry-policy": (retry_fault, retry_fix)}
NUMERICAL = {"kernel-ops": kernel_ops, "strided-matmul": strided, "masked-reduction": masked,
             "mri-fourier": mri, "mobility-curve": mobility, "rtl-fifo": fifo,
             "robotics-sync": robotics, "nmr-decay": nmr}


def sources(case):
    bad, good = SOFTWARE[case]
    # One reviewed module per arm with the same visible callable.
    baseline = inspect.getsource(bad).replace(bad.__name__, "solve", 1)
    fixed = inspect.getsource(good).replace(good.__name__, "solve", 1)
    return baseline, fixed


def patch(case, arm):
    if case not in SOFTWARE or arm != "fixed":
        return None
    before, after = sources(case)
    return "".join(unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                "a/solution.py", "b/solution.py"))


def execute(case, arm, data):
    if case in SOFTWARE:
        functions = SOFTWARE[case]
        return (functions[1] if arm == "fixed" else functions[0])(data)
    return NUMERICAL[case](data, arm == "fault")
