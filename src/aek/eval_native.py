"""Exact approval for a manual native benchmark. This module never launches agents."""

import platform

from aek import coordination, eval_tasks, orchestration_models, routing
from aek import environment_registry as env
from aek import eval_manifest as manifest
from aek.core import Error, get, identifier, now, put, require_public_text

KIND = "evaluation-native-plan"
ARMS = ("native-baseline", "aek-focused", "aek-full", "aek-specialist")
REQUIRED = {"suite", "case", "arm", "environment", "host", "model", "effort", "seed",
            "timeout_seconds", "permission_profile", "max_turns", "fresh_session", "network_approved"}


def _candidate(cfg, conn, data):
    host = data["host"]
    model_id = routing.model_id(data["model"])
    if host not in env.AGENTS or host not in cfg["project"]["providers"] or data["effort"] not in routing.EFFORTS:
        raise Error("Choose a project-enabled native host and a supported effort")
    selected = get(conn, env.KIND, identifier(data["environment"]))
    row = orchestration_models.configured(cfg, host, model_id)
    missing = []
    if not selected or selected["project"] != cfg["project"]["id"] or not env.fresh(selected):
        missing.append("Register a fresh environment observation for this project")
        return selected, None, missing
    observation = selected.get("repository", {})
    if (selected["os"] != platform.system().casefold() or selected["kind"] != env.active_kind()
            or observation.get("storage") != "native" or not observation.get("identity")):
        missing.append("Plan from the registered native environment and use a sibling disposable checkout")
    placement = env.rank([selected], cfg["project"]["id"], {"provider": host, "tools": ["git", "python"]},
                         coordination._resource_claims(conn), observation.get("identity"))
    missing.extend(placement["candidates"][0]["missing"])
    if not row or not row["available"] or row["billing"] != "included":
        missing.append("Configure included billing and exact native model capability")
        return selected, None, missing
    if data["effort"] not in row["efforts"]:
        missing.append("Select an effort supported by the exact model")
    access, evidence = orchestration_models.model_status(row, host, selected)
    if access not in {"authenticated", "exercised"}:
        missing.append("Record authenticated access to the exact model and host")
    return selected, evidence, missing


def preview(cfg, conn, key, data, approval):
    key = identifier(key)
    fields = set(data) if isinstance(data, dict) else set()
    if not REQUIRED <= fields <= REQUIRED | {"specialist_reason"}:
        raise Error("Specify the suite, case, arm, exact model, environment, budgets and trial permissions")
    require_public_text(data, "Native evaluation input")
    if data["arm"] not in ARMS:
        raise Error("Unknown native comparison arm")
    if data["arm"] == "aek-specialist":
        if cfg["project"]["mode"] == "economy":
            raise Error("Economy mode has no specialist capacity")
        env.bounded_text(data.get("specialist_reason"), "independent specialist purpose", 240)
    elif "specialist_reason" in data:
        raise Error("Specialist rationale belongs to the specialist arm")
    if data["fresh_session"] is not True or data["network_approved"] is not True:
        raise Error("Declare fresh isolated session history and reviewed network permission")
    env.bounded_text(data["permission_profile"], "reviewed host permission profile", 120)
    manifest.integer(data["seed"], 0, 2**32 - 1, "Seed")
    manifest.integer(data["timeout_seconds"], 1, 900, "Native time ceiling")
    manifest.integer(data["max_turns"], 1, 30, "Native turn ceiling")
    suite_id, case_id = identifier(data["suite"]), identifier(data["case"])
    suite, case = manifest.selection(suite_id, (case_id,))[0]
    if not case["native"]:
        raise Error("Native plans require a software case with a pinned starter")
    target, observation, missing = _candidate(cfg, conn, data)
    if missing:
        if approval is not None:
            raise Error("Approval prerequisites are missing. Preview the native trial again")
        return {"id": key, "state": "blocked", "missing": missing, "model_calls": 0}
    starter, _ = eval_tasks.sources(case_id)
    inputs = manifest.fixture(case, data["seed"])
    from aek.eval_trial import initial_revision

    plan = {
        "schema": manifest.SCHEMA, "id": key, "project": cfg["project"]["id"], "level": 4,
        "evidence_class": manifest.LEVEL_NAMES[4], "suite_version": suite["version"],
        "case_version": case["version"], "case_digest": manifest.fingerprint(case),
        "configuration": data, "environment_digest": manifest.fingerprint(target),
        "environment": {field: target[field] for field in ("id", "os", "kind", "resource_group", "verified_at")},
        "native_host_version": target["tools"][data["host"]]["version"],
        "model_evidence_at": observation["at"], "input_sha256": manifest.fingerprint(inputs),
        "initial_commit": initial_revision(inputs, starter), "write_scope": ["solution.py"],
        "reference_hashes": manifest.protocol(case), "limitations": "Public synthetic task with unknown training overlap",
    }
    digest = manifest.fingerprint(plan)
    if approval is None:
        return plan | {"digest": digest, "state": "preview", "model_calls": 0}
    if approval != digest:
        raise Error("Approve the exact current native trial digest")
    return put(conn, KIND, key, plan | {"digest": digest, "state": "approved-manual", "execution": "pending",
                                       "approved_at": now(), "model_calls": 0})


def starter(case, seed):
    if not case["native"]:
        raise Error("Only the software suite exposes an agent-visible starter")
    manifest.integer(seed, 0, 2**32 - 1, "Seed")
    source, _ = eval_tasks.sources(case["id"])
    inputs = manifest.fixture(case, seed)
    from aek.eval_trial import initial_revision

    return {"case": case["id"], "objective": case["objective"], "initial_commit": initial_revision(inputs, source),
            "files": {"solution.py": source, "input.json": manifest.raw(inputs).decode()},
            "scope": ["solution.py"], "deliverables": ["One patch against the starter"],
            "visibility": "Public synthetic starter. Grader data is kept separately."}
