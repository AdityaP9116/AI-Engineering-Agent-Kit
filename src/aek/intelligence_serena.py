"""Manual Serena stdio setup and normalization of read-only symbol evidence."""

from __future__ import annotations

import json
from pathlib import Path

from aek import intelligence_source as source
from aek.core import LOCAL, Error, project_path, redact, trusted_command

TOOLS = {
    "definition": "find_symbol", "references": "find_referencing_symbols",
    "implementation": "find_implementations", "overview": "get_symbols_overview",
}
LANGUAGES = {
    ".py": "python", ".pyi": "python", ".rs": "rust", ".js": "typescript",
    ".jsx": "typescript", ".ts": "typescript", ".tsx": "typescript",
    ".c": "cpp", ".h": "cpp", ".cpp": "cpp", ".hpp": "cpp", ".cc": "cpp",
    ".cxx": "cpp", ".cu": "cpp", ".cuh": "cpp", ".m": "matlab",
    ".sv": "systemverilog", ".svh": "systemverilog", ".v": "systemverilog",
}
CONTEXT_PATH = f"{LOCAL}/intelligence/serena-context.yml"
HOME_PATH = f"{LOCAL}/intelligence/serena"
CONTEXT = (
    "description: AEK repository-scoped symbolic read operations\n"
    "prompt: null\n"
    "single_project: true\n"
    "fixed_tools:\n"
    + "".join(f"  - {tool}\n" for tool in TOOLS.values())
)


def setup(root: Path, cfg: dict, host: str, *, write_context=False) -> dict:
    if not cfg["serena"]:
        raise Error("Enable intelligence.serena before preparing a host configuration")
    command = trusted_command("serena", root)
    if not command or Path(command).suffix.lower() in {".cmd", ".bat", ".ps1"}:
        raise Error("Install Serena externally and put its executable on the trusted PATH")
    destination = project_path(root, CONTEXT_PATH)
    home = project_path(root, HOME_PATH)
    changes = None
    if write_context:
        from aek.installation import apply_files

        changes = apply_files(root, {CONTEXT_PATH: CONTEXT}, False)
    entry = {
        "command": command,
        "args": [
            "start-mcp-server", "--project", str(root), "--context", str(destination),
            "--language-backend", "LSP", "--agent-interface", "tools", "--transport", "stdio",
            "--enable-web-dashboard", "false", "--open-web-dashboard", "false",
            "--enable-gui-log-window", "false",
        ],
        "env": {"SERENA_HOME": str(home)},
    }
    return {
        "host": host, "context": {"path": str(destination), "content": CONTEXT, "files": changes},
        "config": (
            {"mcp_servers": {"serena": entry}} if host == "codex"
            else {"mcpServers": {"serena": {"type": "stdio", **entry}}}
        ),
        "transport": "local stdio", "activation": "manual host approval",
        "tools": list(TOOLS.values()),
    }


def operation(
    root: Path, cfg: dict, intent: str, term: str, path: str | None,
    language: str | None, host_tools: list[str], budget: int, limit: int,
) -> tuple[dict | None, str]:
    if not cfg["serena"]:
        return None, "Serena is disabled in project configuration"
    tool = TOOLS[intent]
    if not trusted_command("serena", root):
        return None, "Serena executable is unavailable"
    if path and path not in source.inventory(root, cfg):
        return None, "The requested Serena file is outside the source scope"
    detected = LANGUAGES.get(Path(path).suffix.lower()) if path else language
    if detected not in LANGUAGES.values():
        return None, "No recognized language selected. Specify an eligible path or language"
    if not path and intent != "definition":
        return None, "This Serena operation needs the defining file or overview path"
    if tool not in host_tools:
        return None, f"The host has not confirmed {tool} and a working language server"
    args = {"max_answer_chars": min(budget * 4, 16000)}
    if path:
        args["relative_path"] = path
    if intent == "definition":
        args |= {"name_path_pattern": term, "include_body": False, "depth": 0, "max_matches": limit}
    elif intent in {"references", "implementation"}:
        args["name_path"] = term
    else:
        args["depth"] = 0
    return {
        "interface": "host MCP", "tool": tool, "arguments": args, "language": detected,
        "preflight": "Confirm the active root, tool schema, scope and language server in the host.",
    }, "The configured host advertised the relevant read operation"


def normalize(root: Path, config: dict, name: str, limit: int, *, path=None) -> tuple[list[dict], dict]:
    """Read bounded MCP JSON, retaining only scoped source and symbol metadata."""
    payload = project_path(root, name)
    with payload.open("rb") as handle:
        raw = handle.read(500_001)
    if len(raw) > 500_000:
        raise Error("Serena response exceeds 500 KB")
    try:
        document = json.loads(raw)
    except (ValueError, RecursionError):
        raise Error("Serena response is not valid JSON") from None
    files = set(source.inventory(root, config, code_only=True))
    if path:
        files.intersection_update([path])
    hits = {}
    shortened = False

    def visit(item, inherited=None, depth=0):
        nonlocal shortened
        if depth > 10 or len(hits) > limit:
            shortened = True
            return
        if isinstance(item, list):
            for element in item:
                visit(element, inherited, depth + 1)
            return
        if not isinstance(item, dict) or item.get("isError"):
            return
        if item.get("type") == "text" and isinstance(value := item.get("text"), str):
            for prefix in ("Shortened result:\n", "References without surrounding lines:\n"):
                if value.startswith(prefix):
                    value = value.removeprefix(prefix)
                    shortened = True
                    break
            try:
                visit(json.loads(value), inherited, depth + 1)
            except (ValueError, RecursionError):
                shortened = True
            return
        relative = item.get("relative_path", inherited)
        if isinstance(relative, str):
            relative = relative.replace("\\", "/")
        if isinstance(relative, str) and relative in files:
            symbol = item.get("name_path", item.get("name"))
            if isinstance(symbol, str):
                body = item.get("body_location")
                line = item.get("reference_line", body.get("start_line") if isinstance(body, dict) else None)
                pos = line + 1 if type(line) is int and 0 <= line < 1_000_000 else None
                symbol = redact(symbol)[:300]
                hits[(relative, symbol, pos)] = {"path": relative, "symbol": symbol, "line": pos}
        for key, child in item.items():
            possible = key.replace("\\", "/")
            if possible in files:
                if isinstance(child, list) and all(isinstance(label, str) for label in child):
                    for label in child[:limit + 1]:
                        visit({"name_path": label}, possible, depth + 1)
                    shortened = shortened or len(child) > limit
                else:
                    visit(child, possible, depth + 1)
            elif key in {"result", "structuredContent", "content", "symbols", "children", "references"} or (
                inherited and isinstance(child, (dict, list))
            ):
                visit(child, relative, depth + 1)

    visit(document)
    if not hits:
        raise Error("Serena response contains no eligible symbol locations")
    return list(hits.values())[:limit], {
        "freshness": "host supplied; verify against current source", "truncated": shortened or len(hits) > limit,
    }
