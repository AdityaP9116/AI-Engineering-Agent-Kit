"""Conflict-safe installer and deterministic host adapter generation."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import tomllib
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

from aek.core import (
    CONFIG,
    LOCAL,
    MODES,
    PROFILES,
    Error,
    Store,
    get,
    identifier,
    line,
    now,
    project_path,
    put,
    require_public_text,
    settings,
    trusted_command,
    web_url,
)

ASSETS = files("aek").joinpath("assets")
SHARED = (
    "project-initialization", "project-context", "engineering-workflow", "systematic-debugging",
    "research-orchestrator", "literature-review", "technical-investigation", "research-synthesis",
    "experiment-design", "session-handoff", "knowledge-sync", "model-routing", "usage-audit",
    "learning-mode", "codebase-intelligence", "environment-coordination", "skill-management", "session-memory",
    "scientific-evidence", "context-optimization", "orchestration-planning",
)
# Installed in every project. The rest stay in the package: agents read one with
# `aek skills read NAME`, and a project adds those it wants under `skills` in project.toml.
DEFAULT = (
    "project-context", "engineering-workflow", "systematic-debugging", "codebase-intelligence", "session-handoff",
)
PROFILE_DEFAULTS = {
    "ml-research": ("research-orchestrator", "literature-review", "research-synthesis", "experiment-design",
                    "scientific-evidence"),
}
MCP_URL = "https://mcp.notion.com/mcp"

# Exact generated v0.3 skills remain valid during an additive intelligence install.
LEGACY_SKILLS = {
    "aek-project-context": "2a6ae111dfcb64d4851694d1cd0a24a0f7966247406649372ad7062c92154ec5",
    "aek-engineering-workflow": "36bd7fb80fa2399cf45d45f485f71b47ea055b8869fb57c0ddf46a616dbc90a7",
    "aek-systematic-debugging": "f77ce807cef7895dd441dc329a771bbfac14085f5b09ff7b4d4731dc9fde61ac",
}
PHASE2_SKILLS = {
    "aek-engineering-workflow": "ebe22d8e464aa2d622875496bd5232a44c7d16747f63b848a5b2f399e7bb541b",
    "aek-project-context": "f10ce2f9303ee379085ebd85d6cd9cdd1dc46b2b6a244de661c79ca93fa347ac",
    "aek-model-routing": "db10a665bc5e88a15c180f9f6499e41e6d26904be36388082293b001634fa198",
    "aek-session-handoff": "992264b78cd037664382efe11a843445d5b6bb6a5533deb92f3b237",
    "aek-codebase-intelligence": "a43cda8ed5782597cd883641f160f411c9184b7a33e9ab4e54bc7dc6a5d13123",
}
PRIOR_WORKFLOW_SKILL = "6a675af9a235a7eef80ee0b08da88443efa1f37a8e451da52d23875f299bea43"
RELEASE_WORKFLOW_SKILL = "6b477f6e662506d4d554fe09a7c3627582d56ba8d83cdd46fc3115c1b8cead37"

# Exact skills from v1.0.1, before the smaller default set.
V1_SKILLS = {
    "aek-engineering-workflow": "c3101aa63176b3f997064f915d7b59a84bcd44a74398e84e46c5f9e3530a2a73",
    "aek-project-context": "929aeb164ca71eea8401a84c02ebc5769b4e139191398e0f01cc2020c96c23e7",
}

# Instructions that told agents to use Superpowers whenever it was available.
SUPERPOWERS_SKILLS = {
    "aek-engineering-workflow": "100d4de5c674ef937ad095a7137c5727a7ec0d4f89373e5a2c00a2741711ef00",
    "aek-systematic-debugging": "fc5bfd6e342605fb946eb90713946ae240714035044af287a926fa67047d8ee9",
}
SUPERPOWERS_RULE = (
    "Apply Superpowers procedures inside that plan.",
    "Use Superpowers only when the task names it, even if it is installed. Then apply it inside that plan.",
)


# Instructions from before they said what the owner and a verifier decide.
BEFORE_APPROVALS = {
    "aek-engineering-workflow": "68084f0ceb5e2e4e5d3ce445f1d210147d41b8a498d4d8cb7756f932c2b74d54",
    "aek-systematic-debugging": "c200db8ae5c7f44cb151b4eb92e97bb06d764e0d908c1bf971d596969f3b46ca",
    "aek-session-handoff": "eeda12bda1451f5ee8da775ce01d170680a536bc98e74df0ac213cb4a9f3414c",
}
OWNER_RULE = "The owner approves, and you ask."


def prior_agents(generated):
    """Each AGENTS.md that earlier versions wrote, newest first."""
    before, after = SUPERPOWERS_RULE
    quiet = "\n\n".join(part for part in generated.split("\n\n") if not part.startswith(OWNER_RULE))
    return quiet, quiet.replace(after, before)


def recognized_skill_hashes(key):
    return {item for item in (
        V1_SKILLS.get(key), SUPERPOWERS_SKILLS.get(key), BEFORE_APPROVALS.get(key),
        LEGACY_SKILLS.get(key), PHASE2_SKILLS.get(key),
        PRIOR_WORKFLOW_SKILL if key == "aek-engineering-workflow" else None,
        RELEASE_WORKFLOW_SKILL if key == "aek-engineering-workflow" else None,
    ) if item}


TEMPLATES = {
    "full-stack": {
        "title": "Full-stack development",
        "practices": "Verify a user journey through accessible UI, API and storage before delivery.",
        "modules": ["architecture", "planning", "implementation", "verification",
                    "optimization", "delivery"],
        "recipes": ["feature-development"],
    },
    "ai-kernels": {
        "title": "AI/ML and kernel engineering",
        "practices": "Pin correctness references, hardware and compiler constraints, baselines and profiling.",
        "modules": ["research", "architecture", "planning", "implementation", "verification", "optimization"],
        "recipes": ["kernel-optimization"],
    },
    "ml-research": {
        "title": "Scientific research",
        "practices": "Preserve provenance, methods, hypotheses, uncertainties and reproducible results.",
        "modules": ["research", "feasibility", "experimentation", "verification", "documentation"],
        "recipes": ["deep-research", "scientific-research"],
    },
    "robotics": {
        "title": "Robotics and embedded systems",
        "practices": "Record interfaces, hardware constraints and safety limits. Verify in simulation where applicable.",
        "modules": ["ideation", "research", "feasibility", "architecture", "planning", "implementation",
                    "debugging", "verification"],
        "recipes": ["robotics-development"],
    },
    "general": {
        "title": "Hackathon and general software engineering",
        "practices": "Define an MVP and explicitly test its acceptance criteria before preparing the demo.",
        "modules": ["ideation", "research", "planning", "implementation", "verification", "delivery"],
        "recipes": ["hackathon-development", "feature-development"],
    },
}


def asset(path: str) -> str:
    return ASSETS.joinpath(*path.split("/")).read_text(encoding="utf-8")


def skill_names(values) -> list[str]:
    """Check optional skills, with or without the aek- prefix."""
    library = {*SHARED, *(name for group in PROFILES.values() for name in group)}
    names = [line(value, "Skill").removeprefix("aek-") for value in values]
    if unknown := sorted(set(names) - library):
        raise Error(f"No bundled skill is called {', '.join(unknown)}. See aek skills list")
    if len(set(names)) != len(names):
        raise Error("List each optional skill once")
    return names


def installed_skills(project: dict) -> tuple[str, ...]:
    profile = project["profile"]
    return tuple(dict.fromkeys((*DEFAULT, *PROFILE_DEFAULTS.get(profile, ()), *PROFILES[profile],
                                *skill_names(project.get("skills", [])))))


def render_config(project: dict) -> str:
    return "schema = 1\n\n[project]\n" + "".join(
        f"{key} = {json.dumps(value, ensure_ascii=False)}\n" for key, value in project.items()
    )


def adapter_files(project: dict) -> dict[str, str]:
    paths = {
        "AGENTS.md": asset("AGENTS.md"),
        f"{LOCAL}/.gitignore": "*\n!.gitignore\n",
        ".aek/PROFILE.md": asset(f"profiles/{project['profile']}.md"),
        ".aek/SPECIALISTS.md": asset("SPECIALISTS.md"),
    }
    if "claude" in project["providers"]:
        paths["CLAUDE.md"] = "@AGENTS.md\n\nUse the AEK skills in .claude/skills as needed.\n"
    for name in installed_skills(project):
        body = asset(f"skills/{name}/SKILL.md")
        for provider in project["providers"]:
            folder = ".agents" if provider == "codex" else ".claude"
            paths[f"{folder}/skills/aek-{name}/SKILL.md"] = body
    if project["notion_mcp"]:
        if "codex" in project["providers"]:
            paths[".codex/config.toml"] = f'[mcp_servers.notion]\nurl = "{MCP_URL}"\n'
        if "claude" in project["providers"]:
            paths[".mcp.json"] = json.dumps(
                {"mcpServers": {"notion": {"type": "http", "url": MCP_URL}}}, indent=2
            ) + "\n"
    return paths


def _matches(name: str, contents: bytes, generated: str) -> bool:
    if contents == generated.encode("utf-8"):
        return True
    parts = name.split("/")
    if (
        len(parts) == 4 and parts[0] in {".agents", ".claude"} and parts[1] == "skills"
        and parts[-1] == "SKILL.md"
    ):
        checksum = hashlib.sha256(contents).hexdigest()
        if checksum in recognized_skill_hashes(parts[2]):
            return True
    try:
        existing = contents.decode("utf-8")
        if name == "AGENTS.md" and any(text.rstrip() in existing for text in prior_agents(generated)):
            return True
        if name in {"AGENTS.md", "CLAUDE.md"}:
            return generated.rstrip() in existing
        if name == ".codex/config.toml":
            notion = tomllib.loads(existing).get("mcp_servers", {}).get("notion", {})
            return notion.get("url") == MCP_URL and "command" not in notion
        if name == ".mcp.json":
            notion = json.loads(existing).get("mcpServers", {}).get("notion", {})
            return notion.get("url") == MCP_URL and notion.get("type") == "http" and "command" not in notion
    except (ValueError, AttributeError):
        return False
    return False


def status(root: Path, paths: dict[str, str]) -> dict[str, str]:
    results = {}
    for name, text in sorted(paths.items()):
        path = project_path(root, name)
        if not path.exists():
            if any(parent.exists() and not parent.is_dir() for parent in path.parents):
                results[name] = "conflict"
            else:
                results[name] = "create"
        elif not path.is_file() or path.stat().st_size > 2_000_000:
            results[name] = "conflict"
        else:
            contents = path.read_bytes().replace(b"\r\n", b"\n")
            results[name] = "unchanged" if _matches(name, contents, text) else "conflict"
    return results


def publish_bytes(path, content, *, replace=False, verify=None):
    """Stage beside the target and atomically publish one complete file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".aek-install-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if verify is not None:
            verify()
        if replace:
            if os.name == "posix":
                os.chmod(temporary, path.stat().st_mode & 0o777)
            os.replace(temporary, path)
        elif os.name == "nt":
            os.rename(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def apply_files(root: Path, paths: dict[str, str], dry_run: bool) -> dict[str, str]:
    results = status(root, paths)
    conflicts = [name for name, result in results.items() if result == "conflict"]
    if dry_run:
        return results
    if conflicts:
        raise Error(
            "Existing files differ: " + ", ".join(conflicts)
            + ". Run aek init --dry-run to review conflicts and aek init --show-file PATH "
            "to view the proposed content. Preserve custom instructions and merge manually."
        )
    # A new checkout advertises its project settings only after adapter publication.
    for name in sorted(results, key=lambda path: path == CONFIG):
        result = results[name]
        if result != "create":
            continue
        path = project_path(root, name)
        try:
            publish_bytes(path, paths[name].encode("utf-8"))
        except FileExistsError as exc:
            if status(root, {name: paths[name]})[name] != "unchanged":
                raise Error(f"File appeared during installation: {name}") from exc
            continue
        results[name] = "created"
    return results


def git_info(root: Path) -> dict:
    git = trusted_command("git", root)
    if git is None:
        return {"checkout": False, "branch": None, "github_url": None}

    def command(*args: str) -> str:
        try:
            result = subprocess.run(
                [git, *args], cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, check=False, timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return result.stdout.decode("utf-8", errors="replace").strip() if result.returncode == 0 else ""

    top = command("rev-parse", "--show-toplevel")
    if not top:
        return {"checkout": False, "branch": None, "github_url": None}
    if Path(top).resolve() != root.resolve():
        raise Error("Run initialization at the Git checkout root")
    remote = command("config", "--local", "--get", "remote.origin.url")
    match = re.fullmatch(
        r"(?:https://github\.com/|(?:ssh://)?git@github\.com[:/])"
        r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", remote,
    )
    github_url = None
    if match:
        github_url = f"https://github.com/{match[1]}/{match[2].removesuffix('.git')}"
    return {
        "checkout": True, "branch": command("branch", "--show-current") or None,
        "github_url": github_url,
    }


def init(
    root: Path, *, key=None, name=None, profile=None, mode=None, providers=None, skills=None,
    notion_mcp=None, github_url=None, owner=None, dry_run=False, show_file=None,
    preferences=None, snapshot=None, focused=None, approved=None,
) -> dict:
    from aek import approval_rule, project_upgrade, user_config

    if not root.is_dir():
        raise Error("Target directory must exist")
    git = git_info(root)
    if github_url:
        web_url(github_url, {"github.com"})
        parsed = urlsplit(github_url)
        if parsed.query or parsed.fragment or not re.fullmatch(
            r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?", parsed.path
        ):
            raise Error("Expected a GitHub repository URL")
    explicit = {
        "id": key, "name": name, "profile": profile, "mode": mode,
        "providers": providers, "notion_mcp": notion_mcp, "skills": skill_names(skills) if skills else None,
    }
    preferences = preferences or {}
    user_config.validate({"schema": 1, "defaults": preferences})
    budgets = {key: value for key, value in (("snapshot", snapshot), ("focused", focused)) if value is not None}
    user_config.validate({"schema": 1, "defaults": budgets})
    defaults = {
        "id": re.sub(r"[^a-z0-9]+", "-", root.name.casefold()).strip("-")[:64] or "project",
        "name": root.name or "Project", **user_config.BUILTINS, "notion_mcp": False,
    }
    defaults.update({key: preferences[key] for key in user_config.BUILTINS if key in preferences})
    config = project_path(root, CONFIG)
    if config.exists():
        cfg = settings(root)
        project = cfg["project"]
        if (any(project.get(field) != value for field, value in explicit.items() if value is not None)
            or any(cfg.get("context", {}).get(key, MODES[project["mode"]][key]) != value
                   for key, value in budgets.items())):
            raise Error("Existing settings differ. Review changes in .aek/project.toml explicitly")
        paths = adapter_files(project)
    else:
        project = defaults | {field: value for field, value in explicit.items() if value is not None}
        identifier(project["id"])
        line(project["name"], "Project name")
        if project["profile"] not in PROFILES or project["mode"] not in MODES:
            raise Error("Unknown project mode or profile")
        selected = project["providers"]
        if not selected or len(set(selected)) != len(selected) or set(selected) - {"codex", "claude"}:
            raise Error("Configure codex, claude or both providers")
        require_public_text(project, "Project configuration")
        context = {key: preferences[key] for key in ("snapshot", "focused") if key in preferences} | budgets
        content = render_config(project)
        if context:
            content += "\n[context]\n" + "".join(f"{key} = {value}\n" for key, value in sorted(context.items()))
        paths = adapter_files(project) | {CONFIG: content}
    require_public_text({"github_url": github_url, "owner": owner}, "Project metadata")
    rule = approval_rule.plan(root, project)
    if show_file == approval_rule.SETTINGS and rule:
        approval_rule.refuse_conflict(rule)
        return {"file": show_file, "content": rule["content"].decode("utf-8")}
    if show_file is not None:
        if show_file not in paths:
            raise Error("The selected settings do not generate that file")
        return {"file": show_file, "content": paths[show_file]}
    database = project_path(root, f"{LOCAL}/state.sqlite3")
    if database.exists():
        with Store(root).transaction(write=False) as conn:
            project_upgrade.manifest(conn)
            if project_upgrade.pending(conn) and not dry_run:
                raise Error("Finish the interrupted framework operation before initialization")
    for path in paths:
        if project_upgrade.managed_name(path):
            project_upgrade.target(root, path)
    observed = status(root, paths)
    plan = {"operation": "init", "root": str(root), "project": project, "git": git,
            "file_states": observed, "assets": {name: hashlib.sha256(text.encode()).hexdigest()
                                                for name, text in paths.items()},
            "existing_config": hashlib.sha256(config.read_bytes()).hexdigest() if config.is_file() else None,
            "registration_metadata": {"github_url": github_url, "owner": owner},
            "approval_rule": {key: rule[key] for key in ("state", "before", "after")} if rule else None}
    token = user_config.approval(plan, approved)
    rule_state = rule and rule["state"]
    if not dry_run:
        approval_rule.refuse_conflict(rule)
        if rule and "conflict" not in observed.values():
            rule_state = approval_rule.apply(root, rule)
    results = observed if dry_run else apply_files(root, paths, False)
    if rule:
        results[approval_rule.SETTINGS] = rule_state
    if not dry_run:
        settings(root)
        store = Store(root, create=True)
        with store.transaction() as conn:
            previous = get(conn, "project", project["id"]) or {}
            updated = {
                "id": project["id"], "name": project["name"], "profile": project["profile"],
                "mode": project["mode"], "owner": owner or previous.get("owner"),
                "github_url": github_url or git["github_url"] or previous.get("github_url"),
                "status": previous.get("status", "active"),
                "notion_url": previous.get("notion_url"),
                "last_verified_sync": previous.get("last_verified_sync"),
                "created_at": previous.get("created_at") or now(),
            }
            put(conn, "project", project["id"], updated, replace=True)
            project_upgrade.record_install(root, conn, results, paths)
    return {"project": project, "git": git, "dry_run": dry_run, "files": results, "digest": token,
            "asset_hashes": plan["assets"]}


def validate(root: Path) -> dict:
    from aek import approval_rule, protect

    project = settings(root)["project"]
    results = status(root, adapter_files(project))
    store = Store(root)
    with store.transaction(write=False) as conn:
        registration = get(conn, "project", project["id"])
    return {
        "valid": bool(registration) and all(state == "unchanged" for state in results.values()),
        "registered": bool(registration), "project": project["id"], "files": results,
        "asks_before_test_approval": approval_rule.installed(root, project), "merge_check": protect.check(root),
    }
