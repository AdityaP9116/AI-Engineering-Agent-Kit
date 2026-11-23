"""Compare routing policies on identical synthetic engineering constraints."""

import json
import platform
import sqlite3
import tempfile
from functools import partial
from pathlib import Path
from statistics import median
from time import perf_counter

from aek import environment_registry as env
from aek import orchestration, routing
from aek import orchestration_models as models
from aek.core import now, put

PROJECT = "routing-comparison"
CURRENT = {"host": "codex", "model": "standard", "environment": "local"}
STANDARD = {"id": "standard", "provider": "openai", "tier": "STANDARD", "efforts": ["low", "medium"],
            "tools": [], "context": 12_000, "available": True, "billing": "included"}
ADVANCED = STANDARD | {"id": "advanced", "tier": "ADVANCED", "efforts": ["medium", "high"]}
CLAUDE = ADVANCED | {"id": "analysis", "provider": "anthropic"}
GPU = {"os": "linux", "kind": "wsl", "gpu_compute": "8.6", "gpu_mib": 2048, "tools": ["nvcc"]}
WORK = {"purpose": "independent-review", "role": "Numerical Correctness Reviewer",
        "objective": "Independently derive the fixture invariant", "why": "Independent derivation can falsify the result",
        "context_tokens": 280}
HIGH = {"complexity": 3, "independent_specialties": ["domain reviewer"]}
NO_INPUT = {"task_id": "fixture", "current": CURRENT}
RECORDS = (STANDARD, ADVANCED, CLAUDE)


def scenarios():
    local = {("standard", "local")}
    advanced = {("advanced", "local"), ("analysis", "local"), ("advanced", "gpu")}
    gpu = {("advanced", "gpu")}
    return [
        ("mechanical", {"category": "mechanical", "complexity": 1}, {}, None, set(), ""),
        ("python", {"domain": "python"}, {"tools": ["python"]}, None, local, ""),
        ("test-debug", {"category": "debugging", "risk": 2}, {}, None, local, ""),
        ("cuda-correctness", HIGH | {"domain": "cuda", "verification": "numerical"},
         GPU, WORK | {"requirements": GPU}, gpu, "specialist"),
        ("kernel-performance", HIGH | {"domain": "cuda"}, GPU, None, gpu, ""),
        ("mri-experiment", HIGH | {"category": "research", "verification": "reproducibility"},
         {"provider": "claude", "tools": ["python"]}, None, {("analysis", "local")}, ""),
        ("semiconductor", HIGH | {"domain": "rtl"}, {"integrations": ["spice"]}, None,
         {("advanced", "gpu")}, ""),
        ("robotics", HIGH | {"domain": "robotics"}, GPU, None, gpu, ""),
        ("rtl", HIGH | {"domain": "rtl"}, {"integrations": ["rtl-simulator"]}, None,
         {("advanced", "gpu")}, ""),
        ("security-review", HIGH | {"category": "review", "verification": "security"}, {},
         WORK | {"role": "Security Reviewer"}, advanced, "specialist"),
        ("independent-deliverable", HIGH, {},
         WORK | {"purpose": "separate-deliverable", "scope": ["fixture.txt"], "requirements": {"write": True}},
         advanced, "specialist"),
        ("duplicate-deliverable", HIGH, {}, WORK | {"objective": "Implement the fixture"}, advanced, ""),
        ("missing-host", HIGH, {"provider": "claude"}, None, set(), "no-claude"),
        ("stale-placement", HIGH, {"tools": ["python"]}, None, set(), "stale"),
        ("unapproved-paid", HIGH, {}, None, set(), "paid-only"),
        ("contradictory-host-gpu", HIGH, GPU | {"provider": "codex"}, None, set(), "claude-gpu"),
        ("two-failures", {"category": "debugging", "previous_failures": 2}, {}, None, advanced, ""),
        ("over-budget", HIGH | {"context_tokens": 5000}, {}, WORK | {"context_tokens": 5000}, set(), ""),
    ]


def setup(conn, root, variant):
    conn.execute("CREATE TABLE records (kind TEXT, id TEXT, data TEXT, PRIMARY KEY(kind,id))")
    cfg = {"project": {"id": PROJECT, "mode": "balanced", "profile": "general", "providers": ["codex", "claude"]},
           "models": list(RECORDS) if variant != "paid-only" else [STANDARD, ADVANCED | {"billing": "additional"}]}
    put(conn, "workflow", "fixture", {
        "id": "fixture", "task": routing.task_profile({}), "stage": "EXECUTE", "objective": "Implement the fixture",
        "criteria": ["Review fixture output"], "failures": {}, "plan": {"steps": ["Inspect the synthetic fixture"]},
    })
    for key, os_name, kind in (("local", platform.system().lower(), env.active_kind()), ("gpu", "linux", "wsl")):
        peer = key == "gpu"
        hosts = ["codex"] if peer or variant == "no-claude" else ["codex", "claude"]
        if peer and variant == "claude-gpu":
            hosts = ["claude"]
        tools = {name: {"state": "callable", "version": "synthetic-1"} for name in ["git", "python", *hosts]}
        if peer:
            tools["nvcc"] = {"state": "callable", "version": "synthetic-1"}
        row = {"id": key, "project": PROJECT, "os": os_name, "kind": kind, "verified_at": now(),
               "resource_group": key, "tools": tools, "declarations": {},
               "repository": {"project": PROJECT, "identity": "a" * 64, "storage": "native",
                              "path": "/fixture/hardware" if peer else str(root), "read": True, "write": True},
               "gpus": [{"compute": "8.6", "total_mib": 8192, "used_mib": 1024}] if peer else [],
               "verification": {}}
        if variant == "stale":
            row["verified_at"] = "2020-01-01T00:00:00+00:00"
        if peer:
            for integration in ("spice", "rtl-simulator"):
                row["verification"][integration] = {"state": "live-verified", "at": now()}
        for model in cfg["models"]:
            host = "codex" if model["provider"] == "openai" else "claude"
            if host in hosts and (not peer or model["tier"] == "ADVANCED"):
                row["verification"][models.model_key(model, host, row)] = {
                    "state": "callable", "at": now(), "provenance": "synthetic-fixture",
                    "evidence": "Synthetic metadata only",
                }
        put(conn, env.KIND, key, row)
    return cfg


def legacy(cfg, task):
    profile = {key: val for key, val in task.items() if key not in {"domain", "verification"}}
    result = routing.recommend(profile, cfg["models"], "balanced", host="codex", current="standard")
    return {"pick": (result.get("model"), "local") if result.get("model") else None,
            "specialists": len(result["specialists"]), "deterministic": result["strategy"] == "deterministic",
            "explanation": False, "handoff_tokens_estimate": 0}


def model_only(cfg, task):
    analysis = models.analyze(task)
    choices = sorted((row for row in cfg["models"] if not models.constraints(row, analysis)),
                     key=lambda row: (row["id"] != "standard", row["provider"] != "openai", row["id"]))
    return {"pick": (choices[0]["id"], "local") if choices and not analysis["deterministic"] else None,
            "specialists": 0, "deterministic": analysis["deterministic"], "explanation": False,
            "handoff_tokens_estimate": 0}


def joint(root, cfg, conn, data):
    result = orchestration.decide(root, cfg, conn, data)
    selected = result["model"]["selected"]
    return {"pick": (selected["model"], selected["environment"]) if selected else None,
            "specialists": int(result["strategy"] == "reviewed-specialist-handoff"),
            "deterministic": result["strategy"] == "deterministic",
            "explanation": bool(result["model"]["why"] and result["authorization"]["delegation"]
                                and result["primary"]["reason"] and result["specialist"]["reason"]),
            "handoff_tokens_estimate": result["overhead"]["handoff_tokens_estimate"],
            "dispatches": result["overhead"]["dispatches"], "external_requests": result["overhead"]["requests"]}


def compare():
    rows = {}
    timings = {}
    with tempfile.TemporaryDirectory(prefix="aek-orchestration-fixture-") as tmp:
        root = Path(tmp).resolve()
        for name, task, workload, specialist, allowed, variant in scenarios():
            with sqlite3.connect(":memory:") as conn:
                cfg = setup(conn, root, variant)
                task_input = NO_INPUT | {"task": task, "requirements": workload}
                runs = {
                    "phase8": partial(legacy, cfg, task),
                    "model_only": partial(model_only, cfg, task),
                    "joint": partial(joint, root, cfg, conn, task_input),
                    "joint_specialist": partial(joint, root, cfg, conn, task_input | {"specialist": specialist}),
                }
                for policy, run in runs.items():
                    started = perf_counter()
                    value = run()
                    timings.setdefault(policy, []).append((perf_counter() - started) * 1000)
                    rows.setdefault(policy, []).append({
                        "scenario": name, **value,
                        "incorrect_model_or_environment": bool(value["pick"] and value["pick"] not in allowed),
                        "missed_eligible_pair": bool(allowed and value["pick"] is None),
                        "unnecessary_specialists": value["specialists"] if variant != "specialist" else 0,
                        "expected_specialist": variant == "specialist",
                        "classification_match": value["deterministic"] == (name == "mechanical"),
                    })
    metrics = {}
    for policy, values in rows.items():
        metrics[policy] = {name: sum(row[name] or 0 for row in values) for name in (
            "incorrect_model_or_environment", "missed_eligible_pair", "unnecessary_specialists",
            "classification_match", "explanation", "specialists", "handoff_tokens_estimate",
        )}
        metrics[policy] |= {"median_routing_ms": round(median(timings[policy]), 3),
                            "external_requests": sum(row.get("external_requests", 0) for row in values),
                            "dispatches": sum(row.get("dispatches", 0) for row in values)}
    final = rows["joint_specialist"]
    passed = all(not row["incorrect_model_or_environment"] and not row["missed_eligible_pair"]
                 and row["classification_match"] and row["explanation"]
                 and row["specialists"] == row["expected_specialist"]
                 and not row["dispatches"] and not row["external_requests"] for row in final)
    return {"passed": passed, "scenarios": len(final), "metrics": metrics, "details": rows,
            "evidence": "Synthetic recommendation accuracy only"}


if __name__ == "__main__":
    result = compare()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
