"""Read-only host and optional integration checks."""

from __future__ import annotations

import json
import platform
import re
import subprocess
import sys
import tomllib
from pathlib import Path

from aek.core import project_path, trusted_command

TOOLS = ("git", "uv", "node", "npm", "codex", "claude", "openspec", "gh", "ctx", "serena")
REFERENCES = {
    "notion": "https://developers.notion.com/guides/mcp/get-started-with-mcp",
    "superpowers": "https://github.com/obra/superpowers#installation",
    "openspec": "https://github.com/Fission-AI/OpenSpec",
    "context-mode": "https://github.com/mksglu/context-mode#install",
    "serena": "https://github.com/oraios/serena",
}


def doctor(root: Path) -> dict:
    commands = {}
    for name in TOOLS:
        executable = trusted_command(name, root)
        outcome = {"present": bool(executable), "version": None}
        if executable:
            try:
                result = subprocess.run(
                    [executable, "--version"], cwd=root, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3, check=False,
                )
                if result.returncode == 0:
                    match = re.search(rb"(?<!\d)\d+\.\d+(?:\.\d+)?\b", result.stdout)
                    if match:
                        outcome["version"] = match.group().decode("ascii")
            except (OSError, subprocess.TimeoutExpired):
                pass
        commands[name] = outcome
    version = commands["openspec"]["version"]
    return {
        "os": platform.system(), "python": sys.version.split()[0],
        "tools": commands, "project_notion_mcp": project_mcp(root),
        "openspec_compatible": bool(version and version.startswith("2.")),
        "integration_guides": REFERENCES,
        "provider_authentication": "Check in the native host. AEK does not inspect credentials.",
        "plugin_availability": "Verify in the native host. A binary probe cannot detect plugins.",
    }


def project_mcp(root: Path) -> dict:
    mcp = {}
    for provider, filename in (("codex", ".codex/config.toml"), ("claude", ".mcp.json")):
        path = project_path(root, filename)
        if not path.is_file():
            mcp[provider] = "absent"
            continue
        try:
            if path.stat().st_size > 1_000_000:
                raise ValueError
            if provider == "codex":
                with path.open("rb") as handle:
                    servers = tomllib.load(handle).get("mcp_servers", {})
            else:
                servers = json.loads(path.read_text(encoding="utf-8")).get("mcpServers", {})
            mcp[provider] = "configured" if "notion" in servers else "no-notion-entry"
        except (ValueError, TypeError, AttributeError, OSError):
            mcp[provider] = "unreadable"
    return mcp
