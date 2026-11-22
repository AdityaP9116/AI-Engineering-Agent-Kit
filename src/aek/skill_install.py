"""Digest-bound, recoverable project skill installation."""

from __future__ import annotations

from difflib import unified_diff
from itertools import islice
from pathlib import Path

from aek import environment_registry as env
from aek import installation
from aek import skill_content as content
from aek import skill_registry as registry
from aek.core import Error, get, identifier, now, project_path, put, records, required

PROVIDER_PATHS = {"codex": ".agents/skills", "claude": ".claude/skills"}
ACTIONS = ("install", "update", "rollback", "disable")


def install_key(provider, key):
    if provider not in PROVIDER_PATHS:
        raise Error("Choose a supported installation provider")
    return f"{provider}/{registry.host_slot()}/{registry.identity(key)}"


def _cache_path(item):
    return f"{registry.DIRECTORY}/bundles/{item['bundle']}"


def _files(root, target):
    files, executable = content.local(root, target, empty=True)
    if executable:
        raise Error("Executable modes differ from the portable installation inventory")
    return files


def _verified(root, target, expected):
    files = _files(root, target)
    if content.inventory(files) != expected:
        raise Error("Managed skill files have changed. Preserve local edits and review the destination")
    return files


def _write_missing(root, folder, files, observed):
    remaining = {f"{folder}/{name}": raw.decode("utf-8") for name, raw in files.items() if name not in observed}
    # A host only discovers the bundle once its entrypoint is published.
    entrypoint = remaining.pop(f"{folder}/SKILL.md", None)
    if remaining:
        installation.apply_files(root, remaining, False)
    if entrypoint is not None:
        installation.apply_files(root, {f"{folder}/SKILL.md": entrypoint}, False)


def _capture(root, item, files):
    directory = _cache_path(item)
    actual = _files(root, directory)
    expected = item["files"]
    if any(expected.get(name) != facts for name, facts in content.inventory(actual).items()):
        raise Error("Stored skill snapshot differs from the reviewed content")
    _write_missing(root, directory, files, actual)
    return _verified(root, directory, expected)


def _ready_source(root, item, action):
    if action == "rollback":
        return _verified(root, _cache_path(item), item["files"])
    return registry.check_bytes(root, item)


def _destination(conn, root, cfg, provider, item, environment):
    if provider not in cfg["project"]["providers"] or provider not in item["providers"]:
        raise Error("The selected provider is outside the approved project or skill scope")
    if cfg["project"]["profile"] not in item["profiles"]:
        raise Error("This skill is outside the project's approved engineering profile")
    actual_os, actual_kind = registry.host_slot().split("-", 1)
    if actual_os not in item["environments"] and actual_kind not in item["environments"]:
        raise Error("This skill does not support the current operating environment")
    if environment:
        target = required(conn, env.KIND, environment)
        repo = target.get("repository", {})
        if (
            registry.host_slot(target["os"], target["kind"]) != registry.host_slot()
            or repo.get("project") != cfg["project"]["id"] or Path(repo.get("path", "")) != root
        ):
            raise Error("Select an observed environment for this exact checkout and OS")
        fit = registry.compatibility(conn, item, provider, environment)
        if fit["state"] != "eligible":
            raise Error("Skill environment requirements are unavailable. " + ", ".join(fit["missing"]))
    elif item["tools"] or item["integrations"]:
        raise Error("Register and select a fresh environment to verify tool requirements")
    return f"{PROVIDER_PATHS[provider]}/{item['name']}"


def preview(root, cfg, conn, key, provider, action, selected=None, environment=None):
    if action not in ACTIONS:
        raise Error("Unknown skill installation operation")
    slot = install_key(provider, key)
    previous = get(conn, registry.INSTALL, slot)
    active = bool(previous and previous["state"] == "installed")
    if action in {"update", "disable"} and not active:
        raise Error("This provider and OS do not have an active AEK-managed installation")
    if action == "install" and active:
        raise Error("Use update for an existing managed skill")
    if action == "rollback" and (not previous or not selected or selected not in previous["history"]):
        raise Error("Rollback requires a previously installed exact revision in this provider and OS")
    if action == "disable":
        selected = previous["revision"]
    item = registry.revision(conn, key, selected)
    current = required(conn, registry.KIND, key)
    if current["state"] == "rejected" or item["state"] == "rejected":
        raise Error("Inspect and evaluate a new candidate before approving a rejected skill")
    target = (
        previous["target"] if action == "disable"
        else _destination(conn, root, cfg, provider, item, environment)
    )
    if previous and previous["target"] != target:
        raise Error("The skill destination differs from the active installation receipt")
    if not active and project_path(root, target).exists():
        raise Error("A skill directory already exists at the destination. Preserve its owner and contents")
    before = previous["files"] if active else {}
    if active:
        _verified(root, target, before)
        if not project_path(root, target).is_dir():
            raise Error("The managed skill directory is missing")
    if action != "disable":
        if not item["installable"] or item["dependencies"]:
            raise Error("This bundle requires manual security or dependency review outside the portable installer")
        if not item.get("license") or not item.get("license_evidence"):
            raise Error("Record the reviewed license and its evidence before installation")
        if not (item.get("evaluation") or {}).get("passed"):
            raise Error("Evaluate this exact inspected revision and resolve failed cases before approval")
        if active and previous["revision"] == item["id"]:
            raise Error("This exact revision is already installed")
        _ready_source(root, item, action)
    after = item["files"] if action != "disable" else {}
    changed = {
        name: "add" if name not in before else "archive" if name not in after else "replace"
        for name in sorted(set(before) | set(after)) if before.get(name) != after.get(name)
    }
    manifest = {
        "project": cfg["project"]["id"], "checkout": str(root), "skill": key, "action": action,
        "revision": item["id"], "commit": item["source"].get("commit"),
        "source": item["source"], "bundle": item["bundle"],
        "evaluation": content.digest(item["evaluation"]) if item["evaluation"] else None,
        "provider": provider, "host": registry.host_slot(), "environment": environment,
        "target": target, "scope": "project", "inventory": after, "previous_inventory": before,
        "previous_operation": previous["operation"] if previous else None,
        "affected": changed, "tools": item["tools"], "permissions": item["permissions"],
        "dependencies": item["dependencies"], "potential_hooks": [],
        "network": "none", "recovery": "Resume with the same approval. Older bytes are kept in private storage.",
    }
    return manifest | {"digest": content.digest(manifest)}


def approve(root, cfg, conn, key, provider, action, selected, environment, digest, approver):
    manifest = preview(root, cfg, conn, key, provider, action, selected, environment)
    if not digest or digest != manifest["digest"]:
        raise Error("Explicit approval must match the current installation preview")
    approver = env.bounded_text(approver, "approver", 160)
    if existing := get(conn, registry.OPERATION, digest):
        if existing["state"] != "approved":
            raise Error("This exact operation already started. Check its receipt")
        return existing
    return put(conn, registry.OPERATION, digest, {
        "id": digest, "skill": key, "state": "approved", "manifest": manifest,
        "approved_by": approver, "approved_at": now(),
    })


def _match_request(operation, root, cfg, key, provider, action, selected, environment):
    manifest = operation["manifest"]
    if (
        manifest["skill"] != key or manifest["project"] != cfg["project"]["id"]
        or manifest["checkout"] != str(root) or manifest["provider"] != provider
        or manifest["host"] != registry.host_slot() or manifest["action"] != action
        or (selected is not None and manifest["revision"] != selected)
        or manifest["environment"] != environment
    ):
        raise Error("Approval applies to a different skill operation, checkout, provider or OS")
    return manifest


def _finish(root, conn, key, slot, operation, manifest):
    item = registry.revision(conn, key, manifest["revision"])
    target = manifest["target"]
    before, after = manifest["previous_inventory"], manifest["inventory"]
    previous = get(conn, registry.INSTALL, slot)
    backup = f"{registry.DIRECTORY}/backups/{operation['id']}"
    if (previous or {}).get("operation") != manifest["previous_operation"]:
        raise Error("A different installation completed before this operation")
    if before:
        archived = project_path(root, backup)
        if not archived.exists():
            _verified(root, target, before)
            archived.parent.mkdir(parents=True, exist_ok=True)
            # The backup and destination are both validated paths within the project.
            project_path(root, target).rename(archived)
        _verified(root, backup, before)
    if after:
        files = _verified(root, _cache_path(item), after)
        current = _files(root, target)
        if any(after.get(name) != facts for name, facts in content.inventory(current).items()):
            raise Error("Unexpected files appeared in the destination. Preserve the installation and private backup")
        _write_missing(root, target, files, current)
        _verified(root, target, after)
    elif project_path(root, target).exists():
        raise Error("Unexpected content appeared during disable. Preserve the installation and private backup")
    history = (previous or {}).get("history", [])
    row = {
        "id": slot, "skill": key, "state": "installed" if after else "disabled",
        "provider": manifest["provider"], "host": manifest["host"], "target": target,
        "revision": item["id"], "source_commit": manifest["commit"], "files": after,
        "history": list(dict.fromkeys([*history, item["id"]])),
        "verified_at": now(), "operation": operation["id"], "native_discovery": "unverified",
        "backup": backup if before else None,
    }
    operation.update(state="complete", completed_at=now())
    put(conn, registry.OPERATION, operation["id"], operation, replace=True)
    return put(conn, registry.INSTALL, slot, row, replace=True)


def apply(store, root, cfg, key, provider, action, selected, environment, digest):
    slot = install_key(provider, key)
    with store.transaction(write=digest is not None) as conn:
        if digest is None:
            return preview(root, cfg, conn, key, provider, action, selected, environment)
        if not isinstance(digest, str) or len(digest) != 64:
            raise Error("Provide the exact recorded approval digest")
        operation = required(conn, registry.OPERATION, digest)
        manifest = _match_request(operation, root, cfg, key, provider, action, selected, environment)
        if operation["state"] == "complete":
            done = required(conn, registry.INSTALL, slot)
            if done["operation"] != digest:
                raise Error("A later operation superseded this approval")
            _verified(root, done["target"], done["files"])
            if done["state"] == "disabled" and project_path(root, done["target"]).exists():
                raise Error("Unexpected content is present at the disabled destination")
            return done | {"reused": True}
        if any(
            item["state"] == "pending" and item["manifest"]["target"] == manifest["target"] and item["id"] != digest
            for item in records(conn, registry.OPERATION)
        ):
            raise Error("A different installation is pending for this destination")
        if operation["state"] == "approved":
            current = preview(root, cfg, conn, key, provider, action, manifest["revision"], environment)
            if digest != current["digest"]:
                raise Error("Skill, evaluation or target changed after approval. Create a fresh preview")
            if action != "disable":
                item = registry.revision(conn, key, manifest["revision"])
                _capture(root, item, _ready_source(root, item, action))
            operation["state"] = "pending"
            operation["started_at"] = now()
            put(conn, registry.OPERATION, digest, operation, replace=True)
        elif operation["state"] != "pending":
            raise Error("This operation is outside the approved lifecycle")
    with store.transaction() as conn:
        operation = required(conn, registry.OPERATION, digest)
        if operation["state"] == "complete":
            done = required(conn, registry.INSTALL, slot)
            if done["operation"] != digest:
                raise Error("A later operation superseded this approval")
            _verified(root, done["target"], done["files"])
            return done | {"reused": True}
        return _finish(root, conn, key, slot, operation, manifest)


def compare(root, older, newer):
    """Present bounded differences between exact inspected skill revisions."""
    cached = project_path(root, _cache_path(older))
    before = _ready_source(root, older, "rollback" if cached.is_dir() else "update")
    after = registry.check_bytes(root, newer)
    changed = {name: {"before": older["files"].get(name), "after": newer["files"].get(name)}
               for name in sorted(set(before) | set(after))
               if older["files"].get(name) != newer["files"].get(name)}
    instructions = unified_diff(
        before["SKILL.md"].decode("utf-8").splitlines(), after["SKILL.md"].decode("utf-8").splitlines(),
        fromfile="previous/SKILL.md", tofile="candidate/SKILL.md", lineterm="",
    )
    excerpt = list(islice(instructions, 81))
    return {
        "before": older["id"], "after": newer["id"], "changed_files": changed,
        "instructions_diff": [line[:500] for line in excerpt[:80]],
        "truncated": len(excerpt) > 80 or any(len(line) > 500 for line in excerpt),
        "capabilities": {field: {"before": older[field], "after": newer[field]} for field in
                         ("permissions", "dependencies", "tools", "integrations", "findings")},
        "trust": "untrusted candidate instructions",
    }


def health(root, receipt):
    try:
        _verified(root, receipt["target"], receipt["files"])
        exists = project_path(root, receipt["target"]).is_dir()
    except (Error, OSError):
        return "drifted"
    return "matches-receipt" if exists == (receipt["state"] == "installed") else "drifted"


def _installed_stamp(root, receipt):
    def stamps():
        values = {}
        for name in receipt["files"]:
            info = project_path(root, f"{receipt['target']}/{name}").stat()
            values[name] = [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]
        return content.digest(values)

    before = stamps()
    _verified(root, receipt["target"], receipt["files"])
    if before != stamps():
        raise Error("Installed files changed during inspection")
    return before


class Availability:
    """Read project-local receipts without conflating recorded and current evidence."""

    def __init__(self, root, cfg, conn, *, provider=None, environment=None):
        self.root, self.cfg, self.conn = root, cfg, conn
        self.host = registry.host_slot()
        self.providers = (provider,) if provider else tuple(cfg["project"]["providers"])
        self.environment = identifier(environment) if environment is not None else None
        target = get(conn, env.KIND, self.environment) if self.environment else None
        repo = target.get("repository", {}) if target else {}
        self.local = self.environment is None or bool(
            target and env.fresh(target) and registry.host_slot(target["os"], target["kind"]) == self.host
            and repo.get("project") == cfg["project"]["id"] and Path(repo.get("path", "")) == root
        )
        self.operations = {operation["id"]: operation for operation in records(conn, registry.OPERATION)}
        self.installations = {receipt["id"]: receipt for receipt in records(conn, registry.INSTALL)}
        self.pending = {op["manifest"]["target"] for op in self.operations.values() if op["state"] == "pending"}
        self.observations = registry.latest_observations(conn)
        self._inspected = {}

    def _scoped(self, manifest, provider):
        return (
            self.local and manifest["project"] == self.cfg["project"]["id"]
            and manifest["checkout"] == str(self.root) and manifest["provider"] == provider
            and manifest["host"] == self.host
            and (self.environment is None or manifest["environment"] in {None, self.environment})
        )

    def _requests(self, key, provider):
        return (
            op for op in self.operations.values()
            if op["skill"] == key and op["state"] == "approved" and op["manifest"]["action"] != "disable"
            and self._scoped(op["manifest"], provider)
        )

    def releases(self, skill):
        key, latest = skill["id"], skill["latest"]
        versions = {latest}
        if self.local:
            for provider in self.providers:
                receipt = self.installations.get(f"{provider}/{self.host}/{key}")
                if receipt and receipt["state"] == "installed":
                    versions.add(receipt["revision"])
                versions.update(op["manifest"]["revision"] for op in self._requests(key, provider))
        return sorted(version for version in versions if version == latest
                      or get(self.conn, registry.REVISION, f"{key}/{version}"))

    def installation(self, key, provider):
        index = f"{provider}/{self.host}/{key}"
        if index not in self._inspected:
            self._inspected[index] = self._inspect(self.installations.get(index), key, provider)
        return self._inspected[index]

    def _inspect(self, receipt, key, provider):
        if not self.local or provider not in self.cfg["project"]["providers"]:
            return receipt, "unverified", None
        if receipt is None:
            return None, None, None
        operation = self.operations.get(receipt["operation"])
        if not operation or operation["state"] != "complete":
            return receipt, "unverified", None
        manifest = operation["manifest"]
        item = get(self.conn, registry.REVISION, f"{key}/{receipt['revision']}")
        if (
            not item or not self._scoped(manifest, provider)
            or operation["id"] != content.digest({name: value for name, value in manifest.items() if name != "digest"})
            or manifest["digest"] != operation["id"]
            or receipt["provider"] != provider or receipt["host"] != self.host
            or receipt["skill"] != key or manifest["skill"] != key or manifest["revision"] != receipt["revision"]
            or manifest["target"] != receipt["target"] or manifest["inventory"] != receipt["files"]
            or manifest["scope"] != "project"
            or receipt["state"] != ("disabled" if manifest["action"] == "disable" else "installed")
            or receipt["target"] != f"{PROVIDER_PATHS[provider]}/{item['name']}"
            or (receipt["state"] == "installed" and item["files"] != receipt["files"])
        ):
            return receipt, "unverified", None
        if receipt["target"] in self.pending:
            return receipt, "pending", None
        try:
            stamp = _installed_stamp(self.root, receipt) if receipt["state"] == "installed" else None
            if stamp is None and health(self.root, receipt) != "matches-receipt":
                return receipt, "drifted", None
        except (Error, OSError):
            return receipt, "drifted", None
        return receipt, None, stamp

    def native_current(self, note):
        if (
            not self.environment or note["environment"] != self.environment
            or note != self.observations.get((note["skill"], note["provider"], self.environment))
            or not env.fresh({"verified_at": note["at"]})
        ):
            return False
        receipt, problem, stamp = self.installation(note["skill"], note["provider"])
        if (
            not receipt or problem or not stamp or note["revision"] != receipt["revision"]
            or note.get("installation_operation") != receipt["operation"] or note.get("file_stamp") != stamp
        ):
            return False
        item = get(self.conn, registry.REVISION, f"{note['skill']}/{receipt['revision']}")
        return item is not None and item["state"] != "rejected"

    def _approval(self, item, provider):
        if not self.local:
            return "unverified"
        state = "none"
        for op in self._requests(item["skill"], provider):
            manifest = op["manifest"]
            if manifest["revision"] != item["id"]:
                continue
            state = "invalidated"
            if manifest["target"] in self.pending:
                continue
            try:
                current = preview(self.root, self.cfg, self.conn, item["skill"], provider, manifest["action"],
                                  item["id"], manifest["environment"])
            except (Error, OSError):
                continue
            if op["id"] == current["digest"] and manifest == current:
                return "approved"
        return state

    def for_revision(self, item):
        evidence = {}
        for provider in self.providers:
            receipt, problem, _ = self.installation(item["skill"], provider)
            state, integrity = "not-installed", "unverified"
            if not self.local or problem == "unverified":
                state = "unverified"
            elif receipt and receipt["revision"] == item["id"]:
                if problem == "drifted":
                    state, integrity = "recorded", "drifted"
                elif problem == "pending":
                    state = "pending"
                else:
                    state, integrity = receipt["state"], "matches-receipt"
            note = self.observations.get((item["skill"], provider, self.environment))
            current_note = note and state == "installed" and self.native_current(note)
            evidence[provider] = {
                "environment": self.environment, "host": self.host if self.local else None,
                "approval": self._approval(item, provider), "installation": state, "integrity": integrity,
                "native_discovery": note["state"] if current_note else "unverified",
                "native_discovery_provenance": note["provenance"] if current_note else None,
                "behavioral_verification": "unverified",
            }
        return evidence

    @staticmethod
    def current(evidence):
        return any(
            row["approval"] == "approved" or (row["installation"] == "installed" and row["integrity"] == "matches-receipt")
            for row in evidence.values()
        )
