"""Validation and source boundaries for portable episodic evidence."""

from __future__ import annotations

import json
import platform
import re
from datetime import UTC, datetime, timedelta
from fnmatch import fnmatchcase
from urllib.parse import unquote, urlsplit

from aek import environment_registry as env
from aek import knowledge
from aek.core import LOCAL, Error, get, identifier, project_path, require_public_text
from aek.workspace import digest

POLICY = "memory-policy"
OWNER = "memory-store-owner"
SESSION = "memory-session"
OBSERVATION = "memory-observation"
SUMMARY = "memory-summary"
CATEGORIES = (
    "implementation", "build-failure", "test-failure", "benchmark", "hypothesis", "debugging",
    "architecture", "constraint", "verification", "verification-failure", "blocker", "handoff",
)
CLAUDE_MEM = {
    "version": "16.0.3", "revision": "4a04765b17c46d36d6ecdd91b41f1adffffa2a81",
    "repository": "https://github.com/thedotmack/claude-mem", "license": "Apache-2.0",
}
DEFAULT = {
    "enabled": False, "capture": False, "categories": list(CATEGORIES), "exclude_paths": [],
    "retain_days": 30, "max_bytes": 1_000_000, "max_records": 500, "share_with": [],
    "allow_claude_mem_import": False,
}
BATCH = 32
FINGERPRINT = re.compile(r"[a-f0-9]{64}")
SENSITIVE = {
    ".aek", ".git", ".aws", ".ssh", ".codex", ".claude", ".gnupg", "credentials", "private", "secrets",
    "tokens", "datasets", "clinical", "patients", "transcripts",
}
PRIVATE_SUFFIX = {
    ".pem", ".key", ".pfx", ".p12", ".sqlite", ".sqlite3", ".dcm", ".nii", ".gz", ".env", ".parquet",
}


def fields(value, allowed, label):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise Error(f"Unexpected {label} fields")
    return value


def text(value, label, maximum=240):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or any(
        ord(char) < 32 or ord(char) == 127 for char in value
    ):
        raise Error(f"Use one line of reviewed text for {label}, up to {maximum} characters")
    require_public_text(value, label)
    return value.strip()


def items(value, limit, label):
    if not isinstance(value, list) or len(value) > limit:
        raise Error(f"Use a list of up to {limit} {label}")
    return value


def number(value, lo, hi, label):
    if type(value) is not int or not lo <= value <= hi:
        raise Error(f"{label} must be between {lo} and {hi}")
    return value


def choice(value, choices, label):
    if not isinstance(value, str) or value not in choices:
        raise Error(f"Unsupported {label}")
    return value


def fingerprint(value):
    if not isinstance(value, str) or not FINGERPRINT.fullmatch(value):
        raise Error("Use an exact memory record fingerprint")
    return value


def timestamp(value):
    try:
        date = datetime.fromisoformat(value)
        if date.utcoffset() != timedelta(0) or date > datetime.now(UTC) + timedelta(minutes=5):
            raise ValueError
        return date.isoformat(timespec="microseconds")
    except (TypeError, ValueError, OverflowError):
        raise Error("Use a UTC observation timestamp no later than five minutes in the future") from None


def policy(conn):
    return get(conn, POLICY, "current") or DEFAULT


def policy_preview(conn, project, owner, data):
    fields(data, DEFAULT, "memory policy")
    before = policy(conn)
    after = before | data
    for key in ("enabled", "capture", "allow_claude_mem_import"):
        if type(after[key]) is not bool:
            raise Error(f"{key} must be a boolean")
    if after["capture"] and not after["enabled"]:
        raise Error("Enable project memory before allowing automatic workflow capture")
    after["categories"] = sorted({choice(name, CATEGORIES, "observation category")
                                  for name in items(after["categories"], len(CATEGORIES), "categories")})
    after["exclude_paths"] = sorted({text(path, "excluded relative path pattern", 180).casefold()
                                     for path in items(after["exclude_paths"], 32, "path patterns")})
    if any(p.startswith("/") or ".." in p.split("/") or "\\" in p or ":" in p for p in after["exclude_paths"]):
        raise Error("Use project-relative exclusion patterns")
    after["share_with"] = sorted({identifier(k) for k in items(after["share_with"], 16, "related project IDs")})
    number(after["retain_days"], 1, 365, "Retain days")
    number(after["max_records"], 1, 2_000, "Record limit")
    number(after["max_bytes"], 1_024, 5_000_000, "Storage byte limit")
    return manifest("policy", project, owner=owner, before=before, after=after)


def host():
    return f"{platform.system().lower()}-{env.active_kind()}"


def native(root):
    return not root.drive.startswith("\\\\") and env.storage(root, env.active_kind()) == "native"


def repository(root, project):
    observed = env.repository(root, project)
    if not observed["identity"] or not observed["revision"]:
        raise Error("Initialize and commit the Git repository before recording session memory")
    branch = env.git(root, "symbolic-ref", "-q", "--short", "HEAD", accepted=(0, 1)).strip()
    if branch:
        text(branch, "Git branch", 160)
    return {"project": project, "repository": observed["identity"], "revision": observed["revision"],
            "branch": branch or None}


def manifest(action, project, **details):
    data = {"operation": action, "project": project, **details}
    return data | {"digest": digest(data)}


def approve(preview, token):
    if token != preview["digest"]:
        raise Error("Approval must match the current memory preview digest")


def _private_path(name, selected):
    lowered = name.casefold()
    parts = lowered.split("/")
    if (
        set(parts) & SENSITIVE or any(part.startswith(".env") for part in parts)
        or any(part.endswith(tuple(PRIVATE_SUFFIX)) for part in parts)
        or any(fnmatchcase(lowered, pattern) or lowered.startswith(pattern.rstrip("/") + "/")
               for pattern in selected["exclude_paths"])
    ):
        raise Error("Memory reference is excluded by the project privacy policy")


def safe_ref(root, name, selected):
    name = text(name, "file reference", 250)
    _private_path(name, selected)
    project_path(root, name)
    return name


def source_ref(root, name, selected):
    reference = knowledge.reference(text(name, "evidence reference", 300))
    if reference.startswith("https://"):
        parts = urlsplit(reference)
        if parts.query:
            raise Error("Memory evidence URLs must omit query strings")
        require_public_text(unquote(reference), "Evidence URL")
        _private_path(unquote(parts.path).lstrip("/"), selected)
    elif reference.startswith("git:"):
        value, sep, path = reference[4:].partition("#")
        if not env.GIT_REVISION.fullmatch(value):
            raise Error("Git evidence requires a full commit ID")
        if sep:
            safe_ref(root, path, selected)
    elif reference.startswith("aek:"):
        _private_path(reference[4:], selected)
    return reference


def source_info(value, selected):
    fields(value, {"backend", "version", "id"}, "source")
    backend = choice(value.get("backend"), ("manual", "aek-workflow", "claude-mem"), "memory backend")
    if backend != "claude-mem":
        if set(value) != {"backend"}:
            raise Error("Source version and ID only apply to reviewed Claude-Mem records")
        return {"backend": backend}
    if not selected["allow_claude_mem_import"]:
        raise Error("Reviewed Claude-Mem imports are disabled")
    if value.get("version") != CLAUDE_MEM["version"]:
        raise Error("Unsupported Claude-Mem version. Use the pinned release or native structured import")
    return {"backend": backend, "version": CLAUDE_MEM["version"], "id": text(value.get("id"), "source record ID", 100)}


def observation(root, selected, session, scope, data):
    fields(data, {"category", "summary", "evidence", "files", "symbols", "confidence", "verification",
                  "privacy", "supersedes", "observed_at", "source", "revision", "branch"}, "observation")
    category = choice(data.get("category"), selected["categories"], "approved observation category")
    files = sorted({safe_ref(root, path, selected) for path in items(data.get("files", []), 8, "files")})
    symbols = sorted({text(symbol, "symbol", 100) for symbol in items(data.get("symbols", []), 8, "symbols")})
    evidence = sorted({source_ref(root, ref, selected) for ref in items(data.get("evidence", []), 8, "sources")})
    revision = data.get("revision", scope.get("revision"))
    if not isinstance(revision, str) or not env.GIT_REVISION.fullmatch(revision):
        raise Error("Observation requires an exact Git revision")
    branch = data.get("branch", scope.get("branch"))
    if branch is not None:
        branch = text(branch, "Git branch", 160)
    supersedes = sorted({fingerprint(key) for key in items(data.get("supersedes", []), 8, "superseded IDs")})
    row = {
        **{key: session[key] for key in ("project", "repository", "provider", "environment", "task")},
        "session": session["id"], "category": category, "revision": revision, "branch": branch,
        "summary": text(data.get("summary"), "observation", 480), "evidence": evidence, "files": files,
        "symbols": symbols, "supersedes": supersedes,
        "verification": choice(data.get("verification", "unverified"),
                               ("unverified", "operator-attested", "rejected", "contradicted"), "verification state"),
        "confidence": choice(data.get("confidence", "unknown"), ("unknown", "low", "medium", "high"), "confidence"),
        "privacy": choice(data.get("privacy", "reviewed-local"), ("reviewed-local",), "privacy classification"),
        "source": source_info(data.get("source", {"backend": "manual"}), selected),
    }
    at = timestamp(data.get("observed_at", scope["observed_at"]))
    return row | {"id": digest(row), "events": [at]}


def tables(conn):
    return conn.execute(
        "SELECT count(*), coalesce(sum(length(CAST(data AS BLOB))), 0) FROM records "
        "WHERE kind IN (?, ?, ?)", (SESSION, OBSERVATION, SUMMARY),
    ).fetchone()


def bounded_put(conn, selected, kind, key, row, *, previous=None):
    from aek.core import put

    count, used = tables(conn)
    # Store inserts escape Unicode while replacements preserve UTF-8.
    added = len(json.dumps(row, ensure_ascii=previous is None).encode())
    freed = 0
    if previous is not None:
        freed = conn.execute(
            "SELECT length(CAST(data AS BLOB)) FROM records WHERE kind=? AND id=?", (kind, key),
        ).fetchone()[0]
    if count + int(previous is None) > selected["max_records"] or used + added - freed > selected["max_bytes"]:
        raise Error("Memory storage budget exceeded. Preview retention before recording more")
    return put(conn, kind, key, row, replace=previous is not None)


def check_input_path(root, name, selected):
    # The ignored AEK local directory is allowed for reviewed envelopes only.
    if name and name != "-":
        prefix = f"{LOCAL}/"
        _private_path(text(name.removeprefix(prefix), "import file", 250), selected)
        project_path(root, name)
