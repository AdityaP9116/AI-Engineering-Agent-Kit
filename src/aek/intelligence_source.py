"""Scoped Git inventory and bounded, redacted native source retrieval."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

from aek.core import Error, project_path, redact, trusted_command

CODE = {
    ".py", ".pyi", ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hxx", ".cu", ".cuh",
    ".rs", ".m", ".v", ".sv", ".svh", ".vh", ".js", ".jsx", ".ts", ".tsx", ".mjs",
    ".go", ".java", ".cs", ".rb", ".sh", ".swift", ".kt",
}
TEXT = CODE | {".md", ".rst", ".txt", ".toml", ".json", ".yaml", ".yml", ".cmake", ".sql"}
BLOCKED = {
    "node_modules", "vendor", "build", "dist", "target", "graphify-out", "secrets",
    "credentials", "private", "dataset", "datasets", "data", "fixtures-private", "__pycache__",
}
SENSITIVE = re.compile(r"(?i)(^|[._-])(credentials?|secrets?|passwords?|id_rsa|id_ed25519)([._-]|$)")
MAX_FILE = 1_000_000
MAX_FILES = 20_000
MAX_TOTAL = 48_000_000


def tool_environment() -> dict:
    """Forward OS and locale metadata without inheriting credential or agent settings."""
    names = {
        "PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
        "LANG", "LC_ALL", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "HOME",
    }
    return {key: value for key, value in os.environ.items() if key.upper() in names}


def settings(data: dict) -> dict:
    defaults = {"graphify": False, "serena": False, "notion": False, "include": ["**"], "exclude": []}
    if not isinstance(data, dict) or set(data) - set(defaults):
        raise Error("Unknown [intelligence] settings")
    cfg = defaults | data
    for key in ("graphify", "serena", "notion"):
        if type(cfg[key]) is not bool:
            raise Error(f"intelligence.{key} must be a boolean")
    for key in ("include", "exclude"):
        globs = cfg[key]
        if not isinstance(globs, list) or len(globs) > 100 or (key == "include" and not globs):
            raise Error(f"intelligence.{key} must be a bounded list of relative globs")
        for glob in globs:
            if (
                not isinstance(glob, str) or not 1 <= len(glob) <= 200
                or "\\" in glob or ":" in glob or glob.startswith("/")
                or ".." in glob.split("/") or any(ord(ch) < 32 for ch in glob)
            ):
                raise Error(f"Invalid intelligence.{key} glob")
    return cfg


def _git(root: Path, *args: str, missing_ok=False) -> bytes:
    git = trusted_command("git", root)
    if not git:
        raise Error("Git is required to establish a repository's search scope")
    try:
        result = subprocess.run(
            [git, "-c", "core.fsmonitor=false", *args], cwd=root,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=15, check=False,
            env=tool_environment() | {
                "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "",
            },
        )
    except subprocess.TimeoutExpired:
        raise Error("Git inventory timed out") from None
    if missing_ok and result.returncode == 1:
        return b""
    if result.returncode or len(result.stdout) > 8_000_000:
        raise Error("Git inventory failed or exceeded the supported size")
    return result.stdout


def revision(root: Path) -> dict:
    top = Path(_git(root, "rev-parse", "--show-toplevel").decode("utf-8").strip()).resolve()
    if top != root.resolve():
        raise Error("Start intelligence operations at the Git worktree root")
    head = _git(root, "rev-parse", "-q", "--verify", "HEAD", missing_ok=True).decode().strip()
    branch = _git(root, "symbolic-ref", "-q", "--short", "HEAD", missing_ok=True).decode().strip()
    return {"revision": head or None, "branch": redact(branch) or "(detached)"}


def _match(path, pattern):
    return fnmatchcase(path, pattern) or (
        pattern.startswith("**/") and fnmatchcase(path, pattern[3:])
    )


def allowed(path: str, cfg: dict, *, code_only=False, extra_suffixes=()) -> bool:
    parts = PurePosixPath(path).parts
    if (
        not parts or any(part.startswith(".") or part.casefold() in BLOCKED for part in parts)
        or any(SENSITIVE.search(part) for part in parts)
        or redact(path) != path
    ):
        return False
    suffix = PurePosixPath(path).suffix.casefold()
    if suffix not in (CODE if code_only else TEXT) and suffix not in extra_suffixes and (
        code_only or parts[-1] not in {"Makefile", "Dockerfile", "LICENSE"}
    ):
        return False
    return any(_match(path, p) for p in cfg["include"]) and not any(
        _match(path, p) for p in cfg["exclude"]
    )


def inventory(root: Path, cfg: dict, *, code_only=False) -> list[str]:
    revision(root)
    visible = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    ignored = _git(root, "ls-files", "-z", "--cached", "--ignored", "--exclude-standard")
    names = set(visible.split(b"\0")) - set(ignored.split(b"\0")) - {b""}
    result = []
    for raw in sorted(names):
        try:
            name = raw.decode("utf-8")
            if allowed(name, cfg, code_only=code_only) and project_path(root, name).is_file():
                result.append(name)
        except (Error, UnicodeDecodeError, OSError):
            continue
        if len(result) > MAX_FILES:
            raise Error("Repository exceeds the file limit. Narrow intelligence.include")
    return result


def read(root: Path, name: str) -> tuple[str, bytes]:
    path = project_path(root, name)
    if not path.is_file():
        raise Error("Scoped source is unavailable")
    with path.open("rb") as handle:
        raw = handle.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE or b"\0" in raw:
        raise Error("File exceeds the text limit or is binary")
    try:
        return raw.decode("utf-8-sig"), raw
    except UnicodeDecodeError:
        raise Error("File is not UTF-8 text") from None


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def graph_inputs(root: Path, cfg: dict, stage: Path | None = None) -> tuple[dict, int]:
    result = {}
    skipped = 0
    total = 0
    for name in inventory(root, cfg, code_only=True):
        try:
            source, raw = read(root, name)
        except (Error, OSError):
            skipped += 1
            continue
        if redact(source) != source:
            skipped += 1
            continue
        total += len(raw)
        if total > MAX_TOTAL:
            raise Error("Graph input exceeds 48 MB. Narrow intelligence.include")
        result[name] = digest(raw)
        if stage:
            path = project_path(stage, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    return result, skipped


def native(root: Path, cfg: dict, term: str, intent: str, limit: int, path=None, *,
           start=1, skip_path=None, code_only=False) -> tuple[list, dict]:
    hits = []
    unreadable = 0
    searched = 0
    total = 0
    truncated = False
    names = inventory(root, cfg, code_only=code_only)
    if path:
        project_path(root, path)
        names = [name for name in names if name == path or name.startswith(f"{path}/")]
    symbol = re.compile(rf"(?<![\w]){re.escape(term.split('/')[-1])}(?![\w])", re.IGNORECASE)
    needle = term.casefold()
    for name in names:
        if name == skip_path:
            continue
        if intent == "file":
            if needle in name.casefold():
                hits.append({"path": name, "match": "filename"})
        else:
            try:
                source, raw = read(root, name)
            except (Error, OSError):
                unreadable += 1
                continue
            total += len(raw)
            if total > MAX_TOTAL:
                truncated = True
                break
            searched += 1
            clean = redact(source)
            lines = clean.splitlines()
            # Redaction can collapse a multiline secret. Avoid reporting shifted line numbers.
            if len(lines) != len(source.splitlines()):
                unreadable += 1
                continue
            sha = digest(raw)
            for index, line in enumerate(lines[start - 1:], start):
                if intent == "source" or (
                    symbol.search(line) if intent in {"definition", "references", "implementation"}
                    else needle in line.casefold()
                ):
                    hit = {"path": name, "line": index, "text": line[:350], "sha256": sha}
                    if len(line) > 350:
                        hit["excerpt_truncated"] = True
                    if intent in {"definition", "references", "implementation"}:
                        hit["match"] = "lexical"
                    hits.append(hit)
                    if len(hits) > limit:
                        break
        if len(hits) > limit:
            truncated = True
            break
    if intent == "source" and (not path or path not in names):
        raise Error("Original source requires an eligible exact --path")
    return hits[:limit], {"truncated": truncated, "files_searched": searched, "files_skipped": unreadable}
