"""Explicit execution discipline for AEK's scoped software implementation."""

from __future__ import annotations

import platform

from aek import environment_registry as env
from aek import skill_registry
from aek.core import Error, get, identifier, records

POLICY = "superpowers-native-or-degraded-v1"
NATIVE = "native-superpowers"
DEGRADED = "degraded-offline"
UPSTREAM = "https://github.com/obra/superpowers"


def policy():
    return {
        "id": POLICY, "applies_to": "scoped-software-implementation",
        "native": NATIVE, "fallback": DEGRADED,
        "preflight": "aek integrations --project [--environment ENV]",
        "plan_field": "execution_discipline", "submission_field": "discipline_evidence",
        "independent_verification": "not-performed",
    }


def readiness(root, cfg, conn, environment=None):
    """A current native observation makes a lane eligible, never proves skill use."""
    project = cfg["project"]
    candidate = get(conn, skill_registry.KIND, "superpowers")
    official = bool(
        candidate and candidate["source_type"] == "plugin" and not candidate["latest"]
        and (candidate["upstream"] or "").rstrip("/").removesuffix(".git").casefold() == UPSTREAM
    )
    observations = skill_registry.latest_observations(conn) if official else {}
    host = platform.system().lower(), env.active_kind()
    targets = [
        target for target in records(conn, env.KIND)
        if (environment is None or target["id"] == environment)
        and (target["os"], target["kind"]) == host
        and target["repository"].get("project") == project["id"]
        and target["repository"].get("path") == str(root)
        and target["repository"].get("identity")
        and target["repository"].get("git_common")
    ]
    try:
        repo = env.repository(root, project["id"]) if targets else {}
    except (Error, OSError):
        repo = {}
    rows = []
    for target in targets:
        if any(target["repository"][field] != repo.get(field) for field in ("identity", "git_common")):
            continue
        for provider in project["providers"]:
            note = observations.get(("superpowers", provider, target["id"])) if (
                candidate and provider in candidate["providers"]
            ) else None
            state = target["integrations"].get("superpowers", "unverified")
            if not env.fresh(target):
                reason = "environment-observation-stale"
            elif note is None:
                reason = "provider-specific-discovery-not-recorded"
            elif not env.fresh({"verified_at": note["at"]}):
                reason = "discovery-observation-stale"
            elif note["state"] not in {"discoverable", "callable"} or state in {
                "blocked", "not-installed", "unsupported",
            }:
                reason = "native-discovery-unconfirmed-or-blocked"
            else:
                reason = None
            rows.append({
                "provider": provider, "environment": target["id"], "environment_status": state,
                "lane": DEGRADED if reason else NATIVE, "reason": reason,
                "observation": note["id"] if note else None, "observed_at": note["at"] if note else None,
                "revision": note["revision"] if note else None,
                "provenance": "operator-attested native discovery" if note else None,
                "behavioral_verification": "not-performed",
            })
    return policy() | {
        "default": NATIVE if any(row["lane"] == NATIVE for row in rows) else DEGRADED,
        "reason": None if rows else "no-matching-current-checkout-environment",
        "hosts": rows,
    }


def select(root, cfg, conn, data):
    if not isinstance(data, dict) or set(data) - {"lane", "provider", "environment", "reason"}:
        raise Error("Implementation plan requires an explicit execution_discipline lane")
    lane, provider, environment = (data.get(key) for key in ("lane", "provider", "environment"))
    if lane not in (NATIVE, DEGRADED):
        raise Error("Use native-superpowers or degraded-offline for execution_discipline.lane")
    if (provider is None) != (environment is None):
        raise Error("Name both the provider and environment, or neither for an offline shell")
    if environment is not None:
        identifier(environment)
        if provider not in cfg["project"]["providers"]:
            raise Error("Use a provider configured for this project")
    hosts = readiness(root, cfg, conn, environment)["hosts"]
    if provider is not None:
        hosts = [row for row in hosts if row["provider"] == provider]
        if not hosts:
            raise Error("Select an environment for the current checkout")
    native = next((row for row in hosts if row["lane"] == NATIVE), None)
    if lane == NATIVE:
        if not native or provider is None:
            raise Error("Native Superpowers requires current provider-specific discovery in the selected environment")
        if "reason" in data:
            raise Error("A fallback reason belongs only to the degraded-offline lane")
        return {key: native[key] for key in ("lane", "provider", "environment", "observation", "revision")}
    if native:
        raise Error("Native Superpowers is discoverable for the selected scope; use the native lane")
    reason = env.bounded_text(data.get("reason"), "degraded-offline reason", 320)
    return {"lane": lane, "provider": provider, "environment": environment, "reason": reason}


def submission(root, cfg, conn, selection, evidence):
    if selection["lane"] == NATIVE:
        updated = select(root, cfg, conn, {key: selection[key] for key in ("lane", "provider", "environment")})
        if updated != selection:
            raise Error("Native Superpowers observation changed since planning; replan before submission")
    evidence = env.bounded_text(evidence, "execution discipline evidence", 500)
    return {"lane": selection["lane"], "evidence": evidence,
            "provenance": "operator-attested", "independent_verification": "not-performed"}
