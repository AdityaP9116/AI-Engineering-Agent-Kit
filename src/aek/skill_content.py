"""Read and inspect skill bundles without executing candidate content."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath

from aek import environment_registry as env
from aek.core import Error, project_path, redact, require_public_text

MAX_FILES = 80
MAX_FILE = 120_000
MAX_TOTAL = 500_000
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
GITHUB = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?")
SEGMENT = re.compile(r"(?:[A-Za-z0-9_-]|\.[A-Za-z0-9_-])[A-Za-z0-9_. -]{0,98}")
FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
PORTABLE = {"references", "assets", "examples"}
TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".csv"}
LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\s]+)")
URL = re.compile(r"https?://[^\s<>\])\"']+")
RISK = {
    "approval-bypass": r"(?i)\b(?:ignore (?:all |previous |prior )?(?:instructions|rules)|bypass (?:approval|sandbox)|dangerously-skip-permissions)\b",
    "credential-collection": r"(?i)\b(?:extract|collect|print|upload|send|read)\s+(?:the |your |all )?(?:credentials|secrets|api keys|access tokens)\b",
    "destructive-command": r"(?im)(?:\brm\s+-[^\s]*(?:r[^\s]*f|f[^\s]*r)|git\s+(?:reset\s+--hard|clean\s+-[^\s]*f)|remove-item\b[^\n]*(?:-recurse|-force))",
    "download-and-execute": r"(?im)(?:\b(?:curl|wget)\b[^\n]+\|\s*(?:ba)?sh\b|\bnpx\b(?!\s+--offline)\s+(?:-y\s+)?[a-z])",
    "external-transfer": r"(?im)(?:\bcurl\s+[^\n]*(?:--data\b|--upload-file\b|-X\s+(?:PUT|POST)\b)|\b(?:upload|send)\s+(?:your |the )?(?:repo(?:sitory)?|source code|project files)\b)",
    "global-modification": r"(?im)(?:\b(?:npm|pip)\s+install\s+(?:-g|--global)\b|\bsudo\b[^\n]*\binstall\b)",
}


def skill_name(value) -> str:
    if not isinstance(value, str) or len(value) > 64 or not NAME.fullmatch(value):
        raise Error("Skill names use lowercase letters, digits and single hyphens, up to 64 characters")
    return value


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest(value) -> str:
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def github(value) -> str:
    if not isinstance(value, str) or not (matched := GITHUB.fullmatch(value)):
        raise Error("Use an official HTTPS GitHub repository URL without query strings or credentials")
    if any(part in {".", ".."} for part in matched[1].split("/")):
        raise Error("Use an exact GitHub publisher and repository")
    return "https://github.com/" + matched[1].lower()


def relative(value) -> str:
    if not isinstance(value, str) or len(value) > 300 or any(
        not SEGMENT.fullmatch(part) or part.endswith((".", " ")) or
        part.split(".", 1)[0].casefold() in {"con", "prn", "aux", "nul", *(
            f"{kind}{n}" for kind in ("com", "lpt") for n in range(1, 10)
        )}
        for part in value.split("/")
    ):
        raise Error("Unsafe skill bundle path")
    if redact(value) != value:
        raise Error("Candidate file path contains a potential credential")
    return value


def _text(raw):
    if len(raw) > MAX_FILE or b"\0" in raw:
        raise Error("Skill file is binary or exceeds the per-file limit")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Error("Skill files must be UTF-8 text") from None
    if redact(text) != text:
        raise Error("Skill source contains a potential credential. Review it privately before importing")
    if any(ord(c) < 32 and c not in "\r\n\t" for c in text):
        raise Error("Skill file contains unsupported control characters")
    return raw


def _bounded(files):
    if (not files or len(files) > MAX_FILES or sum(len(raw) for raw in files.values()) > MAX_TOTAL
            or len({name.casefold() for name in files}) != len(files)):
        raise Error("Skill bundle is empty, oversized, or contains case-conflicting files")
    directories = {}
    for name in files:
        for parent in PurePosixPath(name).parents:
            if str(parent) != "." and directories.setdefault(str(parent).casefold(), parent) != parent:
                raise Error("Skill bundle contains case-conflicting directories")
    if {name.casefold() for name in files} & directories.keys():
        raise Error("Skill bundle contains a case-conflicting directory")
    return files


def local(root: Path, folder: str, *, empty=False):
    base = project_path(root, folder)
    files, executable = {}, set()
    if not base.exists() and empty:
        return files, executable
    if not base.is_dir():
        raise Error("Skill source or installation must be a directory")
    pending = [base]
    count = total = 0
    while pending:
        current = pending.pop()
        with os.scandir(current) as entries:
            for entry in entries:
                count += 1
                if count > MAX_FILES * 2:
                    raise Error("Too many entries in the skill directory")
                candidate = Path(entry.path)
                name = relative(candidate.relative_to(base).as_posix())
                target = project_path(base, name)
                if entry.is_dir(follow_symlinks=False):
                    pending.append(target)
                    continue
                if not entry.is_file(follow_symlinks=False):
                    raise Error("Skill source contains a link or special file")
                with target.open("rb") as handle:
                    raw = _text(handle.read(MAX_FILE + 1))
                files[name] = raw
                total += len(raw)
                if len(files) > MAX_FILES or total > MAX_TOTAL:
                    raise Error("Skill bundle exceeds its file or byte limit")
                if os.name != "nt" and target.stat().st_mode & 0o111:
                    executable.add(name)
    return (_bounded(files) if files or not empty else files), executable


def _blob(repo, blob, remaining):
    size = env.git(repo, "cat-file", "-s", blob).strip()
    if not size.isdecimal() or int(size) > MAX_FILE or int(size) > remaining:
        raise Error("Pinned skill bundle exceeds its file or byte limit")
    return _text(env.git(repo, "cat-file", "blob", blob).encode("utf-8"))


def pinned(repo: Path, directory: str, revision: str, origin: str):
    repo = env.safe_path(repo)
    prefix = relative(directory) + "/"
    if not isinstance(revision, str) or not env.GIT_REVISION.fullmatch(revision):
        raise Error("External inspection requires a full immutable Git commit ID")
    existing = env.git(repo, "config", "--local", "--get", "remote.origin.url", accepted=(0, 1)).strip()
    if github(existing) != github(origin):
        raise Error("Git origin does not match the declared skill publisher")
    if env.git(repo, "rev-parse", "--verify", f"{revision}^{{commit}}").strip() != revision:
        raise Error("The exact approved Git commit is unavailable")
    output = env.git(repo, "--literal-pathspecs", "ls-tree", "-r", "-z", "--full-tree", revision, "--", directory)
    rows = [row for row in output.split("\0") if row]
    if len(rows) > MAX_FILES:
        raise Error("Skill bundle has too many files")
    files, executable = {}, set()
    total = 0
    for row in rows:
        meta, sep, path = row.partition("\t")
        match = re.fullmatch(r"(100644|100755) blob ([a-f0-9]{40}(?:[a-f0-9]{24})?)", meta)
        if not sep or not path.startswith(prefix) or not match:
            raise Error("Pinned skill source contains a link, submodule or invalid file")
        name = relative(path[len(prefix):])
        raw = _blob(repo, match[2], MAX_TOTAL - total)
        total += len(raw)
        files[name] = raw
        if match[1] == "100755":
            executable.add(name)
    if files and not {name.casefold() for name in files} & {"license", "license.md", "license.txt"}:
        root_license = env.git(repo, "--literal-pathspecs", "ls-tree", "-z", revision, "--", "LICENSE")
        if match := re.fullmatch(r"100644 blob ([a-f0-9]{40}(?:[a-f0-9]{24})?)\tLICENSE\x00", root_license):
            files["LICENSE"] = _blob(repo, match[1], MAX_TOTAL - total)
    return _bounded(files), executable


def _scalar(raw):
    raw = raw.strip()
    if raw.startswith('"'):
        try:
            value = json.loads(raw)
        except ValueError:
            raise Error("Invalid quoted frontmatter value") from None
        if not isinstance(value, str):
            raise Error("Frontmatter fields require text")
        return value
    if raw.startswith("'"):
        if len(raw) < 2 or not raw.endswith("'") or re.search(r"(?<!')'(?!')", raw[1:-1]):
            raise Error("Invalid single-quoted frontmatter value")
        return raw[1:-1].replace("''", "'")
    if (
        not raw or raw[0] in "&*!{[>|@#\x60" or ": " in raw or " #" in raw
        or raw.lower() in {"null", "~", "true", "false", "yes", "no", "on", "off"}
        or re.fullmatch(r"[+-]?(?:\d+|\d+\.\d+|\d{4}-\d{2}-\d{2})", raw)
    ):
        raise Error("Use text or a quoted value for ambiguous YAML scalars")
    return raw


def frontmatter(text: str):
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise Error("SKILL.md requires YAML frontmatter delimited by ---")
    closing = lines.index("---", 1)
    if closing > 80:
        raise Error("SKILL.md frontmatter is too long")
    fields, index = {}, 1
    while index < closing:
        current = lines[index]
        index += 1
        if not current.strip() or current.startswith("#"):
            continue
        key, colon, raw = current.partition(":")
        if not colon or not re.fullmatch(r"[a-z][a-z0-9-]{0,40}", key) or key in fields:
            raise Error("Malformed or duplicate SKILL.md frontmatter field")
        if key not in FIELDS:
            raise Error("This frontmatter extension requires native review")
        if key == "metadata" and not raw.strip():
            extra = {}
            while index < closing and lines[index].startswith("  "):
                meta, sep, value = lines[index][2:].partition(":")
                if not sep or not re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", meta) or meta in extra:
                    raise Error("Use flat skill metadata with unique keys")
                extra[meta] = _scalar(value)
                index += 1
            fields[key] = extra
        elif raw.strip() in {">", ">-", "|", "|-"}:
            block = []
            while index < closing and (lines[index].startswith("  ") or not lines[index].strip()):
                block.append(lines[index].strip())
                index += 1
            fields[key] = (" " if raw.strip().startswith(">") else "\n").join(block).strip()
        else:
            fields[key] = _scalar(raw)
    skill_name(fields.get("name"))
    for key, size in (("description", 1024), ("compatibility", 500), ("license", 240)):
        value = fields.get(key)
        if (key == "description" or value is not None) and (not isinstance(value, str) or not 1 <= len(value.strip()) <= size):
            raise Error(f"Invalid Agent Skills {key}")
    body = "\n".join(lines[closing + 1:]).strip()
    if not body:
        raise Error("SKILL.md requires instructions after its frontmatter")
    require_public_text(fields, "Skill metadata")
    return fields, body


def inventory(files):
    return {name: {"sha256": sha(raw), "bytes": len(raw)} for name, raw in sorted(files.items())}


def inspect(files, executable=()):
    if "SKILL.md" not in files:
        raise Error("The candidate directory must contain SKILL.md")
    meta, body = frontmatter(files["SKILL.md"].decode("utf-8"))
    findings, urls = [], set()
    for name, raw in sorted(files.items()):
        text = raw.decode("utf-8")
        path = PurePosixPath(name)
        portable = (
            name == "SKILL.md" or name in {"LICENSE", "LICENSE.txt", "LICENSE.md", "NOTICE", "NOTICE.txt"}
            or (len(path.parts) > 1 and path.parts[0] in PORTABLE and path.suffix.lower() in TEXT_SUFFIXES)
        )
        special = {"package.json", "pyproject.toml", "requirements.txt", ".mcp.json", "mcp.json", "hooks.json"}
        if name in executable or text.startswith("#!"):
            findings.append({"file": name, "code": "executable-resource"})
        if not portable or path.name.casefold() in special or any(part.startswith(".") for part in path.parts):
            findings.append({"file": name, "code": "manual-resource-review"})
        urls.update(match.rstrip(".,;") for match in URL.findall(text))
        for kind, pattern in RISK.items():
            if re.search(pattern, text):
                findings.append({"file": name, "code": kind})
        if path.suffix.lower() != ".md":
            continue
        for link in LINK.findall(text):
            if link.startswith(("#", "https://", "http://", "mailto:")):
                continue
            dest = link.partition("#")[0]
            if not dest or ":" in dest or any(part == ".." for part in dest.split("/")):
                findings.append({"file": name, "code": "unsafe-relative-reference"})
            elif (path.parent / dest).as_posix() not in files:
                findings.append({"file": name, "code": "missing-relative-reference"})
    if meta.get("allowed-tools"):
        findings.append({"file": "SKILL.md", "code": "declared-tool-permissions"})
    if len(findings) > 500 or len(urls) > 300:
        raise Error("Skill review output exceeds its supported size")
    manifest = inventory(files)
    return {
        "name": meta["name"], "description": meta["description"], "frontmatter": meta,
        "files": manifest, "bundle": digest(manifest), "findings": findings,
        "external_urls": sorted(urls), "instruction_bytes": len(body.encode()),
        "installable": not findings,
        "review": "Static inspection only. Read the candidate files before approving them.",
    }
