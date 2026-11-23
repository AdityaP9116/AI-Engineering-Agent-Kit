"""Versioned catalog and bounded manifest validation for built-in evaluations."""

import hashlib
import json
from importlib.resources import files

from aek import eval_components, eval_oracles, eval_tasks
from aek.core import Error, identifier, require_public_text
from aek.intelligence_source import digest as hash_bytes

SCHEMA = 1
PACKAGE = files("aek")
DEFAULT_SEED = 11
MAX_ARTIFACT = 65_536
LEVEL_NAMES = {1: "protocol-fixture", 2: "component-fixture", 3: "executable-local", 4: "authenticated-native"}
CASE_FIELDS = {
    "id", "version", "domain", "objective", "limitations", "level", "arms", "default_arm", "native", "inputs",
    "outputs", "oracle", "tools", "policy", "timeout", "artifact_bytes", "visibility",
}
WORKERS = set(eval_components.CASES) | set(eval_tasks.SOFTWARE) | set(eval_tasks.NUMERICAL)
COMPONENT_CODE = {
    "context-dedup": ("context_selection",), "receipt-limit": ("context_selection",),
    "joint-routing": ("environment_registry",), "delegation-limit": ("coordination", "environment_registry"),
    "skill-activation": ("skill_registry", "skill_install"),
    "citation-integrity": ("scientific_evidence", "scientific_records", "research_corpus", "research"),
    "memory-retention": ("memory", "memory_records"), "upgrade-safety": ("project_upgrade", "installation"),
    "notion-approval": ("notion", "evaluation"),
}


def raw(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()


def fingerprint(value):
    return hash_bytes(raw(value))


def fields(value, expected, label):
    if not isinstance(value, dict) or set(value) != expected:
        raise Error(f"Invalid {label} fields")
    return value


def integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise Error(f"{label} must fall between {low} and {high}")
    return value


def _case(row):
    fields(row, CASE_FIELDS, "evaluation case")
    key = identifier(row["id"])
    integer(row["version"], 1, 1000, "Case version")
    integer(row["timeout"], 1, 120, "Fixture timeout")
    integer(row["artifact_bytes"], 512, MAX_ARTIFACT, "Artifact ceiling")
    level = integer(row["level"], 1, 3, "Offline evaluation level")
    for key_name in ("domain", "objective", "limitations"):
        text = row[key_name]
        if not isinstance(text, str) or not text.strip() or len(text) > 400:
            raise Error("Evaluation text must be short and nonempty")
    if key not in WORKERS or row["oracle"] != key or row["policy"] != "built-in-local":
        raise Error("Evaluation cases must use a reviewed built-in worker and oracle")
    native = key in eval_tasks.SOFTWARE
    real = key in eval_tasks.NUMERICAL or native
    if type(row["native"]) is not bool or row["native"] != native or (level == 3) != real:
        raise Error("Evaluation capability differs from the built-in worker")
    if (row["tools"] != (["python", "git"] if native else ["python"])
            or row["inputs"] != (["input.json", "solution.py"] if native else ["input.json"])
            or row["outputs"] != (["output.json", "solution.patch", "executed-solution.py"] if native
                                  else ["output.json"])
            or row["visibility"] != "public-synthetic"):
        raise Error("Evaluation case has unsupported tools, paths or visibility")
    arms = row["arms"]
    allowed = {"baseline", "fixed"} if native else {"fixed", "fault"} if real else {"baseline", "verified", "fault"}
    if (not isinstance(arms, list) or not 1 <= len(arms) <= 3
            or any(not isinstance(arm, str) or arm not in allowed for arm in arms)
            or len(set(arms)) != len(arms) or row["default_arm"] != ("fixed" if real else "verified")
            or row["default_arm"] not in arms):
        raise Error("Unsupported evaluation arm policy")
    require_public_text(row, "Evaluation case")
    return row


def validate(value):
    fields(value, {"schema", "suites"}, "evaluation catalog")
    if type(value["schema"]) is not int or value["schema"] != SCHEMA:
        raise Error("Unsupported evaluation catalog version")
    if not isinstance(value["suites"], list) or not 1 <= len(value["suites"]) <= 16:
        raise Error("Expected a bounded suite list")
    by_suite, seen = {}, set()
    for suite in value["suites"]:
        fields(suite, {"id", "version", "cases"}, "evaluation suite")
        suite_id = identifier(suite["id"])
        integer(suite["version"], 1, 1000, "Suite version")
        if suite_id in by_suite or not isinstance(suite["cases"], list) or not 1 <= len(suite["cases"]) <= 24:
            raise Error("Duplicate suite or invalid case list")
        by_suite[suite_id] = suite
        for row in suite["cases"]:
            _case(row)
            if row["id"] in seen:
                raise Error("Evaluation case IDs must be unique")
            seen.add(row["id"])
    return by_suite


def catalog():
    text = PACKAGE.joinpath("assets/evaluations/suites.json").read_bytes()
    if len(text) > 65_536:
        raise Error("Evaluation catalog exceeds its reader limit")
    return validate(json.loads(text))


def selection(suite_id, case_ids=(), level=3):
    available = catalog()
    if suite_id not in {*available, "all"}:
        raise Error("Unknown evaluation suite. Run aek eval list")
    suites = available.values() if suite_id == "all" else [available[suite_id]]
    rows = [(suite, case) for suite in suites for case in suite["cases"] if case["level"] <= level
            and (not case_ids or case["id"] in case_ids)]
    if len(set(case_ids)) != len(case_ids) or set(case_ids) - {case["id"] for _, case in rows} or not rows:
        raise Error("Select unique case IDs within the suite and requested level")
    return rows


def fixture(case, seed):
    return eval_tasks.fixtures(case["id"], seed) if case["level"] == 3 else {"scenario": case["id"]}


def protocol(case):
    # Normalize source line endings so reproducible inputs work across Git checkout settings.
    worker = "eval_tasks.py" if case["level"] == 3 else "eval_components.py"
    versions = {}
    components = (f"{name}.py" for name in COMPONENT_CODE.get(case["id"], ()))
    for name in (worker, "eval_oracles.py", "eval_trial.py", *components):
        content = PACKAGE.joinpath(name).read_bytes().replace(b"\r\n", b"\n")
        versions[name] = hashlib.sha256(content).hexdigest()
    return versions


def inspect(case):
    data = fixture(case, DEFAULT_SEED)
    key = case["id"]
    expected = eval_oracles.COMPONENTS.get(key)
    checks = (list(expected) if expected else ["matches-independent-reference"])
    if key in {"kernel-ops", "mri-fourier"}:
        checks = list(eval_oracles.CALCULATED[key](data)) + ["exact-output-keys"]
    return case | {"input_sha256": fingerprint(data), "reference_hashes": protocol(case),
                   "default_seed": DEFAULT_SEED, "criteria": checks, "evidence_class": LEVEL_NAMES[case["level"]]}
