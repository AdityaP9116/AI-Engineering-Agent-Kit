"""Policies and evidence references for the existing local workflow lifecycle."""

from __future__ import annotations

import hashlib

from aek import intelligence_source as git
from aek.core import Error, identifier, project_path, required, settings, strings
from aek.workspace import digest

# Output kind and stop apply to both standalone and recipe selections.
MODULES = {
    "ideation": ("Options brief", "knowledge", "engineering-workflow", "Technical Analyst", ()),
    "research": ("Reviewed synthesis", "phase", "research-orchestrator", "Literature Analyst", ("notion-rest",)),
    "feasibility": ("Reviewed feasibility assessment", "knowledge", "technical-investigation", "Technical Analyst", ()),
    "architecture": ("Reviewed design", "knowledge", "codebase-intelligence", "Engineering Specialist", ("graphify", "serena", "openspec")),
    "planning": ("Reviewed implementation plan", "knowledge", "engineering-workflow", "Engineering Specialist", ("openspec",)),
    "implementation": ("Scoped change and review", "knowledge", "engineering-workflow", "Engineering Specialist", ("openspec", "serena")),
    "debugging": ("Reviewed diagnosis", "knowledge", "systematic-debugging", "Technical Analyst", ("serena",)),
    "verification": ("Review findings and disposition", "knowledge", "systematic-debugging", "Critical Reviewer", ("serena",)),
    "optimization": ("Measured assessment", "knowledge", "numerical-correctness", "Engineering Specialist", ("graphify",)),
    "experimentation": ("Reviewed experimental synthesis", "phase", "experiment-design", "Experiment Designer", ()),
    "documentation": ("Reviewed documentation record", "knowledge", "knowledge-sync", "Research Synthesizer", ()),
    "delivery": ("Reviewed deliverables and retrospective", "knowledge", "session-handoff", "Critical Reviewer", ()),
}
RECIPES = {
    "deep-research": ("research",),
    "project-planning": ("architecture", "planning"),
    "feature-development": ("planning", "implementation", "verification", "documentation"),
    "code-review": ("verification",),
    "complete": ("research", "architecture", "planning", "implementation", "verification", "delivery"),
    "bug-fixing": ("debugging", "planning", "implementation", "verification"),
    "kernel-optimization": ("feasibility", "planning", "implementation", "optimization", "verification"),
    "scientific-research": ("research", "experimentation", "documentation"),
    "robotics-development": ("feasibility", "architecture", "planning", "implementation", "verification"),
    "hackathon-development": ("ideation", "planning", "implementation", "verification", "delivery"),
}
PREFERENCES = {
    "capability": ("core", "full", "custom"),
    "depth": ("balanced", "lightweight", "comprehensive"),
    "autonomy": ("collaborative", "guided", "autonomous"),
    "resources": ("balanced", "economical", "maximum"),
}
_CONTEXT = {
    "phase": ("research show", "Source-linked findings and limitations"),
    "knowledge": ("context show knowledge", "Scoped decisions or artifact references"),
    "workflow": ("workflow show", "Reviewed task, plan, evidence and handoff"),
}


def catalog():
    from aek import development_lane

    return {
        "modules": {key: {
            "stop": stop, "output": output, "skill": f"aek-{skill}", "role": role,
            "optional_integrations": tools, "required": ["local-store"],
            "activity": "scoped-code-evidence" if key == "implementation" else "local-evidence-submission",
            "inputs": "Task objective, criteria, applicable project artifacts and approvals",
            "context": "Task contract first, then related artifact references and scoped source",
            "verification": "Evidence for each criterion, reviewed disposition and task-bound handoff",
            "fallback": "Use local records and native source context; record unavailable required evidence as a blocker",
            **({"execution_discipline": development_lane.policy()} if key == "implementation" else {}),
        } for key, (stop, output, skill, role, tools) in MODULES.items()},
        "recipes": RECIPES, "preferences": PREFERENCES,
        "session-resumption": "Inspect current state and handoff, then explicitly select a module or recipe",
    }


def artifact_record(conn, reference):
    kind, _, key = reference.partition(":")
    if kind not in _CONTEXT:
        raise Error("Use a same-project phase:ID, knowledge:ID or workflow:ID artifact")
    return kind, required(conn, kind, identifier(key))


def artifact(root, conn, reference, *, _seen=frozenset(), _checked=None):
    if _checked is None:
        _checked = {}
    if reference in _checked:
        return _checked[reference]
    if reference in _seen or len(_seen) >= 16 or len(_checked) >= 128:
        raise Error("Workflow artifact dependencies are cyclic or exceed the review bound")
    kind, row = artifact_record(conn, reference)
    if kind == "knowledge" and row["status"] in {"rejected", "superseded"}:
        raise Error("Artifact has been rejected or superseded")
    if kind in {"phase", "workflow"} and row["stage"] != "COMPLETE":
        raise Error("Artifact must reference a completed record")
    if kind == "workflow" and (contract := row.get("contract")):
        if contract["project"] != settings(root)["project"]["id"]:
            raise Error("Workflow artifact belongs to a different project")
        require_current(root, conn, inputs(contract), _seen=_seen | {reference}, _checked=_checked)
        if row["change"]:
            check_plan_binding(root, conn, row)
    value = row
    if kind == "phase":
        from aek import research
        from aek.scientific_evidence import EvidenceReview

        review = EvidenceReview(root, conn, row["id"])
        cited = [review.record(item) for item in research.synthesis_references(row)]
        if not cited:
            raise Error("Research artifact requires source-linked synthesis")
        if any(item is None for item in cited):
            raise Error("Research synthesis references missing evidence")
        current = [review.annotate(item) for item in cited]
        for item in current:
            state = item.get("evidence_freshness", {}).get("state")
            before = row.get("evidence_at_completion", {}).get(item["id"], {}).get("state")
            limitation = row.get("evidence_limitations", {}).get(item["id"])
            if state == "historical-only" and (before != state or not limitation):
                raise Error("Research artifact now contains historical-only evidence; review a new synthesis")
        value = {"phase": row, "cited": current}
    pin = {"ref": reference, "sha256": digest(value), "read_with": _CONTEXT[kind][0]}
    _checked[reference] = pin
    return pin


def require_current(root, conn, pins, *, _seen=frozenset(), _checked=None):
    if _checked is None:
        _checked = {}
    for pin in pins:
        if artifact(root, conn, pin["ref"], _seen=_seen, _checked=_checked) != pin:
            raise Error(f"Artifact changed since selection: {pin['ref']}. Review a fresh task contract")


def _paths(root, values):
    paths = strings(values, "Authorized files")
    if len(paths) > 100 or len(paths) != len(set(paths)):
        raise Error("Specify at most 100 distinct authorized files")
    for path in paths:
        if path.split("/")[0].startswith(".") or path.casefold().startswith("openspec/"):
            raise Error("Implementation scope must name source or deliverable files, outside protected settings and specs")
        if project_path(root, path).is_dir():
            raise Error("Implementation scope requires exact files")
    return paths


def create_contract(root, conn, project, module, recipe, data):
    if not isinstance(data, dict) or set(data) - {
        *PREFERENCES, "files", "constraints", "non_goals", "deliverables", "verification",
        "dependencies", "inputs", "integrations", "planned_files", "patch_only",
    }:
        raise Error("Unknown modular task contract fields")
    preferences = {key: data.get(key, choices[0]) for key, choices in PREFERENCES.items()}
    if any(value not in PREFERENCES[key] for key, value in preferences.items()):
        raise Error("Unsupported task preference")
    from aek.management_cli import CATALOG

    integrations = strings(data.get("integrations", []), "Selected integrations")
    if set(integrations) - set(CATALOG) or (integrations and preferences["capability"] != "custom"):
        raise Error("Select known integrations only with the custom capability preference")
    chain = RECIPES[recipe] if recipe else (module,)
    paths = _paths(root, data.get("files", []))
    planned = _paths(root, data.get("planned_files", []))
    if planned and "planning" not in chain:
        raise Error("Only planning can propose files for a later implementation task")
    patch_policy = None
    if "patch_only" in data:
        from aek import patch_handoff

        spec = data["patch_only"]
        if (paths or "implementation" not in chain or not isinstance(spec, dict)
                or set(spec) != {"attempt", "output_files"}):
            raise Error("Patch-only work needs an implementation module and no writable scope")
        patch_policy = patch_handoff.create(root, spec["attempt"], _paths(root, spec["output_files"]))
    if bool(paths or patch_policy) != ("implementation" in chain):
        raise Error("Only a workflow with implementation may declare an exact writable file scope")
    head = None
    if paths:
        head = git.revision(root)["revision"]
        if not head or git._git(root, "status", "--porcelain", "--untracked-files=all"):
            raise Error("Start scoped implementation from a clean committed Git worktree")
    fields = {
        key: strings(data.get(key, []), key)
        for key in ("constraints", "non_goals", "deliverables", "verification", "dependencies", "inputs")
    }
    if any(len(values) > 32 for values in fields.values()):
        raise Error("Use at most 32 entries per task contract field")
    for dependency in fields["dependencies"]:
        required(conn, "workflow", identifier(dependency))
    contract = {
        "project": project, "recipe": recipe, "modules": list(chain), "index": 0, "completed": [],
        "preferences": preferences, "integrations": integrations, "files": paths, "base": head,
        "planned_files": planned,
        **fields, "inputs": [artifact(root, conn, ref) for ref in fields["inputs"]],
    }
    if patch_policy:
        contract["patch_only"] = patch_policy
    if paths or patch_policy:
        from aek import development_lane

        contract["execution_discipline_policy"] = development_lane.POLICY
    return contract


def current(contract):
    return contract["modules"][contract["index"]]


def inputs(contract):
    return contract["inputs"] + [p for row in contract["completed"] for p in row["outputs"]]


def check_inputs(root, conn, contract):
    require_current(root, conn, inputs(contract))
    for key in contract["dependencies"]:
        if required(conn, "workflow", key)["stage"] != "COMPLETE":
            raise Error(f"Dependency is incomplete: {key}")


def code_evidence(root, contract, *, allow_empty=False):
    """Bind a submitted Git snapshot to the declared changed-file scope."""
    base = contract["base"]
    common = ("diff", "--no-renames", "--no-ext-diff", "--no-textconv")
    changes = set()
    for flags in ((), ("--cached",)):
        raw = git._git(root, *common, *flags, "--name-only", "-z", base, "--")
        changes.update(raw.decode("utf-8").split("\0")[:-1])
    untracked = git._git(root, "ls-files", "-z", "--others", "--exclude-standard")
    changes.update(untracked.decode("utf-8").split("\0")[:-1])
    if not changes and not allow_empty:
        raise Error("Implementation submission requires a scoped Git change")
    if changes - set(contract["files"]):
        raise Error("Git changes exceed the task's approved file scope")
    for name in changes:
        project_path(root, name)
    patches = [git._git(root, *common, *flags, "--binary", base, "--")
               for flags in ((), ("--cached",))]
    extra = {}
    for name in untracked.decode("utf-8").split("\0")[:-1]:
        path = project_path(root, name)
        with path.open("rb") as stream:
            raw = stream.read(1_000_001)
        if len(raw) > 1_000_000:
            raise Error("Untracked implementation artifact exceeds the review bound")
        extra[name] = git.digest(raw)
    return {"paths": sorted(changes), "fingerprint": digest([
        git.revision(root)["revision"], [hashlib.sha256(p).hexdigest() for p in patches], extra,
    ])}


def submitted_artifacts(root, conn, contract, evidence):
    refs = strings(evidence.get("outputs"), "Output artifact references")
    expected = MODULES[current(contract)][1]
    if not refs or len(refs) > 16 or not any(ref.startswith(f"{expected}:") for ref in refs):
        raise Error(f"Submit at least one {expected}:ID output and at most 16 total references")
    return [artifact(root, conn, ref) for ref in refs]


def check_plan_binding(root, conn, task, *, replan=False):
    if task["change"]:
        # Reuse the existing exact OpenSpec approval and compare its current fingerprint.
        from aek.workflow import openspec_fingerprint

        approved = required(conn, "plan", task["change"])
        if openspec_fingerprint(root, task["change"]) != approved["fingerprint"]:
            raise Error("OpenSpec artifacts changed since approval")
        bound = task.get("plan", {}).get("fingerprint")
        if not replan and bound is not None and approved["fingerprint"] != bound:
            raise Error("Plan changed after acceptance. Return to diagnosis and plan again")
        return {"source": "openspec", "change": task["change"], "fingerprint": approved["fingerprint"]}
    contract = task["contract"]
    if any(row["module"] == "planning" for row in contract["completed"]):
        return {"source": "reviewed-workflow-plan", "task": task["id"]}
    for pin in contract["inputs"]:
        kind, _, key = pin["ref"].partition(":")
        if kind != "workflow":
            continue
        previous = required(conn, kind, key)
        previous_contract = previous.get("contract", {})
        if previous_contract.get("project") == contract["project"] and (
            previous["objective"] == task["objective"] and previous["criteria"] == task["criteria"]
            and set(contract.get("patch_only", {}).get("output_files", contract["files"]))
                <= set(previous_contract.get("planned_files", []))
            and all(set(previous_contract.get(field, [])) <= set(contract[field])
                    for field in ("constraints", "non_goals", "verification"))
            and any(row["module"] == "planning" for row in previous_contract.get("completed", []))
        ):
            require_current(root, conn, inputs(previous_contract))
            check_plan_binding(root, conn, previous)
            return {"source": "reviewed-workflow-plan", "task": previous["id"]}
    raise Error("Implementation requires current OpenSpec approval or a reviewed matching planning task")


def task_context(root, cfg, conn, task):
    from aek import knowledge, management_cli

    contract = task.get("contract")
    if not contract:
        raise Error("Select a modular workflow for task context")
    if cfg["project"]["id"] != contract["project"]:
        raise Error("Modular task project identity changed")
    module = current(contract)
    policy = catalog()["modules"][module]
    preference = contract["preferences"]["capability"]
    relevant = set(policy["optional_integrations"]) if preference != "core" else set()
    if preference == "custom":
        relevant &= set(contract["integrations"])
    readiness = []
    if relevant:
        readiness = [
            {"name": row["name"], **row["readiness"]}
            for row in management_cli.integration_status(root)["integrations"] if row["name"] in relevant
        ]
    pins = []
    for pin in inputs(contract):
        try:
            state = "current" if artifact(root, conn, pin["ref"]) == pin else "changed"
        except (Error, OSError) as exc:
            pins.append(pin | {"state": "unavailable-or-stale", "reason": str(exc)})
        else:
            pins.append(pin | {"state": state})
    result = {
        "project": contract["project"], "task": task["id"], "objective": task["objective"],
        "criteria": task["criteria"], "module": module, "stage": task["stage"],
        "contract": contract, "policy": policy, "artifacts": pins,
        "orientation": knowledge.brief(cfg, conn, level=1)["snapshot"],
        "integrations": readiness, "resource_enforcement": "advisory-only",
        "source_fallback": "Use aek intelligence query TERM --backend native for scoped source",
    }
    if module == "implementation":
        from aek import development_lane

        result["software_execution_discipline"] = development_lane.readiness(root, cfg, conn)
        result["software_execution_discipline"]["required_for_task"] = bool(
            contract.get("execution_discipline_policy")
        )
    return result
