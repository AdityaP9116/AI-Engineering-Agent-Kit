"""CLI for skill discovery and approved project management."""

from __future__ import annotations

from pathlib import Path

from aek import environment_registry as env
from aek import installation, knowledge
from aek import skill_install as install
from aek import skill_registry as registry
from aek.core import Error, Store, get, identifier, now, put, records, required, trusted_command


def add_parsers(commands):
    group = commands.add_parser("skills", help="Read, discover, review and manage project skills")
    actions = group.add_subparsers(dest="action", required=True)

    def item(name, *, key=False, data=False, selection=False):
        parser = actions.add_parser(name)
        if key:
            parser.add_argument("key")
        if data:
            parser.add_argument("--data", help="Project-relative JSON file or - for stdin")
        if selection:
            parser.add_argument("--revision", help="Exact inspected revision digest")
        return parser

    item("list")
    item("read", key=True)
    item("catalog")
    status = item("status", key=True)
    status.add_argument("--provider", choices=registry.PROVIDERS)
    status.add_argument("--environment")
    item("compare", key=True, selection=True).add_argument("--previous", required=True)
    item("doctor")
    finder = item("find")
    finder.add_argument("task")
    finder.add_argument("--provider", choices=registry.PROVIDERS)
    finder.add_argument("--environment")
    finder.add_argument("--public-query", help="Explicit public terms for a manual upstream search")
    finder.add_argument("--external-result", help="Saved Vercel CLI output in the project")
    item("register", key=True, data=True)
    inspected = item("inspect", key=True, data=True)
    inspected.add_argument("--source", required=True, help="Skill directory relative to project or --repo")
    inspected.add_argument("--repo", type=Path, help="Local Git source checkout for a pinned external skill")
    inspected.add_argument("--commit", help="Full immutable Git commit for --repo")
    item("create", key=True, data=True)
    item("evaluate", key=True, data=True, selection=True)
    item("record-trial", key=True, data=True, selection=True)
    item("verify", key=True, data=True)
    rejected = item("reject", key=True, selection=True)
    rejected.add_argument("--reason", required=True)

    approve = item("approve", key=True, selection=True)
    approve.add_argument("--action", dest="operation", required=True, choices=install.ACTIONS)
    approve.add_argument("--approved-by", required=True)
    for parser in (approve, *(item(action, key=True, selection=True) for action in install.ACTIONS)):
        parser.add_argument("--provider", required=True, choices=registry.PROVIDERS)
        parser.add_argument("--environment", help="Registered environment in the current checkout")
        parser.add_argument("--approve", help="Exact installation preview digest")


def _external(root, name):
    if not name:
        return None
    with knowledge.evidence_path(root, name).open("rb") as handle:
        raw = handle.read(120_001)
    if len(raw) > 120_000:
        raise Error("Discovery output exceeds 120 KB")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeError:
        raise Error("Discovery output must be UTF-8 text") from None


def _status(root, cfg, conn, key, *, provider=None, environment=None):
    item = get(conn, registry.KIND, key)
    if item is None:
        for row in registry.canonical():
            if row["id"] == key:
                return row
        raise Error("Unknown skill")
    view = install.Availability(root, cfg, conn, provider=provider, environment=environment)
    revisions = [r for r in records(conn, registry.REVISION) if r["skill"] == key]
    receipts, observations = [], []
    operations = [op for op in view.operations.values() if op["skill"] == key]
    for receipt in view.installations.values():
        if receipt["skill"] != key:
            continue
        integrity = "unverified"
        if receipt["provider"] in view.providers:
            inspected, problem, _ = view.installation(key, receipt["provider"])
            if receipt == inspected and not problem:
                integrity = "matches-receipt"
            elif receipt == inspected and problem == "drifted":
                integrity = "drifted"
        receipts.append(receipt | {"integrity": integrity})
    views = {environment: view}
    for note in records(conn, registry.OBSERVATION):
        if note["skill"] != key:
            continue
        requested = environment or note["environment"]
        if requested not in views:
            views[requested] = install.Availability(root, cfg, conn, provider=provider, environment=requested)
        current = note["provider"] in view.providers and views[requested].native_current(note)
        observations.append(note | {"current": current})
    for row in revisions:
        evidence = view.for_revision(row)
        row["availability"] = evidence
        states = {value["installation"] for value in evidence.values()}
        lifecycle = row["state"]
        if lifecycle != "rejected":
            lifecycle = next((state for state in ("installed", "disabled", "pending") if state in states), lifecycle)
            if lifecycle == row["state"]:
                if install.Availability.current(evidence):
                    lifecycle = "approved"
                elif any(row["id"] != r["revision"] and row["id"] in r["history"] for r in receipts):
                    lifecycle = "superseded"
        row["lifecycle"] = lifecycle
    trials = [r for r in records(conn, registry.TRIAL) if r["skill"] == key]
    return item | {"revisions": revisions, "installations": receipts, "native_observations": observations,
                   "operations": operations, "behavioral_trials": trials}


def _catalog(root, cfg, conn):
    view = install.Availability(root, cfg, conn)
    contents = []
    for item in records(conn, registry.KIND):
        if not item["latest"]:
            continue
        for version in view.releases(item):
            rev = registry.revision(conn, item["id"], version)
            if rev["state"] == "rejected" or not view.current(view.for_revision(rev)):
                continue
            contents.append({
                "id": item["id"], "name": rev["name"], "description": rev["description"], "source_type": rev["source_type"],
                "upstream": rev.get("upstream"), "source_commit": rev["source"].get("commit"),
                "bundle": rev["bundle"], "license": rev["license"], "providers": rev["providers"],
                "environments": rev["environments"], "profiles": rev["profiles"], "tools": rev["tools"],
                "integrations": rev["integrations"],
            })
    return {"schema": 1, "approved_candidates": contents, "use": "Reinspect and approve in the receiving project"}


def run(root, cfg, args, data):
    action = args.action
    store = Store(root)
    if action == "doctor":
        return {
            "environment": registry.host_slot(), "providers": cfg["project"]["providers"],
            "trusted_executables": {name: bool(trusted_command(name, root)) for name in
                                    ("git", "node", "npm", "codex", "claude", "skillevaluator")},
            "management": registry.native_contract("management"),
            "creation": registry.native_contract("create"),
            "nvidia": {"interface": "manual quality-check and harness-check",
                       "docs": "https://docs.nvidia.com/skills/skillevaluator/"},
        }
    if action in install.ACTIONS:
        return install.apply(store, root, cfg, args.key, args.provider, action, args.revision, args.environment, args.approve)
    writes = action in {"register", "inspect", "create", "evaluate", "record-trial", "approve", "verify", "reject"}
    with store.transaction(write=writes) as conn:
        if action == "list":
            return {"canonical": list(registry.canonical()), "registered": records(conn, registry.KIND)}
        if action == "catalog":
            return _catalog(root, cfg, conn)
        if action == "find":
            return registry.find(root, cfg, conn, args.task, provider=args.provider, environment=args.environment,
                                 external=_external(root, args.external_result), public=args.public_query)
        key = identifier(args.key)
        if action == "read":
            name, = installation.skill_names([key])
            folders = [".claude"] * ("claude" in cfg["project"]["providers"]) + [".agents"] * ("codex" in cfg["project"]["providers"])
            return {"id": f"aek-{name}",
                    "installed": all((root / folder / f"skills/aek-{name}/SKILL.md").is_file() for folder in folders),
                    "text": installation.asset(f"skills/{name}/SKILL.md")}
        if action == "status":
            return _status(root, cfg, conn, key, provider=args.provider, environment=args.environment)
        if action == "register":
            return registry.register(conn, key, data)
        if action == "inspect":
            return registry.inspect_candidate(root, conn, key, args.source, repo=args.repo, commit=args.commit, data=data)
        if action == "create":
            return registry.create(root, conn, key, data)
        if action == "approve":
            return install.approve(root, cfg, conn, key, args.provider, args.operation,
                                   args.revision, args.environment, args.approve, args.approved_by)
        if action == "verify":
            return registry.note(root, cfg, conn, key, data)
        item = registry.revision(conn, key, args.revision)
        if action == "compare":
            return install.compare(root, registry.revision(conn, key, args.previous), item)
        if action == "record-trial":
            return registry.record_trial(conn, item, data)
        if action == "evaluate":
            if item["state"] == "rejected":
                raise Error("Inspect a new revision before evaluating a rejected candidate")
            return registry.evaluate(root, conn, key, item, data)
        if action == "reject":
            if any(op["skill"] == key and op["manifest"]["revision"] == item["id"] and op["state"] == "pending"
                   for op in records(conn, registry.OPERATION)):
                raise Error("Resolve the pending installation before rejecting its revision")
            reason = env.bounded_text(args.reason, "review reason")
            parent = required(conn, registry.KIND, key)
            if parent["latest"] == item["id"]:
                put(conn, registry.KIND, key, parent | {"state": "rejected", "updated_at": now()}, replace=True)
            return put(conn, registry.REVISION, f"{key}/{item['id']}",
                       item | {"state": "rejected", "reason": reason, "rejected_at": now()}, replace=True)
        raise Error("Unsupported skill command")
