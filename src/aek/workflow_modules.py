"""Policies and evidence references for the existing local workflow lifecycle."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import PurePosixPath

from aek import intelligence_source as git
from aek.core import Error, identifier, project_path, required, settings, strings
from aek.workspace import digest

# Output kind and stop apply to both standalone and recipe selections.
MODULES = {
    "ideation": ("Options brief", "knowledge", "engineering-workflow", "Technical Analyst", ()),
    "research": ("Reviewed synthesis", "phase", "research-orchestrator", "Literature Analyst", ("notion-rest",)),
    "feasibility": ("Reviewed feasibility assessment", "knowledge", "technical-investigation", "Technical Analyst", ()),
    "architecture": ("Reviewed design", "knowledge", "codebase-intelligence", "Engineering Specialist", ("graphify", "serena", "openspec")),
    "planning": ("Reviewed implementation plan", "knowledge", "engineering-workflow", "Engineering Specialist", ("openspec", "superpowers")),
    "implementation": ("Scoped change and review", "knowledge", "engineering-workflow", "Engineering Specialist", ("openspec", "serena", "superpowers")),
    "debugging": ("Reviewed diagnosis", "knowledge", "systematic-debugging", "Technical Analyst", ("serena",)),
    "verification": ("Review findings and disposition", "knowledge", "systematic-debugging", "Critical Reviewer", ("serena",)),
    "optimization": ("Measured assessment", "knowledge", "numerical-correctness", "Engineering Specialist", ("graphify",)),
    "experimentation": ("Reviewed experimental synthesis", "phase", "experiment-design", "Experiment Designer", ()),
    "documentation": ("Reviewed documentation record", "knowledge", "knowledge-sync", "Research Synthesizer", ()),
    "delivery": ("Reviewed deliverables and retrospective", "knowledge", "session-handoff", "Critical Reviewer", ()),
}
# Overlaps with AEK's own workflow, so agents use it only when the task names it.
ONLY_WHEN_NAMED = frozenset({"superpowers"})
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
PROSE = {".md", ".rst", ".adoc"}  # Reports. A kind that takes no code may still write them.
RECORDS = {".gitignore", ".openspec.yaml"}
SHOWN = 5
_CONTEXT = {
    "phase": ("research show", "Source-linked findings and limitations"),
    "knowledge": ("context show knowledge", "Scoped decisions or artifact references"),
    "workflow": ("workflow show", "Reviewed task, plan, evidence and handoff"),
}


def catalog():
    return {
        "modules": {key: {
            "stop": stop, "output": output, "skill": f"aek-{skill}",
            "read_skill": f"aek skills read aek-{skill}", "role": role,
            "optional_integrations": [name for name in tools if name not in ONLY_WHEN_NAMED],
            "integrations_only_when_named": [name for name in tools if name in ONLY_WHEN_NAMED],
            "required": ["local-store"], "takes_code": key == "implementation",
            "activity": "scoped-code-evidence" if key == "implementation" else "local-evidence-submission",
            "inputs": "Task objective, criteria, applicable project artifacts and approvals",
            "context": "Task contract first, then related artifact references and scoped source",
            "verification": "Evidence for each criterion, reviewed disposition and task-bound handoff",
            "fallback": "Use local records and native source context; record unavailable required evidence as a blocker",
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
        "dependencies", "inputs", "integrations", "planned_files",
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
    if bool(paths) != ("implementation" in chain):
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
    return {
        "project": project, "recipe": recipe, "modules": list(chain), "index": 0, "completed": [],
        "preferences": preferences, "integrations": integrations, "files": paths, "base": head,
        "started": None if paths else _starting_point(root),
        "planned_files": planned,
        **fields, "inputs": [artifact(root, conn, ref) for ref in fields["inputs"]],
    }


def current(contract):
    return contract["modules"][contract["index"]]


def inputs(contract):
    return contract["inputs"] + [p for row in contract["completed"] for p in row["outputs"]]


def check_inputs(root, conn, contract):
    require_current(root, conn, inputs(contract))
    for key in contract["dependencies"]:
        if required(conn, "workflow", key)["stage"] != "COMPLETE":
            raise Error(f"Dependency is incomplete: {key}")


def _mark(file, status="folder"):
    """What is in a file now, without following a link."""
    if file.is_symlink():
        return f"link to {_shown(os.readlink(file))}"
    if not file.exists():
        return "missing"
    if not file.is_file():
        return status
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _unfinished(root):
    """Files that differ from the last commit, with a mark for what is in them now."""
    from aek.environment_registry import git as run

    rows = run(root, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all", "--ignore-submodules=none",
               timeout=60, limit=50_000_000, errors="surrogateescape").split("\0")
    # Claude Code keeps its own copies and one person's permissions here. They reach nobody else until committed.
    own = ("?? .claude/worktrees/", "?? .claude/settings.local.json")
    try:
        return {_shown(row[3:]): _mark(root / row[3:], row[:2]) for row in rows if row and not row.startswith(own)}
    except OSError as exc:
        raise Error(f"AEK can't read {_shown(str(exc.filename))}, which isn't committed. Check its permissions, or put it in "
                    ".gitignore") from None


def _shown(name):
    return name.encode("utf-8", "backslashreplace").decode()


def _starting_point(root):
    """What a task without a file scope found when it started. None where there is no commit to compare with."""
    from aek.environment_registry import git as run

    if not any((folder / ".git").exists() for folder in (root, *root.parents)):
        return None
    head = run(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}", accepted=(0, 1)).strip()
    return {"commit": head, "unfinished": _unfinished(root)} if head else None


def _is_code(name):
    """Anything but a report. Instructions that agents follow count as code, whatever their format."""
    from aek.plan_yes import OWN_FILES, OWN_FOLDERS

    path = PurePosixPath(name.casefold())
    if path.name in OWN_FILES or path.name == "skill.md" or not OWN_FOLDERS.isdisjoint(path.parts[:-1]):
        return True
    return path.suffix not in PROSE and path.name not in RECORDS


def _approved_code(task):
    """Commits of a task that takes code, once its review passed."""
    from aek import checks

    if contract := task.get("contract"):
        return [row.get("commit") for row in contract["completed"] if row["module"] == "implementation"]
    return [checks.submitted_commit(task)] if task["stage"] in {"RECORD", "COMPLETE"} else []


def _committed(root, start, known):
    """Files that commits since the start changed, and that are not as they were then."""
    from aek.environment_registry import git as run

    def exists(code):
        return run(root, "rev-parse", "--verify", "--quiet", f"{code}^{{commit}}", accepted=(0, 1, 128)).strip()

    options = ("--no-renames", "--ignore-submodules=none", "--name-only", "-z")
    base = [start["commit"]] if exists(start["commit"]) else []
    known = [f"^{code}" for code in dict.fromkeys([*base, *known]) if code and exists(code)]
    # For a merge, -c lists only files that differ from both sides.
    log = run(root, "-c", "log.showRoot=true", "log", "--no-show-signature", "-c", *options, "--format=%x01%H", "HEAD", *known,
              "--", timeout=60, limit=50_000_000, errors="surrogateescape")
    found, commit = {}, None
    for part in log.split("\0"):
        part = part.removeprefix("\n")
        if head := re.fullmatch(r"\x01([0-9a-f]{40,64})", part):
            commit = head[1]
        elif part:
            found.setdefault(part, commit)
    if base:
        differs = set(run(root, "diff", *options, *base, "HEAD", "--", timeout=60, limit=50_000_000,
                          errors="surrogateescape").split("\0"))
        found = {name: commit for name, commit in found.items() if name in differs}
    return found


def refuse_code(root, conn, task):
    """A task of a kind that takes no code can't carry any, because nobody approves or tests it there."""
    contract = task["contract"]
    start = contract.get("started")
    if not start:
        return
    from aek.core import records
    from aek.merge import LANDED, MERGE
    from aek.plan_yes import main_branch

    ref, tip, _ = main_branch(root)
    known = [tip] if ref and ref.startswith("refs/remotes/") else []
    known += [code for row in records(conn, "workflow") if row["id"] != task["id"] for code in _approved_code(row)]
    known += [row["result"] for row in records(conn, MERGE) if row["state"] in LANDED]
    before, now = start["unfinished"], _unfinished(root)
    found = {}
    for name, commit in _committed(root, start, known).items():
        shown = _shown(name)
        # Someone may commit an edit that was there before the task. It is still the same edit.
        if shown in now or shown not in before or _mark(root / name) != before[shown]:
            found[shown] = f"in commit {commit[:12]}"
    found |= {name: "not committed" for name, mark in now.items() if before.get(name) != mark}
    files = [f"{name} ({where})" for name, where in sorted(found.items()) if _is_code(name)]
    if files:
        more = f" and {len(files) - SHOWN} more" if len(files) > SHOWN else ""
        raise Error(
            f"{', '.join(files[:SHOWN])}{more} changed since this {current(contract)} task began. This kind hands in a record and "
            "takes no code, so nobody would approve, test or review it. For the code, start a task without a module: "
            "aek workflow start NAME --objective TEXT --criterion TEXT. Hand in this record from the starting commit "
            f"{start['commit'][:12]}, with those files out of the way")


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
            and set(contract["files"]) <= set(previous_contract.get("planned_files", []))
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
        relevant |= set(policy["integrations_only_when_named"])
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
    return {
        "project": contract["project"], "task": task["id"], "objective": task["objective"],
        "criteria": task["criteria"], "module": module, "stage": task["stage"],
        "contract": contract, "policy": policy, "artifacts": pins,
        "orientation": knowledge.brief(cfg, conn, level=1)["snapshot"],
        "integrations": readiness, "resource_enforcement": "advisory-only",
        "source_fallback": "Use aek intelligence query TERM --backend native for scoped source",
    }
