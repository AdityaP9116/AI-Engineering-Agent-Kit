"""Bounded environment observations and deterministic execution placement."""

from __future__ import annotations

import ctypes
import hashlib
import os
import platform
import re
import subprocess
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Literal, NotRequired, TypedDict

from aek.core import Error, get, identifier, now, put, require_public_text, trusted_command
from aek.intelligence_source import tool_environment

KIND = "execution-environment"
RESERVATION = "environment-reservation"
MAX_AGE = timedelta(days=7)
OS = ("windows", "linux", "darwin")
KINDS = ("native", "wsl", "container", "remote")
AGENTS = ("codex", "claude")
TOOLS = (
    "git", "python", "python3", "uv", "node", "npm", *AGENTS, "gcc", "clang", "cl", "rustc",
    "nvcc", "nvidia-smi", "docker", "clangd", "rust-analyzer", "pyright-langserver",
    "jedi-language-server", "graphify", "serena", "openspec", "wt",
)
INTEGRATIONS = ("graphify", "serena", "openspec", "worktrunk", "superpowers", "notion-rest", "notion-mcp")
RELEASES = {"graphify": "0.9.114", "openspec": "2."}
GIT_REVISION = re.compile(r"^[a-f0-9]{40}(?:[a-f0-9]{24})?$")
WSL_DISTRO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,79}$")
VERSION = re.compile(r"(?<![A-Za-z0-9])v?(\d+\.\d+(?:\.\d+)?(?:[-.][a-z0-9.]+)?)", re.IGNORECASE)


class Tool(TypedDict):
    state: Literal["not-installed", "installed", "callable", "unsupported", "blocked"]
    path: str | None
    version: str | None
    reason: str | None


class GPU(TypedDict):
    slot: int
    name: str
    compute: str
    total_mib: int
    used_mib: int


class RepositoryObservation(TypedDict):
    project: str
    path: str
    git_common: str
    revision: str | None
    identity: str | None
    storage: str
    read: bool
    write: bool


class Observation(TypedDict):
    schema: int
    id: str
    resource_group: str
    os: str
    os_version: str
    architecture: str
    distribution: str | None
    kind: str
    execution_host: str
    provenance: str
    verified_at: str
    tools: dict[str, Tool]
    repository: RepositoryObservation
    gpus: list[GPU]
    cpu_count: int | None
    memory_total_mib: int | None
    memory_available_mib: int | None
    credentials: dict[str, bool]
    integrations: dict[str, str]
    permissions: list[str]
    wsl: NotRequired[dict]


def process(argv, root, *, timeout=6, env=None, limit=262_144):
    """Run fixed argument vectors with bounded output and no interactive or inherited secrets."""
    with tempfile.TemporaryFile() as out:
        result = subprocess.run(
            argv, cwd=root, env=tool_environment() | (env or {}), stdin=subprocess.DEVNULL,
            stdout=out, stderr=subprocess.DEVNULL, timeout=timeout, check=False,
        )
        out.seek(0)
        data = out.read(limit + 1)
    if len(data) > limit:
        raise Error(f"Tool output exceeded {limit // 1024} KiB")
    return result.returncode, data


def safe_path(path: Path) -> Path:
    from aek.core import project_path

    if not path.is_absolute() or not path.anchor or path == Path(path.anchor):
        raise Error("Choose an absolute local path below a filesystem root")
    if str(path).startswith(("\\\\", "//")):
        raise Error("Use a local filesystem path")
    return project_path(Path(path.anchor), "/".join(path.parts[1:]))


def active_kind():
    if platform.system() == "Linux":
        if "microsoft" in platform.release().lower():
            return "wsl"
        if Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
            return "container"
    return "native"


def storage(path: Path, kind: str) -> str:
    if kind != "wsl":
        return "native"
    # Mount information detects custom automount roots as well as the common /mnt paths.
    try:
        with Path("/proc/self/mountinfo").open(encoding="utf-8") as handle:
            rows = handle.read(262_144).splitlines()
    except OSError:
        return "unknown"
    mounts = []
    for row in rows:
        left, sep, right = row.partition(" - ")
        if sep and len(left.split()) >= 5:
            point = Path(left.split()[4].replace(r"\040", " "))
            if path.is_relative_to(point):
                mounts.append((len(point.parts), "windows-mount" if "drvfs" in right else "native"))
    return max(mounts, default=(0, "unknown"))[1]


def bounded_text(value, label, maximum=240):
    if not isinstance(value, str) or not 1 <= len(value) <= maximum or any(ord(c) < 32 for c in value):
        raise Error(f"Invalid {label}")
    require_public_text(value, label)
    return value


def _gpu_platform_environment():
    if os.name != "nt":
        return None
    folders = {"SYSTEMDRIVE", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)",
               "PROGRAMW6432", "COMMONPROGRAMFILES", "DRIVERDATA"}
    return {name: value for name, value in os.environ.items() if name.upper() in folders}


def _probe(root, argv, *, name, timeout):
    # Some native utilities initialize runtime caches even for a version query.
    with tempfile.TemporaryDirectory(prefix="aek-environment-probe-", ignore_cleanup_errors=True) as directory:
        scratch = Path(directory).resolve()
        if scratch.is_relative_to(root.resolve()):
            raise Error("Set the temporary directory outside the Git checkout before probing tools")
        env = _gpu_platform_environment() if name == "nvidia-smi" else {}
        if name in AGENTS or name == "serena":
            key = {"codex": "CODEX_HOME", "claude": "CLAUDE_CONFIG_DIR", "serena": "SERENA_HOME"}[name]
            env[key] = str(scratch)
        return process(argv, scratch, timeout=timeout, env=env)


def tool(root: Path, name: str, kind: str) -> Tool:
    actual = name
    if name == "python" and os.name != "nt" and not trusted_command("python", root):
        actual = "python3"
    if os.name == "nt" and name == "wt":
        actual = "git-wt"  # The normal Windows wt alias launches Windows Terminal.
    executable = trusted_command(actual, root)
    entry: Tool = {"state": "not-installed", "path": None, "version": None, "reason": None}
    if not executable:
        return entry
    if "\0" in executable or len(executable) > 1024:
        return entry | {"state": "blocked", "reason": "Invalid executable path"}
    require_public_text(executable, "Executable path")
    entry["path"] = executable
    if Path(executable).suffix.lower() in {".cmd", ".bat", ".ps1"} or storage(Path(executable), kind) == "windows-mount":
        return entry | {"state": "unsupported", "reason": "Use a native executable without a shell wrapper"}
    arguments = {
        "cl": [],
        "nvidia-smi": ["--query-gpu=driver_version", "--format=csv,noheader,nounits"],
        "serena": ["start-mcp-server", "--help"],
    }
    try:
        argv = [executable, *arguments.get(name, ["--version"])]
        code, raw = _probe(root, argv, name=name, timeout=3)
    except (OSError, subprocess.TimeoutExpired, Error) as exc:
        return entry | {"state": "blocked", "reason": type(exc).__name__}
    version = VERSION.search(raw.decode("utf-8", "replace")[:4096])
    if code:
        return entry | {"state": "installed", "reason": "Version or help probe was unsuccessful"}
    release = version[1] if version and name != "serena" else None
    compatible = not (name in RELEASES and (
        not release or (release != RELEASES[name] if name == "graphify" else not release.startswith(RELEASES[name]))
    ))
    return entry | {"state": "callable" if compatible else "unsupported", "version": release,
                    "reason": None if compatible else "Version is outside AEK's verified contract"}


def _gpus(root, lookup: Tool) -> list[GPU]:
    if lookup["state"] != "callable":
        return []
    try:
        code, raw = _probe(root, [
            lookup["path"], "--query-gpu=index,name,compute_cap,memory.total,memory.used",
            "--format=csv,noheader,nounits",
        ], name="nvidia-smi", timeout=5)
    except (OSError, Error, subprocess.TimeoutExpired):
        return []
    result = []
    if not code:
        for row in raw.decode("utf-8", "replace").splitlines()[:16]:
            values = [value.strip() for value in row.split(",")]
            if len(values) != 5:
                continue
            slot, name, compute, total, used = values
            if not (slot.isascii() and slot.isdigit() and total.isascii() and total.isdigit()
                    and used.isascii() and used.isdigit() and re.fullmatch(r"\d{1,2}\.\d{1,2}", compute)):
                continue
            result.append({"slot": int(slot), "name": bounded_text(name, "GPU name"), "compute": compute,
                           "total_mib": int(total), "used_mib": int(used)})
    return result


def _memory(os_name):
    if os_name == "windows":
        # Win32 MEMORYSTATUSEX structure.
        class Memory(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint32), ("load", ctypes.c_uint32),
                        ("total", ctypes.c_uint64), ("available", ctypes.c_uint64),
                        ("other", ctypes.c_uint64 * 5)]

        memory = Memory()
        memory.size = ctypes.sizeof(memory)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            return memory.total // (2**20), memory.available // (2**20)
    elif os_name == "linux":
        try:
            with Path("/proc/meminfo").open(encoding="ascii") as handle:
                fields = dict(re.findall(r"^(MemTotal|MemAvailable):\s+(\d+)", handle.read(16_384), re.MULTILINE))
            return int(fields["MemTotal"]) // 1024, int(fields["MemAvailable"]) // 1024
        except (OSError, KeyError, ValueError):
            pass
    return None, None


def git(root, *args, accepted=(0,), timeout=12, limit=262_144, errors="strict", env=None):
    executable = trusted_command("git", root)
    if not executable or Path(executable).suffix.lower() in {".cmd", ".bat", ".ps1"}:
        raise Error("A trusted native Git executable is required")
    try:
        code, data = process(
            [executable, "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
             "-c", "protocol.allow=never", *args], root, timeout=timeout, limit=limit,
            env={"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1"} | (env or {}),
        )
    except (OSError, subprocess.TimeoutExpired):
        raise Error("Git could not finish the local operation. Check permissions and repository state") from None
    if code not in accepted:
        raise Error(f"Local Git {args[0]} failed (status {code}). Inspect the checkout and Git configuration")
    try:
        return data.decode("utf-8", errors)
    except UnicodeError:
        raise Error("Git returned a path outside the supported UTF-8 encoding") from None


def repository(root, project: str) -> RepositoryObservation:
    from urllib.parse import urlsplit

    top = Path(git(root, "rev-parse", "--show-toplevel").strip()).resolve()
    if root.resolve() != top:
        raise Error("Use the repository's Git worktree root")
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}", accepted=(0, 128)).strip()
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    remote = git(root, "config", "--local", "--get", "remote.origin.url", accepted=(0, 1)).strip()
    parsed = urlsplit(remote)
    host, route = parsed.hostname, parsed.path
    if not host and (ssh := re.fullmatch(r"(?:[^@\s]+@)?([^:/\s]+):([^:\s]+)", remote)):
        host, route = ssh.groups()
    if host and route:
        identity = f"{host.lower()}/{route.strip('/').removesuffix('.git')}"
    else:
        identity = git(root, "rev-list", "--max-parents=0", "HEAD", accepted=(0, 128)).strip()
    return {
        "project": project, "path": str(top), "git_common": str(Path(common).resolve()),
        "revision": head if GIT_REVISION.fullmatch(head) else None,
        "identity": hashlib.sha256(identity.encode()).hexdigest() if identity else None,
        "storage": storage(top, active_kind()), "read": os.access(top, os.R_OK),
        "write": os.access(top.parent, os.W_OK) and os.access(Path(common), os.W_OK),
    }


def wsl_listing(root: Path) -> dict:
    executable = trusted_command("wsl.exe", root)
    if platform.system() != "Windows" or not executable:
        return {"state": "unavailable", "distributions": []}

    def names(*args):
        code, data = process([executable, "--list", *args, "--quiet"], root, timeout=5)
        if code:
            raise Error("WSL distribution listing failed")
        encoding = "utf-16-le" if b"\0" in data else "utf-8-sig"
        return {s for line in data.decode(encoding, "replace").splitlines()
                if WSL_DISTRO.fullmatch(s := line.strip("\r \ufeff"))}

    try:
        found, running = names(), names("--running")
    except (Error, OSError, subprocess.TimeoutExpired) as exc:
        return {"state": "blocked", "reason": type(exc).__name__, "distributions": []}
    return {"state": "detected", "distributions": [{"name": name, "running": name in running} for name in sorted(found)]}


def mapped_checkout(root: Path, path: str, project: str) -> dict:
    """Map an explicit Windows checkout from the active WSL environment only."""
    if active_kind() != "wsl":
        raise Error("Run path mapping inside the target WSL distribution")
    win = PureWindowsPath(path)
    if not re.fullmatch(r"[A-Za-z]:", win.drive) or not win.is_absolute():
        raise Error("Choose an absolute Windows drive path")
    # Validate separators, dot components, Windows special names and ADS before translation.
    from aek.core import project_path
    project_path(root, "/".join(path[3:].replace("\\", "/").split("/")))
    executable = trusted_command("wslpath", root)
    if not executable:
        raise Error("The target WSL environment lacks wslpath")
    try:
        code, raw = process([executable, "-a", "-u", path], root)
        if code:
            raise Error("WSL could not translate the Windows path")
        mapped = safe_path(Path(raw.decode("utf-8").strip()))
        code, reverse = process([executable, "-a", "-w", str(mapped)], root)
    except (UnicodeError, OSError, subprocess.TimeoutExpired):
        raise Error("WSL path mapping could not be verified") from None
    if code or PureWindowsPath(reverse.decode("utf-8", "replace").strip()) != win:
        raise Error("WSL path does not round-trip to the supplied checkout")
    reference = repository(mapped, project)
    if reference["storage"] != "windows-mount":
        raise Error("Mapping did not identify a Windows-mounted checkout")
    return {"original": path, "mapped": str(mapped), "shared_checkout": True,
            "writable_delegation": False, "repository": reference}


def _distribution(os_name):
    if os_name == "linux":
        try:
            return platform.freedesktop_os_release().get("PRETTY_NAME")
        except OSError:
            pass
    return None


def discover(root, project, key, group, *, list_wsl=False) -> Observation:
    os_name, kind = platform.system().lower(), active_kind()
    if os_name not in OS:
        raise Error("Unsupported OS for automatic capability discovery")
    commands = {name: tool(root, name, kind) for name in TOOLS}
    observed = repository(root, project)
    total, available = _memory(os_name)
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    integrations = {name: "unverified" for name in INTEGRATIONS}
    for name, command in (("graphify", "graphify"), ("serena", "serena"), ("openspec", "openspec"), ("worktrunk", "wt")):
        integrations[name] = commands[command]["state"]
    if "AEK_NOTION_TOKEN" in os.environ:
        integrations["notion-rest"] = "configured"
    from aek.environment import project_mcp
    mcp = project_mcp(root)
    if "configured" in mcp.values():
        integrations["notion-mcp"] = "configured"
    value: Observation = {
        "schema": 1, "id": identifier(key), "resource_group": identifier(group), "os": os_name,
        "os_version": platform.version() if os_name == "windows" else platform.release(),
        "architecture": platform.machine(), "distribution": _distribution(os_name),
        "kind": kind, "execution_host": identifier(key),
        "provenance": "local-probe", "verified_at": now(), "tools": commands,
        "repository": observed, "gpus": _gpus(root, commands["nvidia-smi"]),
        "cpu_count": cpus, "memory_total_mib": total, "memory_available_mib": available,
        "credentials": {label: name in os.environ for label, name in (
            ("notion_rest", "AEK_NOTION_TOKEN"), ("openai_api", "OPENAI_API_KEY"), ("anthropic_api", "ANTHROPIC_API_KEY"),
        )},
        "integrations": integrations,
        "permissions": ["Filesystem access is a snapshot", "Agent authentication and network are unverified"],
    }
    if list_wsl:
        value["wsl"] = wsl_listing(root)
    require_public_text(value, "Environment observation")
    return value


def _integer(value, label, low=0, high=2**32):
    if type(value) is not int or not low <= value <= high:
        raise Error(f"Invalid {label}")
    return value


def _timestamp(raw):
    try:
        stamp = datetime.fromisoformat(raw)
        if stamp.utcoffset() != timedelta(0) or stamp > datetime.now(UTC) + timedelta(minutes=5):
            raise ValueError
        return stamp
    except (AttributeError, TypeError, ValueError):
        raise Error("Expected a UTC observation timestamp") from None


def fresh(record, at=None):
    return bool(record.get("verified_at") and (at or datetime.now(UTC)) - _timestamp(record["verified_at"]) <= MAX_AGE)


def _validated_observation(data, project, key):
    if data.get("schema") != 1 or data.get("provenance") != "local-probe" or data.get("id") != key:
        raise Error("Use the observation returned by environments discover for the same ID")
    _timestamp(data.get("verified_at"))
    repo = data.get("repository")
    if not isinstance(repo, dict) or repo.get("project") != project or set(repo) != {
        "project", "path", "git_common", "revision", "identity", "storage", "read", "write",
    }:
        raise Error("Observation must describe this AEK project")
    for key_name in ("path", "git_common"):
        value = bounded_text(repo.get(key_name), "repository path", 1024)
        style = PureWindowsPath if data["os"] == "windows" else PurePosixPath
        parts = style(value)
        if not parts.is_absolute() or ".." in parts.parts or value.startswith(("\\\\", "//")):
            raise Error("Observation contains an unsafe checkout path")
    if any(type(repo.get(flag)) is not bool for flag in ("read", "write")):
        raise Error("Repository access values must be booleans")
    if repo["identity"] is not None and not re.fullmatch(r"[a-f0-9]{64}", str(repo["identity"])):
        raise Error("Invalid repository identity")
    if repo["revision"] is not None and not GIT_REVISION.fullmatch(str(repo["revision"])):
        raise Error("Invalid repository revision")
    if repo["storage"] not in {"native", "windows-mount", "unknown"}:
        raise Error("Invalid repository storage")
    cmds = data.get("tools")
    if not isinstance(cmds, dict) or set(cmds) - set(TOOLS):
        raise Error("Invalid tool observations")
    for entry in cmds.values():
        if not isinstance(entry, dict) or set(entry) != {"state", "path", "version", "reason"} or entry["state"] not in {
            "not-installed", "installed", "callable", "unsupported", "blocked",
        }:
            raise Error("Invalid tool observation")
        for field in ("path", "version", "reason"):
            if entry[field] is not None:
                bounded_text(entry[field], "tool observation", 1024)
    for field in ("cpu_count", "memory_total_mib", "memory_available_mib"):
        if data.get(field) is not None:
            _integer(data[field], field)
    gpus = data.get("gpus")
    if not isinstance(gpus, list) or len(gpus) > 16:
        raise Error("Invalid GPU observations")
    for gpu in gpus:
        if not isinstance(gpu, dict) or set(gpu) != {"slot", "name", "compute", "total_mib", "used_mib"}:
            raise Error("Invalid GPU observation")
        bounded_text(gpu["name"], "GPU name")
        if not re.fullmatch(r"\d{1,2}\.\d{1,2}", str(gpu["compute"])):
            raise Error("Invalid GPU compute capability")
        _integer(gpu["slot"], "GPU slot", 0, 63)
        _integer(gpu["used_mib"], "GPU memory in use", 0, _integer(gpu["total_mib"], "GPU memory", 1))
    credentials = data.get("credentials")
    if not isinstance(credentials, dict) or set(credentials) - {
        "notion_rest", "openai_api", "anthropic_api",
    } or any(type(value) is not bool for value in credentials.values()):
        raise Error("Credential observations may contain presence booleans only")
    integrations = data.get("integrations")
    if not isinstance(integrations, dict) or set(integrations) - set(INTEGRATIONS) or any(
        value not in {"unverified", "not-installed", "installed", "callable", "unsupported", "blocked", "configured"}
        for value in integrations.values()
    ):
        raise Error("Invalid integration status")
    distribution = data.get("distribution")
    if distribution is not None:
        bounded_text(distribution, "OS distribution")
    permissions = data.get("permissions", [])
    if not isinstance(permissions, list) or len(permissions) > 12:
        raise Error("Invalid observed permissions")
    for limitation in permissions:
        bounded_text(limitation, "permission limitation", 160)
    return {field: data.get(field) for field in (
        "verified_at", "repository", "tools", "gpus", "cpu_count", "memory_total_mib",
        "memory_available_mib", "credentials", "integrations", "distribution",
    )} | {"permissions": permissions}


def register(conn, project, key, data, *, observed=False, replace=False):
    key = identifier(key)
    require_public_text(data, "Environment input")
    if data.get("os") not in OS or data.get("kind") not in KINDS:
        raise Error("Register a supported OS and execution environment type")
    group = identifier(data.get("resource_group"))
    host = identifier(data.get("execution_host", key))
    version = bounded_text(data.get("os_version", "unknown"), "OS version")
    arch = bounded_text(data.get("architecture", "unknown"), "machine architecture")
    facts = _validated_observation(data, project, key) if observed else {}
    if not observed and set(data) - {"os", "kind", "resource_group", "execution_host", "os_version", "architecture", "declarations"}:
        raise Error("Manual entries accept identity metadata and a declarations object")
    declarations = data.get("declarations", {})
    if not isinstance(declarations, dict) or set(declarations) - {"network", "startup_cost", "permissions"}:
        raise Error("Invalid environment declarations")
    if "network" in declarations and type(declarations["network"]) is not bool:
        raise Error("Network permission must be boolean")
    _integer(declarations.get("startup_cost", 0), "startup cost", 0, 10)
    permissions = declarations.get("permissions", [])
    if not isinstance(permissions, list) or len(permissions) > 12:
        raise Error("Invalid declared permissions")
    for permission in permissions:
        bounded_text(permission, "permission", 120)
    previous = get(conn, KIND, key)
    if previous and (previous["execution_host"], previous["resource_group"]) != (host, group):
        raise Error("Use a new environment ID if its host or resource group changes")
    if previous and observed and previous.get("verified_at") and _timestamp(facts["verified_at"]) < _timestamp(previous["verified_at"]):
        raise Error("Cannot replace a newer observation with an older one")
    value = {
        "schema": 1, "id": key, "project": project, "resource_group": group, "execution_host": host,
        "os": data["os"], "kind": data["kind"], "os_version": version, "architecture": arch,
        "provenance": "operator-attested-observation" if observed else "manual-declaration",
        "confidence": "observed-snapshot" if observed else "declared-only", "registered_at": now(), "declarations": declarations, "verification": {}, **facts,
    }
    return put(conn, KIND, key, value, replace=replace)


def verify(conn, key, data):
    from aek.core import required

    target = required(conn, KIND, identifier(key))
    if not fresh(target):
        raise Error("Refresh the environment observation before recording verification")
    name = data.get("capability")
    if not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9:-]{0,47}", name):
        raise Error("Expected a capability identifier")
    status = data.get("state")
    if status not in {"configured", "discoverable", "callable", "live-verified", "blocked"}:
        raise Error("Invalid verification state")
    value = {"state": status, "evidence": bounded_text(data.get("evidence"), "verification evidence", 500),
             "at": now(), "provenance": "operator-attestation"}
    if len(target["verification"]) >= 64 and name not in target["verification"]:
        raise Error("Environment verification record limit reached")
    target["verification"][name] = value
    return put(conn, KIND, key, target, replace=True)


def requirements(data):
    options = {
        "os", "kind", "provider", "tools", "integrations", "cpu_count", "memory_mib", "gpu_compute", "gpu_mib",
        "network", "write", "prefer", "current", "resource_intensity",
    }
    if not isinstance(data, dict) or set(data) - options:
        raise Error("Unknown environment routing requirement")
    out = {"tools": [], "integrations": [], "cpu_count": 0, "memory_mib": 0, "gpu_mib": 0,
           "network": False, "write": False, "prefer": [], "resource_intensity": "low"} | data
    for field in ("tools", "integrations", "prefer"):
        values = out[field]
        if not isinstance(values, list) or len(values) > 25:
            raise Error(f"Invalid {field} requirements")
        for item in values:
            if field == "prefer":
                identifier(item)
            else:
                bounded_text(item, "capability", 60)
    if (set(out["tools"]) - set(TOOLS) or out.get("os") not in (*OS, None)
            or out.get("kind") not in (*KINDS, None) or out.get("provider") not in (*AGENTS, None)):
        raise Error("Unknown required OS, execution kind, provider or executable")
    if out.get("current"):
        identifier(out["current"])
    for field in ("cpu_count", "memory_mib", "gpu_mib"):
        _integer(out[field], field)
    for field in ("network", "write"):
        if type(out[field]) is not bool:
            raise Error(f"Expected a boolean {field} requirement")
    if out.get("gpu_compute") and not re.fullmatch(r"\d{1,2}\.\d{1,2}", str(out["gpu_compute"])):
        raise Error("Expected GPU compute capability such as 8.6")
    if out["resource_intensity"] not in {"low", "high"}:
        raise Error("Resource intensity must be low or high")
    return out


def reserve(conn, key, data):
    if set(data) - {"resource_group", "note", "cpu_count", "memory_mib", "gpu_mib", "gpu_compute"}:
        raise Error("Unknown reservation input")
    group = identifier(data.get("resource_group"))
    request = requirements({name: data[name] for name in ("cpu_count", "memory_mib", "gpu_mib", "gpu_compute")
                            if name in data})
    if not any(request.get(f) for f in ("cpu_count", "memory_mib", "gpu_mib", "gpu_compute")):
        raise Error("Reserve at least one CPU, memory or GPU resource")
    return put(conn, RESERVATION, identifier(key), {
        "id": key, "target": {"resource_group": group}, "requirements": request, "state": "reserved",
        "note": bounded_text(data.get("note"), "reservation note"), "at": now(),
    })


def release(conn, key):
    from aek.core import required

    row = required(conn, RESERVATION, identifier(key))
    if row["state"] != "reserved":
        raise Error("This reservation has already been released")
    return put(conn, RESERVATION, key, row | {"state": "released", "released_at": now()}, replace=True)


def rank(environments, project, data, allocations=(), identity=None):
    request = requirements(data)
    placements = []
    for record in environments:
        repo = record.get("repository", {})
        group = record["resource_group"]
        pressure = [a["requirements"] for a in allocations if a["target"]["resource_group"] == group]
        gpu_used = sum(req["gpu_mib"] for req in pressure)
        memory_used = sum(req["memory_mib"] for req in pressure)
        cpu_used = sum(req["cpu_count"] for req in pressure)
        notes = []
        missing = []
        if not fresh(record):
            missing.append("Fresh observed capabilities")
        if request.get("os") and request["os"] != record["os"]:
            missing.append(f"Operating system {request['os']}")
        if request.get("kind") and request["kind"] != record["kind"]:
            missing.append(f"Execution kind {request['kind']}")
        if not repo.get("read") or repo.get("project") != project or (identity and repo.get("identity") != identity):
            missing.append("Read access to the matching Git repository")
        if request["write"] and (not repo.get("write") or repo.get("storage") != "native"
                                 or record["kind"] in {"remote", "container"}):
            missing.append("Writable native Git checkout on the target OS")
        tools = record.get("tools", {})
        needed = set(request["tools"]) | ({request["provider"]} if request.get("provider") else set())
        for name in sorted(needed):
            if tools.get(name, {}).get("state") != "callable":
                missing.append(f"Callable {name}")
        checks = record.get("verification", {})
        for name in request["integrations"]:
            check = checks.get(name, {})
            if check.get("state") != "live-verified" or not fresh({"verified_at": check.get("at")}):
                missing.append(f"Live verification for {name}")
        if request["network"] and not (
            record["declarations"].get("network") and checks.get("network", {}).get("state") == "live-verified"
            and fresh({"verified_at": checks["network"]["at"]})
        ):
            missing.append("Network permission and verification")
        if request["cpu_count"] and request["cpu_count"] > (record.get("cpu_count") or 0) - cpu_used:
            missing.append("Available CPU count after shared allocations")
        if request["memory_mib"] and request["memory_mib"] > (record.get("memory_available_mib") or 0) - memory_used:
            missing.append("Available system memory after shared allocations")
        compute = tuple(map(int, str(request.get("gpu_compute") or "0.0").split(".")))
        if request["gpu_mib"] or request.get("gpu_compute"):
            gpu_requests = sum(bool(req.get("gpu_compute") or req["gpu_mib"]) for req in pressure)
            if not any(tuple(map(int, gpu["compute"].split("."))) >= compute
                       and gpu["total_mib"] - gpu["used_mib"] - gpu_used >= request["gpu_mib"]
                       for gpu in record.get("gpus", [])):
                missing.append("Compatible GPU and available GPU memory after shared allocations")
            elif gpu_requests and request["resource_intensity"] == "high":
                missing.append("Shared resource group already has a GPU allocation")
        if pressure:
            notes.append(f"{len(pressure)} recorded allocation(s) share {group}. Capacity is a snapshot.")
        preferred = request["prefer"]
        preferences = 2 * (len(preferred) - preferred.index(record["id"])) if record["id"] in preferred else 0
        locality = 6 if record["id"] == request.get("current") else 0
        assurances = sum(1 for check in checks.values()
                         if check["state"] == "live-verified" and fresh({"verified_at": check["at"]}))
        score = preferences + locality + min(assurances, 3) - record["declarations"].get("startup_cost", 0) - len(pressure)
        placements.append({
            "environment": record["id"], "eligible": not missing, "missing": missing,
            "score": score, "resource_group": group, "notes": notes,
            "rank_factors": {"preference": preferences, "local_context": locality, "verified_checks": min(assurances, 3),
                             "startup_cost": record["declarations"].get("startup_cost", 0), "allocations": len(pressure)},
        })
    placements.sort(key=lambda item: (not item["eligible"], -item["score"], item["environment"]))
    recommendation = next((i["environment"] for i in placements if i["eligible"]), None)
    return {"state": "recommended" if recommendation else "blocked", "recommended": recommendation,
            "candidates": placements, "requirements": request,
            "resource_note": "Supply the same resource group for environments sharing physical hardware."}
