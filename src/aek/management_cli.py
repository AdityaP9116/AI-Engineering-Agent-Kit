"""CLI wiring for local configuration, project references and adapter changes."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from aek import environment_registry as env
from aek import installation, project_registry, project_upgrade, user_config
from aek.core import (
    CONFIG,
    MODES,
    PROFILES,
    Error,
    Store,
    get,
    project_path,
    records,
    settings,
    trusted_command,
)
from aek.workspace import digest

COMMANDS = {"config", "projects", "upgrade", "integrations"}


def preference_args(parser):
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--mode", choices=MODES)
    parser.add_argument("--provider", dest="providers", action="append", choices=env.AGENTS)
    parser.add_argument("--snapshot", type=int)
    parser.add_argument("--focused", type=int)


def add_parsers(commands, doctor, init):
    doctor.add_argument("--global", dest="global_status", action="store_true")
    doctor.add_argument("--inspect", action="store_true", help="Inspect only --root with --global")
    init.add_argument("--no-central", action="store_true", help="Use built-in defaults only")
    init.add_argument("--snapshot", type=int)
    init.add_argument("--focused", type=int)
    init.add_argument("--register", action="store_true", help="Register this checkout in the AEK home")
    init.add_argument("--approve-init", help="Exact digest from an init dry run")
    init.add_argument("--adopt-agents", action="store_true",
                      help="Append AEK instructions to a custom AGENTS.md by approved preview")
    config = commands.add_parser("config", help="Inspect or approve user preferences").add_subparsers(
        dest="action", required=True,
    )
    config.add_parser("show")
    config.add_parser("export")
    explain = config.add_parser("explain")
    preference_args(explain)
    explain.add_argument("--compare-user-defaults", action="store_true",
                         help="Show saved user defaults that differ from the effective values")
    for action in ("preview", "set"):
        selected = config.add_parser(action)
        preference_args(selected)
        selected.add_argument("--clear", action="append", choices=user_config.FIELDS, default=[])
        selected.add_argument("--from", dest="import_path", type=Path)
        if action == "set":
            selected.add_argument("--approve")

    projects = commands.add_parser("projects", help="Manage explicit checkout references").add_subparsers(
        dest="action", required=True,
    )
    projects.add_parser("list")
    status = projects.add_parser("status")
    status.add_argument("key")
    status.add_argument("--inspect", action="store_true")
    status.add_argument("--tasks", action="store_true", help="Inspect task summaries and integration readiness")
    register = projects.add_parser("register")
    register.add_argument("path", type=Path)
    register.add_argument("--as", dest="key")
    register.add_argument("--approve")
    for action in ("move", "refresh", "unavailable", "unregister"):
        selected = projects.add_parser(action)
        selected.add_argument("key")
        if action == "move":
            selected.add_argument("path", type=Path)
        selected.add_argument("--approve")
    upgrade = commands.add_parser("upgrade", help="Preview or approve managed adapter changes")
    upgrade.add_argument("action", choices=("apply", "inventory", "history", "rollback"), nargs="?", default="apply")
    upgrade.add_argument("operation", nargs="?")
    upgrade.add_argument("--dry-run", action="store_true", help="Preview only (the default)")
    upgrade.add_argument("--approve")
    integration = commands.add_parser("integrations", help="Inspect known integrations without launching them")
    integration.add_argument("--project", action="store_true", help="Read observations from --root")
    integration.add_argument("--environment", help="Select an existing host observation for skill verification")


def fields(args):
    return {key: getattr(args, key) for key in user_config.FIELDS if getattr(args, key) is not None}


def initialize(args, root, options):
    if args.no_central and args.register:
        raise Error("Choose isolated initialization or central registration")
    if args.register and args.registry_directory is not None:
        raise Error("Select one registry")
    if args.register and (args.notion_link or args.notion_parent):
        raise Error("Initialize and register separately from Notion attachment or creation")
    if args.dry_run and args.approve_init is not None:
        raise Error("Select preview or approval")
    prefs = {}
    central = None
    if not args.no_central and (args.register or not project_path(root, CONFIG).is_file()):
        central = user_config.home()
        if central.is_relative_to(root) or root.is_relative_to(central):
            raise Error("Choose separate locations for the AEK home and project root")
        prefs, _ = user_config.read(central)
    options = options | {"preferences": prefs, "snapshot": args.snapshot, "focused": args.focused,
                         "adopt_agents": args.adopt_agents}
    if not args.register:
        return installation.init(root, **options, approved=args.approve_init)
    if args.show_file:
        raise Error("Preview the complete initialization to review registration")
    initial = installation.init(root, **(options | {"dry_run": True}))
    registration = project_registry.plan_registration(central, root, {"project": initial["project"], "schema": 1})
    proposal = {"installation": initial["digest"], "registration": registration}
    approved = user_config.approval(proposal, args.approve_init)
    if args.dry_run or args.approve_init is None:
        return initial | {"digest": approved, "registration": registration}
    result = installation.init(root, **options, approved=initial["digest"])
    result["central_registration"] = project_registry.mutate(
        central, "register", path=root, approved=digest(registration),
    )
    return result


def portable(path):
    selected = env.safe_path(path.absolute())
    if not selected.is_file() or selected.stat().st_size > 65_536:
        raise Error("Provide a bounded JSON or TOML preferences file")
    try:
        text = selected.read_text(encoding="utf-8")
        data = tomllib.loads(text) if selected.suffix == ".toml" else json.loads(text)
    except (ValueError, UnicodeError):
        raise Error("Invalid portable preferences") from None
    return user_config.validate(data)


def configure(root, args):
    if args.action == "explain":
        path = project_path(root, CONFIG)
        cfg = settings(root) if path.exists() else None
        prefs = user_config.read(user_config.home())[0] if not cfg or args.compare_user_defaults else {}
        explicit = fields(args)
        user_config.validate({"schema": user_config.SCHEMA, "defaults": explicit})
        effective = user_config.effective(prefs, explicit, cfg)
        response = {"project": cfg["project"]["id"] if cfg else None, "effective": effective}
        if args.compare_user_defaults:
            response["overridden_user_defaults"] = {
                key: value for key, value in prefs.items() if effective[key]["value"] != value
            }
        return response
    central = user_config.home()
    if args.action in {"show", "export"}:
        values, fingerprint = user_config.read(central)
        portable_values = {"schema": user_config.SCHEMA, "defaults": values}
        return portable_values if args.action == "export" else portable_values | {
            "home": str(central), "configured": fingerprint is not None,
        }
    return user_config.preferences(central, fields(args), args.clear,
                                   portable(args.import_path) if args.import_path else None,
                                   getattr(args, "approve", None))


def projects(args):
    central = user_config.home()
    if args.action in {"list", "status"}:
        with user_config.transaction(central) as conn:
            if args.action == "list":
                return project_registry.listing(conn)
            result = project_registry.status(conn, args.key, args.inspect or args.tasks)
        if args.tasks:
            observed = result["observed"]
            if observed["state"] == "observed":
                root = Path(observed["checkout"])
                result["work"] = project_registry.work_status(root, observed["project_id"])
                report = integration_status(root)
                result["work"]["integrations"] = [
                    {"name": item["name"], "readiness": item["readiness"],
                     "recorded_observations": item["availability"]} for item in report["integrations"]
                ]
            else:
                result["next_action"] = "Check the registered path and identity before using projects move or refresh"
        return result
    return project_registry.mutate(central, args.action, args.key, getattr(args, "path", None), args.approve)


CATALOG = {
    "openspec": ("https://github.com/Fission-AI/OpenSpec", "2.x", "MIT", "openspec", "Validate change specifications"),
    "superpowers": ("https://github.com/obra/superpowers", "host plugin", "MIT", None,
                    "Default execution discipline for scoped software development"),
    "graphify": ("https://github.com/Graphify-Labs/graphify", "0.9.114", "Apache-2.0", "graphify", "Scoped codebase graph"),
    "serena": ("https://github.com/oraios/serena", "2.1.0", "MIT", "serena", "Read-only semantic navigation"),
    "notion-rest": ("https://developers.notion.com/", "2026-03-11", None, None, "Scoped portfolio API"),
    "notion-mcp": ("https://developers.notion.com/", "official server", None, None, "Native-host portfolio access"),
    "claude-mem": ("https://github.com/thedotmack/claude-mem", "reviewed import", None, None, "Portable observations"),
    "paperqa": ("https://github.com/Future-House/paper-qa", "2026.08.12", None, None, "Reviewed research evidence"),
    "context-mode": ("https://github.com/mksglu/context-mode", "2.2.1", "Elastic-2.0", None, "Optional log indexing"),
    "context7": ("https://github.com/upstash/context7", "4.7.3", "MIT", None, "Versioned public documentation"),
    "repomix": ("https://github.com/yamadashy/repomix", "1.19.0", "MIT", None, "Optional source packing"),
}
REMOTE = {"notion-rest", "notion-mcp", "context7"}


def _readiness(name, executable, configured, local_root):
    availability = "not-inspected"
    if executable and local_root is not None:
        availability = "available" if trusted_command(executable, local_root) else "missing"
    if configured is True:
        configuration = "configured"
    elif configured is False:
        configuration = "not-configured" if name == "notion-rest" else "disabled"
    else:
        configuration = "not-observed"
    return {
        "local_executable": availability,
        "configuration": configuration,
        "authorization": "required" if name in REMOTE else "see-integration-policy",
        "qualification": "not-qualified",
    }


def integration_status(root=None, environment=None):
    from aek import development_lane, skill_registry

    cfg = None
    observations, installed = [], []
    discipline = development_lane.policy() | {"default": "not-inspected", "hosts": []}
    if root is not None:
        from aek.skill_install import Availability

        root = env.safe_path(root.absolute())
        cfg = settings(root)
        repository = project_registry.observe(root, cfg)
        with Store(root).transaction(write=False) as conn:
            matching = [row for row in records(conn, env.KIND) if
                        row["repository"]["identity"] == repository["repository"] and
                        project_registry.same_path(row["repository"]["path"], str(root))]
            observations = [{"id": row["id"], "os": row["os"], "kind": row["kind"], "at": row["verified_at"],
                             "fresh": env.fresh(row), "tools": {key: value["state"] for key, value in row["tools"].items()},
                             "integrations": row["integrations"]} for row in matching]
            receipts = records(conn, skill_registry.INSTALL)
            if environment and not any(row["id"] == environment for row in matching):
                raise Error("Selected environment does not belong to this checkout")
            status = Availability(root, cfg, conn, environment=environment)
            for row in receipts:
                current_host = row["host"] == skill_registry.host_slot()
                item = get(conn, skill_registry.REVISION, f"{row['skill']}/{row['revision']}")
                availability = status.for_revision(item).get(row["provider"]) if current_host and item else None
                installed.append({"skill": row["skill"], "provider": row["provider"], "host": row["host"],
                                  "revision": row["revision"], "state": row["state"],
                                  "current_host": current_host, "availability": availability})
            notion_present = get(conn, "notion", cfg["project"]["id"]) is not None
            discipline = development_lane.readiness(root, cfg, conn, environment)
    else:
        notion_present = False
    entries = []
    for name, (upstream, contract, license_name, executable, role) in CATALOG.items():
        configured = None
        if cfg and name in {"graphify", "serena"}:
            configured = cfg.get("intelligence", {}).get(name, False)
        elif cfg and name == "notion-mcp":
            configured = cfg["project"]["notion_mcp"]
        elif name == "notion-rest":
            configured = notion_present
        readiness = _readiness(name, executable, configured if cfg else None, root if not environment else None)
        if cfg and name == "notion-rest":
            readiness["repository_lookup"] = (
                "enabled" if cfg.get("intelligence", {}).get("notion", False) else "disabled"
            )
        entries.append({"name": name, "upstream": upstream, "contract": contract, "license": license_name,
                        "capability": role, "required_executable": executable, "remote_service": name in REMOTE,
                        "configured": configured,
                        "readiness": readiness,
                        "availability": [{"id": row["id"], "fresh": row["fresh"], "tool": row["tools"].get(executable),
                                          "recorded": row["integrations"].get(name)} for row in observations
                                         if name in row["integrations"] or executable in row["tools"]],
                        "approval": "project-or-host-specific",
                        "privacy": "Review fields sent to the service" if name in REMOTE else
                        "See the reviewed contract before activation",
                        "cost": "Provider or workspace terms apply" if name in REMOTE else "Local status is offline",
                        "target_platforms": ["windows", "linux"],
                        "target_providers": list(env.AGENTS)})
    return {"framework": project_upgrade.framework(), "integrations": entries,
            "canonical_skills": list(skill_registry.canonical()), "project_skill_receipts": installed,
            "environments": observations, "software_execution_discipline": discipline}


def run(args):
    root = args.root.absolute()
    if args.command == "config":
        return configure(root, args)
    if args.command == "projects":
        return projects(args)
    if args.command == "integrations":
        if args.environment and not args.project:
            raise Error("Choose --project to inspect a registered environment")
        return integration_status(root if args.project else None, args.environment)
    if args.command == "doctor":
        central = user_config.home()
        prefs, _ = user_config.read(central)
        with user_config.transaction(central) as conn:
            results = {"home": str(central), "defaults": prefs, "environment": user_config.environment(),
                       "registered": [{key: row[key] for key in ("id", "project_id", "status", "observed_at",
                                                                 "inventory", "interrupted")}
                                      for row in project_registry.listing(conn)],
                       "management_receipts": len(records(conn, "management-receipt")) if conn else 0,
                       "catalog": integration_status(root if args.inspect else None)}
        if args.inspect:
            results["selected_checkout"] = project_registry.inspect(env.safe_path(root))
        return results
    if (args.action == "rollback") != (args.operation is not None):
        raise Error("Rollback takes exactly one operation ID from upgrade history")
    if args.approve is not None and (args.dry_run or args.action in {"inventory", "history"}):
        raise Error("Select a preview or an approval for an update")
    if args.action == "inventory":
        root = project_upgrade.checkout(root)
        cfg = settings(root)
        with Store(root).transaction(write=False) as conn:
            outstanding = project_upgrade.pending(conn)
            return {"framework": project_upgrade.framework(), "files": project_upgrade.inventory(root, cfg, conn),
                    "interrupted": outstanding["id"] if outstanding else None}
    return project_upgrade.run(root, "upgrade" if args.action == "apply" else args.action,
                               args.approve, args.operation)
