"""Private skill registry, ordered discovery, staged authoring and evidence."""

from __future__ import annotations

import json
import platform
import re
from pathlib import Path, PurePosixPath
from typing import TypedDict

from aek import environment_registry as env
from aek import installation
from aek import skill_content as content
from aek.core import (
    LOCAL,
    PROFILES,
    Error,
    get,
    identifier,
    now,
    put,
    records,
    require_public_text,
    required,
)

KIND = "skill"
REVISION = "skill-revision"
INSTALL = "skill-installation"
OPERATION = "skill-operation"
OBSERVATION = "skill-observation"
TRIAL = "skill-trial"
DIRECTORY = f"{LOCAL}/skills"
PROVIDERS = ("codex", "claude")
SOURCE_TYPES = ("external", "project", "reusable", "native", "plugin")
SKILLS_CLI_RELEASE = "1.9.0"
DISCOVERY = re.compile(r"(?<![\w./-])([A-Za-z0-9_-]+/[A-Za-z0-9_.-]+)@([a-z0-9]+(?:-[a-z0-9]+)*)(?![\w-])")
DISCOVERY_URL = re.compile(r"https://(?:www\.)?skills\.sh/([A-Za-z0-9_-]+/[A-Za-z0-9_.-]+)/([a-z0-9-]+)")
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
WORDS = re.compile(r"[a-z0-9]+")
STOP = {"a", "an", "for", "the", "with", "and", "to", "how", "in", "of", "use", "skill", "skills"}


class Skill(TypedDict):
    id: str
    name: str
    description: str
    source_type: str
    upstream: str | None
    publisher: str | None
    format: str
    state: str
    latest: str | None
    updated_at: str


def _text(value, label, size=240):
    return env.bounded_text(value, label, size)


def _list(value, label, *, nonempty=False):
    if not isinstance(value, list) or len(value) > 16 or (nonempty and not value):
        raise Error(f"Expected a bounded list of {label}")
    items = [_text(item, label, 300) for item in value]
    if len(set(items)) != len(items):
        raise Error(f"Use unique {label}")
    return items


def _choices(value, allowed, name):
    items = _list(value, name, nonempty=True)
    if set(items) - set(allowed):
        raise Error(f"Unsupported {name}")
    return sorted(items)


def _manifest(data):
    return {
        "providers": _choices(data.get("providers", list(PROVIDERS)), PROVIDERS, "providers"),
        "environments": _choices(data.get("environments", ["windows", "linux"]), (*env.OS, "wsl"), "environments"),
        "profiles": _choices(data.get("profiles", list(PROFILES)), PROFILES, "profiles"),
        "tools": sorted(_list(data.get("tools", []), "required tools")),
        "integrations": sorted(_list(data.get("integrations", []), "required integrations")),
        "dependencies": sorted(_list(data.get("dependencies", []), "dependencies")),
        "activation": _list(data.get("activation", []), "activation conditions"),
        "permissions": _list(data.get("permissions", []), "permissions"),
    }


def canonical():
    defaults = set(installation.SHARED)
    installed = {profile: installation.installed_skills({"profile": profile}) for profile in PROFILES}
    for key in sorted(defaults | {name for group in PROFILES.values() for name in group}):
        profiles = [profile for profile in PROFILES if key in installed[profile]]
        raw = installation.asset(f"skills/{key}/SKILL.md")
        meta, body = content.frontmatter(raw)
        yield {
            "id": meta["name"], "name": meta["name"], "description": meta["description"],
            "source_type": "canonical", "format": "agent-skills", "state": "bundled",
            "upstream": "https://github.com/adityap9116/ai-engineering-agent-kit",
            "publisher": "AdityaP9116/AI-Engineering-Agent-Kit", "license": "MIT",
            "revision": content.sha(raw.encode()), "providers": list(PROVIDERS),
            "environments": ["windows", "linux"], "profiles": (
                list(PROFILES) if key in defaults else sorted(p for p in PROFILES if key in PROFILES[p])
            ),
            "activation": [], "tools": [], "integrations": [], "dependencies": [],
            "installation_scope": (
                "generated project" if len(profiles) == len(PROFILES)
                else f"generated project for {', '.join(profiles)}" if profiles else "on demand"
            ), "instruction_bytes": len(body.encode()),
        }


def identity(key):
    key = identifier(key)
    if key.startswith("aek-"):
        raise Error("The aek- namespace is reserved for bundled skills")
    return key


def _skill(key, name, description, source_type, upstream, *, latest=None, state="discovered"):
    return {
        "schema": 1, "id": key, "name": name, "description": description, "source_type": source_type,
        "format": "agent-skills" if source_type not in {"native", "plugin"} else "native-host",
        "state": state, "upstream": upstream, "publisher": upstream.removeprefix("https://github.com/") if upstream else None,
        "latest": latest, "updated_at": now(),
    }


def register(conn, key, data):
    key = identity(key)
    if set(data) - {"source_type", "name", "description", "upstream", "providers", "environments", "profiles", "tools",
                    "integrations", "dependencies", "activation", "permissions", "license", "version"}:
        raise Error("Unknown skill registration field")
    kind = data.get("source_type")
    if kind not in {"external", "native", "plugin"}:
        raise Error("Use external, native or plugin discovery metadata")
    name = identity(content.skill_name(data.get("name")))
    url = content.github(data["upstream"]) if data.get("upstream") else None
    if kind in {"external", "plugin"} and not url:
        raise Error("Provide the upstream GitHub repository for this candidate")
    meta = _manifest(data)
    for field in ("license", "version"):
        if data.get(field) is not None:
            meta[field] = _text(data[field], field)
    if any(row["name"] == name and row["upstream"] == url for row in records(conn, KIND)):
        raise Error("This skill name and publisher already have a registry identity")
    entry: Skill = _skill(key, name, _text(data.get("description"), "description", 1024), kind, url)
    return put(conn, KIND, key, entry | meta)


def read_source(root, source):
    if source["type"] == "git":
        return content.pinned(Path(source["checkout"]), source["directory"], source["commit"], source["upstream"])
    return content.local(root, source["directory"])


def inspect_candidate(root, conn, key, directory, *, repo=None, commit=None, data=None):
    key = identity(key)
    config = data or {}
    allowed = {"upstream", "providers", "environments", "profiles", "tools", "integrations", "dependencies",
               "activation", "permissions", "license", "license_evidence", "version", "scope", "cases"}
    if set(config) - allowed:
        raise Error("Unknown skill inspection field")
    previous = get(conn, KIND, key)
    if repo is not None:
        declared = config.get("upstream") or (previous or {}).get("upstream")
        source = {"type": "git", "checkout": str(repo), "directory": directory, "commit": commit,
                  "upstream": content.github(declared)}
        kind = "external"
    else:
        if commit or config.get("upstream"):
            raise Error("External revisions require an explicit Git checkout and full commit")
        scope = config.get("scope", "project")
        if scope not in {"project", "reusable"}:
            raise Error("Choose a project or reusable draft scope")
        source, kind = {"type": "local", "directory": directory}, scope
    files, executable = read_source(root, source)
    report = content.inspect(files, executable)
    name = identity(report["name"])
    if PurePosixPath(directory).name != name:
        raise Error("SKILL.md name must match its source directory")
    url = source.get("upstream")
    if previous and (previous["name"], previous["source_type"], previous["upstream"]) != (name, kind, url):
        raise Error("Skill ID is already bound to a different name or publisher")
    if any(r["id"] != key and r["name"] == name and r["upstream"] == url for r in records(conn, KIND)):
        raise Error("This skill name and publisher already have a registry identity")
    meta = _manifest(config)
    if set(meta["tools"]) - set(env.TOOLS):
        raise Error("Unknown tool requirement. Register unsupported dependencies for manual review")
    license_name = report["frontmatter"].get("license") or config.get("license")
    if license_name:
        license_name = _text(license_name, "license")
    license_evidence = config.get("license_evidence")
    if license_evidence:
        license_evidence = _text(license_evidence, "license evidence", 500)
    version = config.get("version") or report["frontmatter"].get("metadata", {}).get("version")
    if version:
        version = _text(version, "version")
    cases = config.get("cases", [])
    if not isinstance(cases, list) or len(cases) > 20:
        raise Error("Evaluation cases must be a bounded list")
    require_public_text(cases, "Evaluation cases")
    value = {
        "skill": key, "source": source, "source_type": kind, "upstream": url,
        "license": license_name, "license_evidence": license_evidence or (
            "SKILL.md frontmatter" if report["frontmatter"].get("license") else None
        ),
        "version": version, "evaluation_cases": cases, **meta, **report,
        "installation_scope": "project-local per provider and OS",
    }
    # Checkout location is private runtime data, independent of the reviewed source identity.
    pinned_source = {k: val for k, val in source.items() if k != "checkout"}
    revision = content.digest(value | {"source": pinned_source})
    revision_key = f"{key}/{revision}"
    existing = get(conn, REVISION, revision_key)
    if existing:
        if existing["source"] != source:
            raise Error("This inspected revision already uses a different local source location")
        return existing
    item = value | {"id": revision, "state": "inspected", "inspected_at": now(), "evaluation": None}
    put(conn, REVISION, revision_key, item)
    record = _skill(key, name, report["description"], kind, url, latest=revision, state="inspected")
    put(conn, KIND, key, record, replace=bool(previous))
    return item


def revision(conn, key, selected=None):
    skill = required(conn, KIND, identity(key))
    selected = selected or skill["latest"]
    if not isinstance(selected, str) or not re.fullmatch(r"[a-f0-9]{64}", selected):
        raise Error("Inspect a candidate or select an exact inspected revision digest")
    return required(conn, REVISION, f"{key}/{selected}")


def check_bytes(root, item):
    files, executable = read_source(root, item["source"])
    current = content.inspect(files, executable)
    if current["bundle"] != item["bundle"] or current["findings"] != item["findings"]:
        raise Error("Candidate content changed since inspection. Inspect and evaluate the new revision")
    return files


def discover_output(raw):
    if len(raw) > 120_000:
        raise Error("Discovery output exceeds 120 KB")
    plain = ANSI.sub("", raw)
    pairs = {(repo.lower(), name) for repo, name in DISCOVERY.findall(plain)}
    pairs |= {(repo.lower(), name) for repo, name in DISCOVERY_URL.findall(plain)}
    results = []
    for repo, name in sorted(pairs)[:50]:
        if len(name) > 64 or not content.NAME.fullmatch(name):
            continue
        url = content.github(f"https://github.com/{repo}")
        results.append({"name": name, "upstream": url, "publisher": repo, "source_type": "external",
                        "state": "discovered", "revision": None, "trust": "untrusted discovery"})
    return results


def words(text):
    return {w for w in WORDS.findall(text.casefold()) if w not in STOP}


def relevance(task, item):
    wanted = words(task)
    strong = wanted & words(item["name"])
    match = wanted & words(" ".join([item["description"], *item.get("activation", [])]))
    return len(strong) * 2 + len(match - strong)


def find(root, cfg, conn, task, *, provider=None, environment=None, external=None, public=None):
    from aek.skill_install import Availability

    task = _text(task, "skill search task", 400)
    availability = Availability(root, cfg, conn, provider=provider, environment=environment)
    catalog = list(canonical())
    managed, native, candidates = [], [], []
    for item in records(conn, KIND):
        if item["latest"]:
            for release in availability.releases(item):
                rev = revision(conn, item["id"], release)
                row = item | {key: rev[key] for key in (
                    "description", "activation", "providers", "environments", "instruction_bytes",
                    "profiles", "tools", "integrations"
                )}
                if not relevance(task, row):
                    continue
                evidence = availability.for_revision(rev)
                row |= {"revision": release, "state": rev["state"], "availability": evidence}
                if availability.current(evidence) and rev["state"] != "rejected":
                    managed.append(row)
                elif release == item["latest"]:
                    candidates.append(row)
        elif item["source_type"] in {"native", "plugin"}:
            native.append(item)
        else:
            candidates.append(item)
    if external is not None:
        candidates.extend(discover_output(external))
    groups = []
    for group, entries in (
        ("canonical", catalog), ("approved-managed", managed), ("native", native), ("unreviewed", candidates),
    ):
        rows = []
        for item in entries:
            score = relevance(task, item) if "description" in item else relevance(task, item | {"description": ""})
            if score or item.get("trust"):
                fit = compatibility(conn, item, provider, environment) if item.get("providers") else {"state": "unverified"}
                rows.append(item | {"match_score": score, "compatibility": fit})
        rows.sort(key=lambda row: (-row["match_score"], row["name"]))
        groups.append({"tier": group, "matches": rows[:15]})
    result = {"groups": groups, "decision": "Review an existing match before external discovery or creation"}
    if public is not None:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 -]{2,79}", public) or "  " in public or " -" in public:
            raise Error("Use short generic public capability terms for remote discovery")
        require_public_text(public, "Public discovery query")
        result["manual_discovery"] = {
            "argv": ["npx", f"skills@{SKILLS_CLI_RELEASE}", "find", public],
            "network": "External search sends the explicitly supplied public query",
            "capture": "Use --external-result with the saved CLI text",
        }
    return result


def compatibility(conn, item, provider=None, environment=None):
    if provider and provider not in item.get("providers", PROVIDERS):
        return {"state": "blocked", "missing": [f"Supported provider {provider}"]}
    if not environment:
        return {"state": "unverified", "missing": ["A registered environment observation"]}
    target = get(conn, env.KIND, identifier(environment))
    if target is None:
        return {"state": "unverified", "missing": ["A registered environment observation"]}
    allowed = item.get("environments", env.OS)
    if target["os"] not in allowed and target["kind"] not in allowed:
        return {"state": "blocked", "missing": ["Supported operating environment"]}
    result = env.rank([target], target["project"], {
        "provider": provider, "tools": item.get("tools", []), "integrations": item.get("integrations", []),
    })
    candidate = result["candidates"][0]
    return {"state": "eligible" if candidate["eligible"] else "blocked", "environment": environment,
            "missing": candidate["missing"], "checked_at": target.get("verified_at")}


def create(root, conn, key, data):
    key = identity(key)
    if set(data) - {
        "name", "capability", "activation", "non_activation", "inputs", "outputs", "tools", "steps",
        "verification", "failure_handling", "boundaries", "cases", "providers", "environments",
        "profiles", "integrations", "dependencies", "permissions", "scope", "license", "supporting",
    }:
        raise Error("Unknown skill creation field")
    name = identity(content.skill_name(data.get("name")))
    summary = _text(data.get("capability"), "capability", 400)
    activation = _list(data.get("activation"), "activation conditions", nonempty=True)
    description = summary + " Use for " + ", ".join(activation) + "."
    if len(description) > 1024:
        raise Error("Keep the skill description within 1024 characters")
    meta = _manifest(data)
    license_name = _text(data.get("license", "MIT"), "license")
    selected = {
        "Non-activation": "non_activation", "Inputs": "inputs", "Outputs": "outputs", "Workflow": "steps",
        "Verification": "verification", "Failure handling": "failure_handling", "Permission boundaries": "boundaries",
    }
    body = [
        "---", f"name: {json.dumps(name)}", f"description: {json.dumps(description, ensure_ascii=False)}",
        f"license: {json.dumps(license_name, ensure_ascii=False)}", "---", "", f"# {name}", "", summary,
    ]
    if meta["tools"]:
        body += ["", "## Required tools", "", *[f"- {tool}" for tool in meta["tools"]]]
    for label, field in selected.items():
        body += ["", f"## {label}", "", *[f"- {line}" for line in _list(data.get(field), label, nonempty=True)]]
    folder = f"{DIRECTORY}/drafts/{key}/{name}"
    sources = data.get("supporting", {})
    if not isinstance(sources, dict) or len(sources) > 8:
        raise Error("Use up to eight inline text reference files")
    files = {f"{folder}/SKILL.md": "\n".join(body) + "\n"}
    for relative, original in sources.items():
        if not content.relative(relative).startswith("references/"):
            raise Error("Put supporting material under references/")
        if not isinstance(original, str) or len(original) > 10_000:
            raise Error("Supporting references require bounded text content")
        require_public_text(original, "Skill reference")
        files[f"{folder}/{relative}"] = original
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases or len(cases) > 20:
        raise Error("Supply scoped positive and negative evaluation cases")
    require_public_text(data, "Skill draft")
    if get(conn, KIND, key):
        raise Error("Skill ID already exists. Review revisions through the inspection command")
    installation.apply_files(root, files, False)
    decision = inspect_candidate(root, conn, key, folder, data=meta | {
        "scope": data.get("scope", "project"), "cases": cases,
    })
    return decision | {"draft_directory": folder, "native_creation": native_contract("create")}


def evaluate(root, conn, key, item, data):
    from aek.evaluation import skill_selection

    if set(data) - {"cases"}:
        raise Error("Skill evaluation accepts only comparable cases")
    check_bytes(root, item)
    cases = data.get("cases", item["evaluation_cases"])
    result = skill_selection(item, list(canonical()), cases, relevance)
    result |= {"revision": item["id"], "evaluated_at": now(), "bundle": item["bundle"]}
    updated = item | {"state": "evaluated", "evaluation": result}
    put(conn, REVISION, f"{key}/{item['id']}", updated, replace=True)
    parent = required(conn, KIND, key)
    if parent["latest"] == item["id"]:
        put(conn, KIND, key, parent | {"state": "evaluated", "updated_at": now()}, replace=True)
    return result


def record_trial(conn, item, data):
    """Record paired operator-reported results without dispatching a model."""
    if set(data) != {"provider", "model", "approval_ref", "budget_tokens", "cases"}:
        raise Error("A trial needs its provider, model, approval reference, token budget and paired cases")
    provider = data["provider"]
    if provider not in item["providers"]:
        raise Error("Trial provider is outside this skill's supported providers")
    budget = data["budget_tokens"]
    if type(budget) is not int or not 1 <= budget <= 10_000_000:
        raise Error("Provide a bounded approved token budget")
    cases = data["cases"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= 20:
        raise Error("Provide one to twenty paired trial cases")
    seen, actual = set(), 0
    for case in cases:
        if not isinstance(case, dict) or set(case) != {"id", "with_skill", "without_skill"}:
            raise Error("Each trial case needs both runs with an identical case ID")
        key = identifier(case["id"])
        if key in seen:
            raise Error("Duplicate trial case ID")
        seen.add(key)
        for arm in ("with_skill", "without_skill"):
            result = case[arm]
            if not isinstance(result, dict) or set(result) - {
                "passed", "evidence", "provider_tokens", "latency_ms", "tool_calls",
            } or type(result.get("passed")) is not bool:
                raise Error("Each run needs pass/fail evidence and optional measured counts")
            _text(result.get("evidence"), "run evidence", 500)
            for metric in ("provider_tokens", "latency_ms", "tool_calls"):
                value = result.get(metric)
                if value is not None and (type(value) is not int or not 0 <= value <= 50_000_000):
                    raise Error("Reported counts must be bounded nonnegative integers")
            actual += result.get("provider_tokens") or 0
    evidence = {
        "skill": item["skill"], "revision": item["id"], "provider": provider,
        "model": _text(data["model"], "model"), "approval_ref": _text(data["approval_ref"], "approval reference"),
        "budget_tokens": budget, "cases": cases, "reported_usage_exceeded_budget": actual > budget,
        "provenance": "operator-reported paired model runs",
    }
    key = content.digest(evidence)
    return put(conn, TRIAL, key, evidence | {"id": key, "recorded_at": now()})


def latest_observations(conn):
    latest = {}
    for note in records(conn, OBSERVATION):
        scope = note["skill"], note["provider"], note["environment"]
        prior = latest.get(scope)
        if prior is None or (note.get("sequence", 0), note["at"]) > (prior.get("sequence", 0), prior["at"]):
            latest[scope] = note
    return latest


def note(root, cfg, conn, key, data):
    from aek.skill_install import Availability

    item = required(conn, KIND, identity(key))
    if set(data) - {"provider", "environment", "state", "evidence", "revision"}:
        raise Error("Unknown native observation field")
    provider, host = data.get("provider"), identifier(data.get("environment"))
    if provider not in PROVIDERS:
        raise Error("Use codex or claude for the native host")
    required(conn, env.KIND, host)
    state = data.get("state")
    if state not in {"configured", "discoverable", "callable", "blocked"}:
        raise Error("Invalid native skill observation state")
    selected, binding = data.get("revision"), {}
    if item["latest"]:
        availability = Availability(root, cfg, conn, provider=provider, environment=host)
        observations = availability.observations
        receipt, problem, stamp = availability.installation(key, provider)
        if problem or not receipt or not stamp:
            raise Error("Verify matching installed files in this provider and environment before recording native evidence")
        if selected is not None and selected != receipt["revision"]:
            raise Error("Native evidence must name the currently installed revision")
        selected = receipt["revision"]
        binding = {"installation_operation": receipt["operation"], "file_stamp": stamp}
    else:
        observations = latest_observations(conn)
        if selected is not None:
            selected = _text(selected, "observed native revision")
    prior = observations.get((key, provider, host))
    value = {"skill": key, "provider": provider, "environment": host, "state": state, "at": now(),
             "sequence": (prior or {}).get("sequence", 0) + 1,
             "revision": selected, "evidence": _text(data.get("evidence"), "native evidence", 500),
             "provenance": "operator-attested native observation", **binding}
    event = content.digest(value)
    return put(conn, OBSERVATION, f"{key}/{provider}/{host}/{event}", value | {"id": event})


def host_slot(os_name=None, kind=None):
    os_name = os_name or platform.system().lower()
    kind = kind or env.active_kind()
    return f"{os_name}-{kind}"


def native_contract(action):
    if action == "create":
        return {
            "codex": {"skill": "skill-creator", "input": "Use the staged directory and approved task examples",
                      "docs": "https://developers.openai.com/codex/skills"},
            "claude": {"skill": "skill-creator", "input": "Use the staged directory and approved task examples",
                       "docs": "https://github.com/anthropics/skills/tree/main/skills/skill-creator"},
            "effect": "Manual native workflow. Approve model access and resource budget before behavioral runs.",
        }
    return {
        "vercel": {"version": SKILLS_CLI_RELEASE, "docs": "https://github.com/vercel-labs/skills",
                   "find": ["npx", f"skills@{SKILLS_CLI_RELEASE}", "find", "PUBLIC_CAPABILITY"],
                   "add": ["npx", f"skills@{SKILLS_CLI_RELEASE}", "add", "REVIEWED_LOCAL_DIRECTORY",
                           "--agent", "codex", "--copy"]},
        "codex": {"skill": "skill-installer", "docs": "https://developers.openai.com/codex/skills"},
        "claude": {"docs": "https://code.claude.com/docs/en/skills"},
        "superpowers": {"codex": "/plugins", "claude": "/plugin install superpowers@claude-plugins-official",
                        "docs": "https://github.com/obra/superpowers#installation"},
        "effect": "Manual host approval. Use the AEK lifecycle for AEK-managed project copies.",
    }
