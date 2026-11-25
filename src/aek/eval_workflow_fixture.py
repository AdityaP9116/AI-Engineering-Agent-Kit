"""Deterministic workflow and context-reuse experiments, separate from pilot arms."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass, replace

_COMMON = ("scoped-plan", "focused-context", "focused-test", "independent-verification")
_BALANCED = ("change-map", "boundary-tests")
_COMPREHENSIVE = ("interface-contract", "handoff-replay")
_PROFILES = {
    "lightweight": _COMMON,
    "balanced": (*_COMMON, *_BALANCED),
    "comprehensive": (*_COMMON, *_BALANCED, *_COMPREHENSIVE),
}


@dataclass(frozen=True)
class Complexity:
    surfaces: int
    uncertain_contract: bool = False
    coupled_requirements: bool = False
    session_boundary: bool = False


def propose_profile(task: Complexity) -> str:
    """Prototype selection from the public task shape before execution."""
    if task.coupled_requirements or task.session_boundary:
        return "comprehensive"
    if task.surfaces > 1 or task.uncertain_contract:
        return "balanced"
    return "lightweight"


@dataclass(frozen=True)
class _WorkflowCase:
    name: str
    complexity: Complexity
    required_checks: tuple[str, ...]
    fixture_grade: bool = True


_CASES = (
    _WorkflowCase("bounded-single-file", Complexity(1), ("focused-test",)),
    _WorkflowCase("cross-module-validation", Complexity(2), ("change-map", "boundary-tests")),
    _WorkflowCase("uncertain-input-contract", Complexity(1, uncertain_contract=True), ("boundary-tests",)),
    _WorkflowCase("coupled-invariants", Complexity(3, coupled_requirements=True),
                  ("change-map", "boundary-tests", "interface-contract")),
    _WorkflowCase("session-continuity", Complexity(2, session_boundary=True), ("handoff-replay",)),
    _WorkflowCase("dependency-hidden-at-intake", Complexity(1), ("interface-contract",)),
    _WorkflowCase("faulty-candidate", Complexity(1), ("focused-test",), fixture_grade=False),
)


def _evaluate(case, profile):
    actions = _PROFILES[profile]
    missing = sorted(set(case.required_checks) - set(actions))
    return {
        "profile": profile,
        "action_count": len(actions),
        "fixture_grade": case.fixture_grade,
        "missing_checks": missing,
        "fixture_eligible": not missing and case.fixture_grade,
    }


@dataclass(frozen=True)
class _Retrieval:
    kind: str
    target: str
    result: bytes
    revision: str = "fixture-r1"
    permission_scope: str = "project"
    parameters: str = "default"
    fresh_required: bool = False

    def key(self):
        digest = hashlib.sha256(self.result).hexdigest()
        return self.kind, self.target, self.revision, self.permission_scope, self.parameters, digest


def _requests():
    source = _Retrieval("source", "module", b"boundary contract", parameters="lines 0:10")
    index = _Retrieval("index", "workspace", b"symbol index v1")
    skill = _Retrieval("skill", "test", b"focused fixture procedure")
    docs = _Retrieval("documentation", "rules", b"input bounds")
    build = _Retrieval("verification", "public-build-immutable-inputs", b"trusted build receipt")
    grade = _Retrieval("verification", "independent-grade", b"separate grader receipt", fresh_required=True)
    return (
        source, source, replace(source, parameters="lines 3:10"),
        replace(source, result=b"edited boundary contract"),
        replace(source, permission_scope="different-project"),
        index, index, replace(index, revision="fixture-r2", result=b"symbol index v2"),
        skill, skill, docs, docs, build, build, grade, grade,
    )


def _compare_context(requests, *, reuse):
    observed = {}
    retrieved = Counter()
    skipped = Counter()
    responses = []
    for request in requests:
        key = request.key()
        if reuse and not request.fresh_required and key in observed:
            skipped[request.kind] += 1
            responses.append(observed[key])
        else:
            retrieved[request.kind] += 1
            responses.append(request.result)
            if not request.fresh_required:
                observed[key] = request.result
    return {"retrieved": dict(retrieved), "reused": dict(skipped)}, responses


def run():
    """Return deterministic fixture outcomes and exact response parity."""
    rows = []
    totals = {}
    for case in _CASES:
        profiles = {profile: _evaluate(case, profile) for profile in _PROFILES}
        selected = propose_profile(case.complexity)
        rows.append({"case": case.name, "profiles": profiles, "adaptive": profiles[selected]})
    for name in (*_PROFILES, "adaptive"):
        scores = [row["adaptive"] if name == "adaptive" else row["profiles"][name] for row in rows]
        totals[name] = {
            "fixture_eligible": sum(score["fixture_eligible"] for score in scores),
            "action_count": sum(score["action_count"] for score in scores),
        }

    requests = _requests()
    baseline, expected = _compare_context(requests, reuse=False)
    reuse, actual = _compare_context(requests, reuse=True)
    return {
        "schema": 1, "evidence": "synthetic", "workflows": rows, "totals": totals,
        "context": {
            "baseline": baseline,
            "reuse": reuse,
            "same_ordered_responses": expected == actual,
            "protected_fresh_checks": sum(item.fresh_required for item in requests),
            "delivered_bytes": sum(map(len, actual)),
        },
    }


def main():
    print(json.dumps(run(), sort_keys=True))


if __name__ == "__main__":
    main()
