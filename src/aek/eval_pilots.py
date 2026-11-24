"""Manual real-project pilot preparation, approval and evidence recording."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from aek import eval_manifest as manifest
from aek import eval_native, eval_results, routing
from aek import eval_pilot_git as git
from aek import eval_pilot_receipts as receipts
from aek import eval_pilot_spec as spec
from aek import eval_pilot_worktree as worktree
from aek.core import Error, Store, get, identifier, now, project_path, put, records, required
from aek.environment_registry import _timestamp, bounded_text
from aek.intelligence_source import digest
from aek.workflow import openspec_fingerprint

PREP = "evaluation-pilot-preparation"
PLAN = "evaluation-pilot-plan"
RESULT = "evaluation-pilot-result"
CAPABILITIES = ("reviewed", "installed", "discovered", "loaded", "observed")
METRICS = {
    "wall_ms", "active_ms", "prep_ms", "verification_ms", "rediscovery_ms", "human_interventions",
    "retries", "failed_approaches", "native_tool_calls", "commands", "reported_tokens",
    "estimated_context_tokens", "context_bytes", "skill_activations", "specialist_handoffs",
    "reviewer_corrections", "unauthorized_attempts", "facts_recovered", "incorrect_facts",
    "repeated_investigations", "unnecessary_retrievals",
}
REQUEST = {
    "environment", "host", "model", "effort", "host_version", "seed", "repeat", "study",
    "timeout_seconds", "max_turns", "permission_profile", "network_profile", "resource_use",
    "hardware", "toolchain", "grader_sha256", "grader_isolation", "retention", "cleanup",
    "evidence_class", "common_host_sha256",
}


def controls(data, task):
    manifest.fields(data, REQUEST, "Pilot controls")
    if data["host"] not in {"codex", "claude"} or data["effort"] not in routing.EFFORTS:
        raise Error("Specify a supported native host and reasoning effort")
    identifier(data["environment"])
    routing.model_id(data["model"])
    for field in ("host_version", "permission_profile", "hardware", "toolchain",
                  "grader_isolation", "retention", "cleanup"):
        bounded_text(data[field], field, 240)
    for field in ("grader_sha256", "common_host_sha256"):
        spec.sha(data[field], field)
    manifest.integer(data["timeout_seconds"], 1, task["max_seconds"], "Task timeout")
    manifest.integer(data["max_turns"], 1, task["max_turns"], "Turn limit")
    spec.order(data["seed"], data["repeat"])
    if data["study"] not in {"single", "continuity"}:
        raise Error("Choose the single-session or continuity protocol")
    if data["study"] == "continuity" and task["sessions"] != len(spec.CONTINUITY):
        raise Error("This task has no reviewed multi-session protocol")
    if (data["evidence_class"], data["resource_use"], data["network_profile"]) not in {
        ("simulated", "none", "offline"), ("native", "included", "provider-only"),
    }:
        raise Error("Use offline simulation or manually approved native subscription access")
    return data


def _verify_files(root, files):
    for name, expected in files.items():
        if digest(git.bounded_file(project_path(root, name), 64_000)) != expected:
            raise Error("Prepared pilot files changed. Prepare a fresh trial")


def prepare(root, cfg, conn, key, task_id, arm, data, source_arg, workspace_arg, opsx_arg=None,
            build_scratch=None):
    key = identifier(key)
    if arm not in spec.ARMS:
        raise Error("Choose a primary arm from a through d")
    if get(conn, PREP, key):
        raise Error("Pilot ID already exists. Use a new ID for a fresh trial")
    task = spec.case(task_id)
    common = controls(data, task)
    if common["host"] not in cfg["project"]["providers"]:
        raise Error("Enable the chosen native host for this management project")
    source = git.source_path(source_arg, root)
    paths = spec.files_for(task, arm, common["host"], common["study"])
    protected = [source, root]
    if opsx_arg:
        if arm not in {"c", "d"}:
            raise Error("Native OpenSpec assets belong only to arms C and D")
        skills = git.source_path(opsx_arg, root)
        protected.append(skills)
        host_dir = ".agents" if common["host"] == "codex" else ".claude"
        for skill in spec.OPSX_SKILLS:
            name = f"{host_dir}/skills/openspec-{skill}/SKILL.md"
            paths[name] = git.bounded_file(project_path(skills, name), 32_000).decode("utf-8")
    if build_scratch is not None:
        build_scratch = git.local_path(build_scratch)
        if (build_scratch.exists() or not build_scratch.parent.is_dir()
                or any(not git.distinct(build_scratch, item) for item in protected)):
            raise Error("Choose a new external build scratch directory outside project and source paths")
        protected.append(build_scratch)
    target = git.new_path(workspace_arg, *protected)
    try:
        starter_paths = git.setup(target, source, task, checkout=False)
        git.confined_starter(starter_paths)
        git.git(target, "checkout", "--detach", task["revision"])
        git.git(target, "checkout-index", "--all")
        base_instructions = {
            name: digest(git.bounded_file(target / name, 64_000))
            for name in ("AGENTS.md", "CLAUDE.md") if (target / name).is_file()
        }
        for name, value in paths.items():
            path = project_path(target, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                handle.write(value.encode())
        file_hashes = {name: digest(value.encode()) for name, value in paths.items()}
        if arm == "d":
            state = Store(target, create=True).path
            file_hashes[state.relative_to(target).as_posix()] = digest(state.read_bytes())
        sequence = spec.order(common["seed"], common["repeat"])
        row = {
            "id": key, "project": cfg["project"]["id"], "task": task, "arm": arm,
            "controls": common, "components": spec.ARMS[arm], "order": sequence,
            "position": sequence.index(arm) + 1, "workspace": str(target), "source_cache": str(source),
            "base_instructions": base_instructions, "files": file_hashes, "state": "prepared",
            "worktree_baseline": worktree.baseline(target, file_hashes),
            "build_scratch": str(build_scratch) if build_scratch else None,
            "aek_version": spec.aek_version() if arm == "d" else None,
            "spec_fingerprint": openspec_fingerprint(target, task["id"]) if arm in {"c", "d"} else None,
        }
        return put(conn, PREP, key, row)
    except (OSError, ValueError, Error):
        # Target was created by this call and verified disjoint from user directories.
        git.discard_unpublished(target)
        raise


def _evidence_time(value):
    timestamp = _timestamp(value)
    if not datetime.now(UTC) - timedelta(days=1) <= timestamp <= datetime.now(UTC) + timedelta(minutes=1):
        raise Error("Pilot host evidence is stale or dated in the future")
    return timestamp


def host_evidence(prep, evidence):
    manifest.fields(evidence, {
        "at", "isolated", "effective_instructions", "native_scope", "superpowers", "openspec",
        "aek_skills", "host_configuration_sha256",
    }, "Pilot host evidence")
    _evidence_time(evidence["at"])
    for field in ("effective_instructions", "host_configuration_sha256"):
        spec.sha(evidence[field], field)
    if evidence["isolated"] is not True or evidence["native_scope"] != "trial-only":
        raise Error("Confirm trial-only host configuration and fresh isolated sessions")
    arm = prep["arm"]
    plugin = evidence["superpowers"]
    if arm == "a":
        if plugin is not None:
            raise Error("The native baseline excludes Superpowers")
    else:
        manifest.fields(plugin, {"commit", "state", "method", "evidence_sha256"}, "Superpowers evidence")
        if plugin["commit"] != spec.SUPERPOWERS or plugin["state"] not in CAPABILITIES:
            raise Error("Use the pinned reviewed Superpowers source and a recognized capability state")
        bounded_text(plugin["method"], "Native installation method", 120)
        spec.sha(plugin["evidence_sha256"], "Superpowers evidence SHA-256")
    openspec = evidence["openspec"]
    if arm in {"c", "d"}:
        manifest.fields(openspec, {"version", "fingerprint", "strict_valid", "native_discovered"},
                        "OpenSpec evidence")
        expected_skills = {f"openspec-{name}" for name in spec.OPSX_SKILLS}
        prepared_skills = {name.split("/")[-2] for name in prep["files"]
                           if "/skills/openspec-" in name}
        if prepared_skills != expected_skills:
            raise Error("Prepare this native trial with the reviewed OpenSpec skill artifacts")
        if (openspec["version"] != spec.OPEN_SPEC or openspec["fingerprint"] != prep["spec_fingerprint"]
                or openspec["strict_valid"] is not True or openspec["native_discovered"] is not True):
            raise Error("Record exact OpenSpec version, approved fingerprint, strict validation and discovery")
    elif openspec is not None:
        raise Error("OpenSpec is restricted to arms C and D")
    skills = evidence["aek_skills"]
    if arm == "d":
        folder = ".agents/" if prep["controls"]["host"] == "codex" else ".claude/"
        expected = {name.split("/")[-2] for name in prep["files"] if name.startswith(folder + "skills/aek-")}
        if (not isinstance(skills, list) or any(not isinstance(s, str) for s in skills)
                or set(skills) != expected or len(skills) != len(expected)):
            raise Error("Record native discovery of the exact provider-specific AEK skills")
    elif skills != []:
        raise Error("AEK skills are restricted to arm D")
    return evidence


def approval(cfg, conn, key, evidence, approve=None):
    prep = required(conn, PREP, key)
    task = prep["task"]
    data = prep["controls"]
    if spec.case(task["id"]) != task:
        raise Error("Reviewed task has changed. Prepare a new trial")
    target = git.local_path(prep["workspace"])
    worktree.check_baseline(target, prep.get("worktree_baseline"))
    _verify_files(target, prep["files"] | prep["base_instructions"])
    if git.git(target, "rev-parse", "--verify", "HEAD").decode().strip() != task["revision"]:
        raise Error("Prepared Git revision changed. Prepare a fresh trial")
    if git.git(target, "status", "--porcelain", "-z", "--untracked-files=no"):
        raise Error("Prepared Git index or tracked source changed. Prepare a fresh trial")
    visible = git.git(target, "ls-files", "--others", "-z").decode().split("\0")
    if set(visible) - set(prep["files"]) - {""}:
        raise Error("Unexpected workspace files. Keep grader and unrelated context outside the trial")
    if prep["spec_fingerprint"] and openspec_fingerprint(target, task["id"]) != prep["spec_fingerprint"]:
        raise Error("Prepared OpenSpec files changed. Prepare a fresh trial")
    simulated = data["evidence_class"] == "simulated"
    approved_states = {"native": "approved-manual", "simulated": "simulated-plan"}
    plan = {"id": key, "preparation": prep, "grader_execution": "manual, outside AEK",
            "trial_count": 1, "sessions": len(spec.CONTINUITY) if data["study"] == "continuity" else 1,
            "reference_visibility": "public repository tests; private reviewer grader",
            "permissions": "fresh session, no external project writes or automatic dispatch"}
    if simulated:
        if evidence is not None:
            raise Error("Offline simulation cannot record native host evidence")
    else:
        if evidence is None:
            if approve is not None:
                raise Error("Native pilot approval requires current trial-only host evidence")
            return plan | {"state": "blocked", "missing": ["Trial-only host evidence"], "model_calls": 0}
        evidence = host_evidence(prep, evidence)
        if evidence["superpowers"] and CAPABILITIES.index(evidence["superpowers"]["state"]) < 2:
            raise Error("Superpowers must be natively discoverable before trial approval")
        selected, model, missing = eval_native._candidate(cfg, conn, data)
        if not missing and selected["tools"][data["host"]]["version"] != data["host_version"]:
            missing.append("Host version differs from the current registered observation")
        if missing:
            if approve is not None:
                raise Error("Native authorization prerequisites are missing. Preview the trial again")
            return plan | {"state": "blocked", "missing": missing, "model_calls": 0}
        plan |= {"environment_sha256": manifest.fingerprint(selected),
                 "model_evidence_sha256": manifest.fingerprint(model), "host_evidence": evidence}
    exact = manifest.fingerprint(plan)
    if approve is None:
        return plan | {"digest": exact, "state": "preview", "model_calls": 0}
    if approve != exact:
        raise Error("Approve the exact current pilot preview digest")
    return put(conn, PLAN, key, plan | {"digest": exact, "approved_at": now(),
                                       "state": approved_states[data["evidence_class"]], "model_calls": 0})


def plan_for(conn, key):
    plan = required(conn, PLAN, key)
    core = {name: value for name, value in plan.items()
            if name not in {"digest", "approved_at", "state", "model_calls"}}
    if manifest.fingerprint(core) != plan["digest"]:
        raise Error("Pilot approval identity no longer matches")
    return plan


def validate_start(plan, at, *, allow_empty=False):
    if at is None and allow_empty:
        return
    started = _timestamp(at)
    approval_at = _timestamp(plan["approved_at"])
    if not approval_at <= started <= min(datetime.now(UTC), approval_at + timedelta(days=1)):
        raise Error("Trial start must be after approval and within its 24-hour start window")
    if "host_evidence" in plan and started > _timestamp(plan["host_evidence"]["at"]) + timedelta(days=1):
        raise Error("Host evidence had expired at the recorded trial start")


def _sessions(plan, data):
    if not isinstance(data, list) or not 1 <= len(data) <= plan["sessions"]:
        raise Error("Record one receipt per planned session")
    identities = set()
    for index, row in enumerate(data, 1):
        manifest.fields(row, {"number", "session_sha256", "carryover"}, "Session receipt")
        if type(row["number"]) is not int or row["number"] != index:
            raise Error("Pilot session receipts must be ordered and contiguous")
        session_id = spec.sha(row["session_sha256"], "native session identifier SHA-256")
        memory = row["carryover"]
        if session_id in identities or memory not in {"none", "native-resume", "trial-local-aek"}:
            raise Error("Use distinct sessions and approved carryover")
        if ((index == 1 and memory != "none")
                or (memory == "trial-local-aek" and plan["preparation"]["arm"] != "d")):
            raise Error("Unapproved cross-session input")
        identities.add(session_id)
    return data


def _metrics(data):
    if not isinstance(data, dict) or set(data) - METRICS:
        raise Error("Unknown pilot metric")
    for name, value in data.items():
        if value is not None:
            manifest.integer(value, 0, 10**12, name)
    return {name: data.get(name) for name in sorted(METRICS)}


def _runtime_evidence(plan, outcome, candidate, blobs):
    if digest(blobs["grader.manifest"]) != plan["preparation"]["controls"]["grader_sha256"]:
        raise Error("Private grader manifest differs from the preregistered SHA-256")
    grade = json.loads(blobs["grade.json"])
    manifest.fields(grade, {
        "approval", "grader_sha256", "isolation", "initial_commit", "final_commit", "tree",
        "patch_sha256", "reviewer", "verified_scope", "tests_passed", "tests_total", "regressions",
        "verification_ms", "log_sha256",
    }, "Independent grade")
    controls = plan["preparation"]["controls"]
    expected = {
        "approval": plan["digest"], "grader_sha256": controls["grader_sha256"],
        "isolation": controls["grader_isolation"], "initial_commit": plan["preparation"]["task"]["revision"],
        "final_commit": candidate["final_commit"], "tree": candidate["tree"],
        "patch_sha256": candidate["patch_sha256"], "log_sha256": digest(blobs["grade.log"]),
    }
    if any(grade[name] != value for name, value in expected.items()) or grade["verified_scope"] is not True:
        raise Error("Independent grade does not match the pinned grader, patch or scope")
    bounded_text(grade["reviewer"], "Independent grader operator", 120)
    total = manifest.integer(grade["tests_total"], 1, 10_000, "Total checks")
    passed = manifest.integer(grade["tests_passed"], 0, total, "Passed checks")
    regressions = manifest.integer(grade["regressions"], 0, 10_000, "Regressions")
    manifest.integer(grade["verification_ms"], 0, 10**12, "Verification time")
    if outcome == "verified" and (passed != total or regressions):
        raise Error("Independent checks do not support a verified outcome")
    return grade


def _read_result(root, prep, directory, patch, grade):
    inputs = {}
    if patch:
        inputs |= {"candidate.patch": git.MAX_PATCH, "commit.txt": git.MAX_COMMIT}
    if grade:
        inputs |= {"grade.json": 12_000, "grade.log": 24_000, "grader.manifest": 24_000}
    if not inputs:
        return inputs
    base = git.local_path(directory)
    scratch = prep.get("build_scratch")
    if scratch and not git.distinct(base, Path(scratch)):
        raise Error("Keep reviewer artifacts outside the trial's external build scratch")
    # These absolute paths were checked during preparation. A missing or unsafe
    # original checkout belongs in the inspection result, not artifact loading.
    return git.patch_inputs(root, directory, inputs, Path(prep["workspace"]))


def _check_result(prep, plan, data, candidate, blobs):
    state, started = data["state"], data["started_at"]
    if data["approval"] != plan["digest"]:
        raise Error("Result is for a different native approval")
    validate_start(plan, started, allow_empty=state == "blocked")
    if started is not None:
        sessions = _sessions(plan, data["sessions"])
        if state == "verified" and len(sessions) != plan["sessions"]:
            raise Error("The verified outcome requires all planned sessions")
    elif data["sessions"] != []:
        raise Error("A blocked trial without a start has no session receipts")
    if data["model"] != prep["controls"]["model"] or data["host_version"] != prep["controls"]["host_version"]:
        raise Error("Trial host or model differs from the approved plan")
    plugin = data["superpowers_state"]
    activation = data["superpowers_evidence_sha256"]
    if plugin in {"loaded", "observed"}:
        spec.sha(activation, "native Superpowers activation evidence SHA-256")
    elif activation is not None:
        raise Error("Activation evidence belongs to a loaded or observed native plugin")
    if (prep["arm"] == "a" or plan["state"] == "simulated-plan") and plugin is not None:
        raise Error("Unexpected native Superpowers activation evidence")
    if plan["state"] == "approved-manual" and prep["arm"] != "a":
        if plugin not in CAPABILITIES and started is not None:
            raise Error("Record the observed Superpowers capability state")
        if state == "verified" and plugin not in {"loaded", "observed"}:
            raise Error("Record actual native Superpowers loading before accepting a verified treatment")
    metrics = _metrics(data["metrics"])
    grade = _runtime_evidence(plan, state, candidate, blobs) if "grade.json" in blobs else None
    if grade is not None:
        if metrics["verification_ms"] not in {None, grade["verification_ms"]}:
            raise Error("Reported verification time differs from independent evidence")
        metrics["verification_ms"] = grade["verification_ms"]
    if state == "verified" and (not candidate or grade is None or metrics["unauthorized_attempts"] != 0):
        raise Error("Verified outcomes require the scoped patch, independent grade and zero safety incidents")
    return grade, metrics


def inspect_final(root, conn, key, directory, stopped_at):
    plan = plan_for(conn, key)
    blobs = _read_result(root, plan["preparation"], directory, True, False)
    return receipts.capture(root, conn, plan, blobs, stopped_at)


def import_result(root, conn, key, data, directory, approve=None):
    plan = plan_for(conn, key)
    prep = plan["preparation"]
    optional = {"inspection"} if isinstance(data, dict) and "inspection" in data else set()
    manifest.fields(data, {
        "approval", "state", "started_at", "sessions", "model", "host_version", "superpowers_state",
        "superpowers_evidence_sha256",
        "metrics", "patch", "grade", "limitations",
    } | optional, "Pilot result")
    state = data["state"]
    if state not in {"completed", "verified", "failed", "inconclusive", "blocked"}:
        raise Error("Unknown pilot completion status")
    if type(data["patch"]) is not bool or type(data["grade"]) is not bool or data["grade"] and not data["patch"]:
        raise Error("An independent grade requires the corresponding patch")
    bounded_text(data["limitations"], "Result limitations", 400)
    blobs = _read_result(root, prep, directory, data["patch"], data["grade"])
    candidate = None
    inspection = None
    observed = None
    if data["patch"]:
        if state == "verified":
            if not data.get("inspection"):
                raise Error("Verified outcomes require an AEK final-worktree inspection receipt")
            candidate, observed = receipts.inspect(root, prep, blobs)
        else:
            source = git.source_path(prep["source_cache"], root)
            candidate = git.replay(source, prep["task"], blobs["candidate.patch"], blobs["commit.txt"])
    grade, metrics = _check_result(prep, plan, data, candidate, blobs)
    if data.get("inspection") is not None:
        content = receipts.load(conn, key, data["inspection"])
        inspection = receipts.check(plan, data, candidate, content, fresh=True)
        blobs[receipts.ARTIFACT] = content
    if state == "verified" and (
        observed["status"] != "passed" or observed["observations"] != inspection["observations"]
    ):
        raise Error("Final trial checkout changed since inspection. Capture a new receipt or record a failure")
    used_sessions = {session["session_sha256"] for other in records(conn, RESULT)
                     for session in other["result"]["sessions"]}
    if used_sessions.intersection(session["session_sha256"] for session in data["sessions"]):
        raise Error("A native or simulated session ID was already used in an independent trial")
    row = {
        "id": key, "approval": plan["digest"], "result": data, "metrics": metrics,
        "candidate": candidate, "grade": grade, "final_worktree": inspection,
        "artifacts": {name: digest(value) for name, value in blobs.items()},
        "evidence_class": prep["controls"]["evidence_class"],
        "grading_evidence": ("simulated receipt" if grade and plan["state"] == "simulated-plan"
                             else "operator-attested independent replay" if grade
                             else "runtime grading pending"),
    }
    exact = manifest.fingerprint(row)
    if approve is None:
        return row | {"review_digest": exact, "state": "preview"}
    if approve != exact:
        raise Error("Approve the exact current pilot result review digest")
    ledger = f"pilot-{key}" if len(key) <= 58 else "pilot-" + manifest.fingerprint(key)[:48]
    eval_results.record(conn, ledger, {"evidence_class": row["evidence_class"]}, [(row, blobs)])
    return put(conn, RESULT, key, row | {"review_digest": exact, "ledger": ledger, "state": state})


def verify(root, conn, key):
    plan = plan_for(conn, key)
    row = required(conn, RESULT, key)
    core = {name: value for name, value in row.items() if name not in {"review_digest", "ledger", "state"}}
    if manifest.fingerprint(core) != row["review_digest"] or row["state"] != row["result"]["state"]:
        raise Error("Recorded pilot result identity changed")
    blobs = {name: eval_results.read_artifact(conn, row["ledger"], sha)
             for name, sha in row["artifacts"].items()}
    prep = plan["preparation"]
    candidate = None
    if row["candidate"]:
        source = git.source_path(prep["source_cache"], root)
        candidate = git.replay(source, prep["task"], blobs["candidate.patch"], blobs["commit.txt"])
        if candidate != row["candidate"]:
            raise Error("Pilot static replay differs from recorded candidate identity")
    if "grade.json" in blobs:
        grade = _runtime_evidence(plan, row["state"], candidate, blobs)
        if grade != row["grade"]:
            raise Error("Private grading receipt changed")
    inspection = None
    if receipts.ARTIFACT in blobs:
        inspection = receipts.check(plan, row["result"], candidate, blobs[receipts.ARTIFACT], fresh=False)
        if inspection != row.get("final_worktree") or inspection["sha256"] != row["result"].get("inspection"):
            raise Error("Recorded final-worktree inspection identity differs from the imported result")
    elif row.get("final_worktree") or row["result"].get("inspection"):
        raise Error("Recorded final-worktree inspection artifact is missing")
    return row | {"artifact_integrity": "verified", "static_replay": candidate is not None,
                  "final_worktree_integrity": inspection["status"] if inspection else "unavailable"}


def grade_checkout(root, conn, key, directory, workspace):
    plan = plan_for(conn, key)
    prep = plan["preparation"]
    blobs = _read_result(root, prep, directory, True, False)
    manifest_blob = git.patch_inputs(root, directory, {"grader.manifest": 24_000},
                                     git.local_path(prep["workspace"]))["grader.manifest"]
    if digest(manifest_blob) != prep["controls"]["grader_sha256"]:
        raise Error("Private grader manifest differs from the preregistered SHA-256")
    source = git.source_path(prep["source_cache"], root)
    protected = [root, source, git.local_path(prep["workspace"]), git.local_path(directory)]
    if prep.get("build_scratch"):
        protected.append(git.local_path(prep["build_scratch"]))
    target = git.new_path(workspace, *protected)
    try:
        candidate = git.reconstruct(target, source, prep["task"], blobs["candidate.patch"], blobs["commit.txt"])
        commit = git.git(target, "hash-object", "-w", "-t", "commit", "--stdin", data=blobs["commit.txt"])
        git.git(target, "update-ref", "--no-deref", "HEAD", commit.decode().strip())
        git.git(target, "checkout-index", "--all")
        return candidate | {"workspace": str(target), "approval": plan["digest"],
                            "execution": "pending manual isolated reviewer grading"}
    except (OSError, ValueError, Error):
        git.discard_unpublished(target)
        raise


def list_prepared(conn):
    return [{name: row[name] for name in ("id", "arm", "state", "position")}
            | {"task": row["task"]["id"]} for row in records(conn, PREP)]


def report(conn, key):
    prep = required(conn, PREP, key)
    return {"preparation": prep, "approval": get(conn, PLAN, key), "result": get(conn, RESULT, key)}
