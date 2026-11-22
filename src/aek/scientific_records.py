"""Scientific extensions to existing source, finding and experiment records."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal, InvalidOperation

from aek import environment_registry as env
from aek import knowledge, scholarly
from aek import research_corpus as corpus
from aek.core import Error, get, identifier, now, project_path, records, required
from aek.workspace import _checkout_config

CLAIM_TYPES = ("source-reported", "theoretical", "comparative", "observed", "independently-reproduced")
CONDITIONS = ("dataset", "hardware", "baseline", "protocol", "metric")
TIME_SCALE = {"ns": Decimal("1e-9"), "us": Decimal("1e-6"), "ms": Decimal("1e-3"), "s": Decimal(1)}
CITABLE_STATES = {"discovered", "metadata-verified"}
PUBLICATION_ALERTS = {"corrected", "notice", "retracted"}


def bibliography(conn, phase, value, supplied):
    row = scholarly.normalize(supplied)
    if scholarly.comparable_text(row["title"]) != scholarly.comparable_text(value["title"]):
        raise Error("Title differs from the supplied bibliography")
    ref = value["reference"]
    if ref.startswith(("doi:", "https://doi.org/", "https://dx.doi.org/")):
        identity = scholarly.doi(ref)
        if row.get("doi", identity) != identity:
            raise Error("Reference DOI differs from the supplied bibliography")
        row["doi"] = identity
    if (row.get("doi") and row.get("url", "").startswith(("https://doi.org/", "https://dx.doi.org/"))
        and scholarly.doi(row["url"]) != row["doi"]):
        raise Error("Canonical URL and bibliography DOI disagree")
    if ref.startswith("https://arxiv.org/abs/"):
        identity = scholarly.arxiv(ref)
        if row.get("arxiv", identity) != identity:
            raise Error("Reference arXiv version differs from the supplied bibliography")
        row["arxiv"] = identity
    for known in records(conn, "research"):
        if known["phase"] != phase or known["kind"] != "source" or known["id"] == value["id"]:
            continue
        existing = known.get("bibliography")
        if existing and scholarly.duplicate(existing, row):
            raise Error(f"Use existing source {known['id']} for this bibliographic version")
        if (not existing and row.get("doi") and known["reference"].startswith(("doi:", "https://doi.org/"))
            and scholarly.doi(known["reference"]) == row["doi"] and not row.get("version")):
            raise Error(f"Use existing source {known['id']} for this DOI or identify the distinct version")
    return row


def _texts(value, limit, label):
    return [scholarly.text(item, label) for item in scholarly.items(value, limit, label)]


def hypothesis(data):
    keys = ("mechanism", "assumptions", "competing_explanations", "boundary_conditions", "expected_observations")
    scholarly.fields(data, keys, "hypothesis details")
    return {"mechanism": scholarly.text(data.get("mechanism"), "mechanism"),
            **{key: _texts(data.get(key, []), 8, key) for key in keys if key != "mechanism"}}


def _item(conn, phase, key, kind):
    row = required(conn, "research", f"{phase}/{identifier(key)}")
    if row["kind"] != kind:
        raise Error(f"Select a {kind} in the current research phase")
    return row


def claim(root, conn, phase, finding, data):
    scholarly.fields(data, {"type", "reviewed_by", "citations", "conditions", "assumptions", "backend", "version"},
                     "scientific claim")
    kind = scholarly.choice(data.get("type"), CLAIM_TYPES, "scientific claim type")
    reviewer = scholarly.text(data.get("reviewed_by"), "evidence reviewer", 100)
    backend = scholarly.choice(data.get("backend", "local"), ("local", "paperqa"), "evidence backend")
    if backend == "paperqa" and data.get("version") != corpus.PAPERQA_VERSION:
        raise Error("Unsupported PaperQA release. Use the pinned reviewed import format or local evidence")
    if backend == "local" and "version" in data:
        raise Error("Use an upstream version only for PaperQA imports")
    if kind in {"observed", "independently-reproduced"}:
        if finding["basis"] != "empirical" or backend == "paperqa":
            raise Error("Observed results require local empirical evidence")
        if kind == "independently-reproduced":
            results = [required(conn, "research", f"{phase}/{key}") for key in finding["evidence"]]
            if not any(row.get("verification", {}).get("state") == "independently-reproduced" for row in results):
                raise Error("Record a passing independent reproduction before making that claim")
    linked = []
    for item in scholarly.items(data.get("citations", []), 12, "claim citations"):
        scholarly.fields(item, {"document", "location", "excerpt", "relation"}, "claim citation")
        relation = scholarly.choice(item.get("relation"), ("supports", "contradicts"), "evidence relation")
        excerpt = scholarly.text(item.get("excerpt"), "exact evidence excerpt", 400)
        location = scholarly.text(item.get("location"), "evidence location", 50)
        located = corpus.locate(root, conn, phase, item.get("document"), location, excerpt)
        if located["source"] not in finding["evidence"]:
            raise Error("Every document citation must reference a source linked to this finding")
        source = _item(conn, phase, located["source"], "source")
        citation = required_status(conn, source)
        if relation == "supports" and citation not in CITABLE_STATES:
            raise Error("Source identity or publication status requires resolution before supporting a claim")
        linked.append(located | {"relation": relation, "source_status_at_review": citation})
    if not any(row["relation"] == "supports" for row in linked) and kind not in {"observed", "independently-reproduced"}:
        raise Error("A scientific claim requires reviewed supporting evidence at an exact location")
    return {"type": kind, "citations": linked, "state": "claim-support-reviewed",
            "conditions": _texts(data.get("conditions", []), 8, "claim conditions"),
            "assumptions": _texts(data.get("assumptions", []), 8, "claim assumptions"),
            "review": {"reviewer": reviewer, "at": now(), "basis": "operator review"},
            "provenance": {"backend": backend, "version": data.get("version")}}


def required_status(conn, source):
    stored = get(conn, scholarly.CHECK, f"{source['phase']}/{source['id']}")
    corrections = ((source.get("bibliography") or {}).get("correction"),
                   (stored or {}).get("metadata", {}).get("correction"))
    if "retracted" in corrections:
        return "retracted"
    for correction in corrections:
        if correction in PUBLICATION_ALERTS:
            return correction
    return stored["state"] if stored else "discovered"


def _check_checkout(root, commit, paths, outputs):
    if env.git(root, "rev-parse", "HEAD").strip() != commit:
        raise Error("Experiment verification requires the exact planned Git commit")
    # Inspect the index and worktree without executing external Git filters or diff drivers.
    options = (*_checkout_config(root), "--literal-pathspecs")
    entries = env.git(root, *options, "ls-files", "-v", "-z", "--", *paths).split("\0")
    tracked = {entry[2:]: entry[0] for entry in entries if entry}
    if set(paths) - tracked.keys():
        raise Error("The declared experiment scope requires tracked files")
    if any(state.islower() or state == "S" for path, state in tracked.items() if path not in outputs):
        raise Error("Git hides tracked experiment files from normal verification. Inspect index flags")
    for staged in ((), ("--cached",)):
        changed = env.git(root, *options, "diff", "--name-only", "--no-ext-diff", "--no-textconv",
                          "--no-renames", "--ignore-submodules=dirty", "-z", *staged, commit, "--", *paths)
        if any(path and path not in outputs for path in changed.split("\0")):
            raise Error("Unexpected changes to tracked experiment files. Restore the planned bytes or review a new manifest")


def _paths(data, key):
    return list(dict.fromkeys(_texts(data.get(key, []), 32, key)))


def manifest(root, data):
    scholarly.fields(data, {"commit", "configs", "dependencies", "runtime", "hardware", "dataset", "seeds",
                            "commands", "verification_commands", "outputs", "nondeterminism", "variables",
                            "repetitions", "acceptance", "failure", "environment", "numeric",
                            "implementation", "inputs", "output_paths"}, "reproducibility manifest")
    commit = scholarly.text(data.get("commit"), "exact Git commit", 64)
    if not env.GIT_REVISION.fullmatch(commit) or env.git(root, "rev-parse", "--verify", f"{commit}^{{commit}}").strip() != commit:
        raise Error("Reproducibility requires an available exact Git commit")
    implementations = _paths(data, "implementation")
    configs = _paths(data, "configs")
    inputs = _paths(data, "inputs")
    outputs = _paths(data, "output_paths")
    for path in outputs:
        project_path(root, path)
    seeds = [scholarly.integer(seed, 0, 2**32 - 1, "Random seed")
             for seed in scholarly.items(data.get("seeds", []), 16, "seeds")]
    variables = scholarly.fields(data.get("variables", {}), {"independent", "dependent", "controlled"}, "variables")
    dataset = knowledge.reference(scholarly.text(data.get("dataset"), "authorized input reference", 360))
    if dataset.startswith("https://"):
        dataset = scholarly.canonical_url(dataset)
    if dataset.startswith("git:") and "#" in dataset:
        revision, _, path = dataset[4:].partition("#")
        if revision != commit:
            raise Error("Git input references must identify the exact planned commit")
        inputs = list(dict.fromkeys([*inputs, path]))
    tracked = list(dict.fromkeys([*implementations, *configs, *inputs]))
    if {p.casefold() for p in tracked} & {p.casefold() for p in outputs}:
        raise Error("Declared outputs must be separate from implementation, configuration and input paths")
    # Without an implementation list the check still covers all tracked changes, including staged changes.
    _check_checkout(root, commit, tracked if implementations else [], set(outputs))
    if tracked and not implementations:
        # Exact paths establish tracked membership even when the broad check has no path filter.
        entries = env.git(root, "--literal-pathspecs", "ls-files", "-z", "--", *tracked).split("\0")
        if set(tracked) - set(entries):
            raise Error("The declared implementation, configuration and input files must be tracked")
    commands = _texts(data.get("commands", []), 8, "recorded commands")
    verification = _texts(data.get("verification_commands", []), 8, "verification commands")
    if not commands or not verification:
        raise Error("Record execution and verification commands as text")
    numeric = None
    if "numeric" in data:
        acceptance = scholarly.fields(data["numeric"], {"expected", "tolerance", "unit"}, "numeric acceptance")
        expected, tolerance = map(_decimal, (acceptance.get("expected"), acceptance.get("tolerance")))
        if tolerance < 0:
            raise Error("Numeric tolerance must be nonnegative")
        numeric = {"expected": str(expected), "tolerance": str(tolerance),
                   "unit": scholarly.text(acceptance.get("unit"), "planned unit", 50)}
    return {
        "commit": commit, "configs": [corpus.artifact(root, path) for path in configs],
        "implementation": [corpus.artifact(root, path, corpus.MAX_PDF) for path in implementations],
        "inputs": [corpus.artifact(root, path, corpus.MAX_PDF) for path in inputs], "output_paths": outputs,
        "dataset": dataset, "seeds": seeds, "commands": commands,
        "verification_commands": verification, "outputs": _texts(data.get("outputs", []), 8, "expected outputs"),
        "dependencies": _texts(data.get("dependencies", []), 16, "dependency versions"),
        "variables": {key: _texts(value, 8, key) for key, value in variables.items()},
        "repetitions": scholarly.integer(data.get("repetitions", 1), 1, 1_000_000, "Repetitions"),
        "environment": identifier(data["environment"]) if data.get("environment") is not None else None,
        **{field: scholarly.text(data.get(field), field) for field in
           ("runtime", "hardware", "nondeterminism", "acceptance", "failure")},
        "state": "planned", "numeric": numeric,
    }


def _decimal(value):
    if type(value) not in {str, int, float} or len(str(value)) > 60:
        raise Error("Supply a bounded finite numeric value")
    try:
        number = Decimal(str(value))
        if not number.is_finite() or abs(number.adjusted()) > 60:
            raise InvalidOperation
        return number
    except InvalidOperation:
        raise Error("Supply a bounded finite numeric value") from None


def result_verification(root, conn, phase, result, data):
    scholarly.fields(data, {"runner", "reviewer", "artifact_path", "reproduces"},
                     "result verification")
    runner = scholarly.text(data.get("runner"), "experiment runner", 100)
    reviewer = scholarly.text(data.get("reviewer"), "artifact reviewer", 100)
    planned = _item(conn, phase, result["experiment"], "experiment")
    recipe = planned.get("reproducibility")
    if not recipe or not recipe.get("numeric"):
        raise Error("Record planned numeric acceptance in the reproducibility manifest before verifying a result")
    files = [*recipe.get("implementation", []), *recipe["configs"], *recipe.get("inputs", [])]
    paths = list(dict.fromkeys(row["path"] for row in files)) if recipe.get("implementation") else []
    _check_checkout(root, recipe["commit"], paths, set(recipe.get("output_paths", [])))
    if any(corpus.artifact_freshness(root, row, corpus.MAX_PDF) != "current" for row in files):
        raise Error("A planned experiment file is unavailable or differs from its recorded hash")
    path = scholarly.text(data.get("artifact_path"), "numeric artifact path", 240)
    if result["artifact"] != f"aek:artifact/{path}":
        raise Error("The artifact reference must be aek:artifact/ followed by the exact numeric artifact path")
    raw = corpus._read(root, path, corpus.MAX_EXTRACT)
    artifact = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    try:
        measured = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError):
        raise Error("Provide a reviewed JSON numeric artifact") from None
    scholarly.fields(measured, {"value", "unit"}, "numeric artifact")
    target = recipe["numeric"]
    number, expected, tolerance = map(_decimal, (measured.get("value"), target["expected"], target["tolerance"]))
    unit = scholarly.text(measured.get("unit"), "reported unit", 50)
    if unit != target["unit"] or abs(number - expected) > tolerance:
        raise Error("Numeric artifact failed the stated tolerance")
    outcome = "numerically-verified"
    previous = data.get("reproduces")
    if previous is not None:
        earlier = _item(conn, phase, previous, "result")
        evidence = earlier.get("verification", {})
        if (earlier["experiment"] != result["experiment"] or not evidence
            or {runner.casefold(), reviewer.casefold()} & {evidence["runner"].casefold()}
            or evidence["artifact"]["path"] == path or unit != evidence["unit"]
            or abs(number - _decimal(evidence["observed"])) > tolerance):
            raise Error("Independent reproduction requires a matching verified result and distinct operator and artifact")
        if corpus.artifact_freshness(root, evidence["artifact"]) != "current":
            raise Error("Prior result artifact is unavailable or its recorded hash changed")
        outcome = "independently-reproduced"
    return {"state": outcome, "runner": runner, "reviewer": reviewer, "artifact": artifact,
            "artifact_reference": result["artifact"], "implementation_check": "scoped-tracked-files" if paths
            else "tracked-worktree",
            "expected": str(expected), "observed": str(number), "tolerance": str(tolerance),
            "unit": unit, "reproduces": previous, "commit": recipe["commit"], "at": now(),
            "execution": "operator-reported", "numerical_check": "artifact value and tolerance"}


def gaps(conn, phase, data):
    result = []
    for entry in scholarly.items(data, 16, "research gaps"):
        scholarly.fields(entry, {"statement", "basis", "evidence", "limitations"}, "research gap")
        basis = scholarly.choice(entry.get("basis"), ("source-reported", "inferred", "systematic-search", "preliminary"),
                                 "gap basis")
        links = [identifier(key) for key in _texts(entry.get("evidence", []), 8, "gap evidence")]
        if basis != "preliminary" and not links:
            raise Error("A non-preliminary gap requires reviewed evidence")
        for key in links:
            linked = required(conn, "research", f"{phase}/{key}")
            if linked["kind"] not in {"source", "finding", "result"}:
                raise Error("Gap evidence must be a source, finding or result")
        current = required(conn, "phase", phase)
        if basis == "systematic-search" and not current.get("research_plan"):
            raise Error("A systematic-search gap requires an approved research plan")
        result.append({"statement": scholarly.text(entry.get("statement"), "gap statement", 500),
                       "basis": basis, "evidence": links,
                       "limitations": scholarly.text(entry.get("limitations"), "gap limitations", 500)})
    return result


def compare(conn, phase, data):
    scholarly.fields(data, {"left", "right"}, "comparison")
    values = []
    for label in ("left", "right"):
        row = scholarly.fields(data.get(label), {"source", "value", "unit", "conditions"}, "comparison result")
        source = _item(conn, phase, row.get("source"), "source")
        unit = scholarly.text(row.get("unit"), "reported unit", 50)
        conditions = scholarly.fields(row.get("conditions"), CONDITIONS, "reported conditions")
        values.append({"source": source["id"], "reported": str(_decimal(row.get("value"))), "unit": unit,
                       "conditions": {key: scholarly.text(value, key) for key, value in conditions.items()}})
    left, right = values
    differences = [key for key in CONDITIONS if not left["conditions"].get(key) or
                   left["conditions"].get(key) != right["conditions"].get(key)]
    is_time = all(row["unit"] in TIME_SCALE for row in values)
    if left["unit"] != right["unit"] and not is_time:
        differences.append("unit")
    response = {"records": values, "comparable": not differences, "missing_or_different": differences}
    if not differences:
        normalized = [_decimal(row["reported"]) * TIME_SCALE[row["unit"]] if is_time else _decimal(row["reported"])
                      for row in values]
        response |= {"normalized": [str(number) for number in normalized],
                     "normalized_unit": "s" if is_time else left["unit"],
                     "right_minus_left": str(normalized[1] - normalized[0])}
    return response
