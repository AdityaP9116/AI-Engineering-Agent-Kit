"""Compare retrieval on identical synthetic cases. Live tools require --live."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import queue
import subprocess
import tempfile
import threading
from pathlib import Path
from time import perf_counter

from aek import intelligence, intelligence_serena, intelligence_source, knowledge
from aek.cli import main
from aek.core import Error

FILES = {
    "kernel.py": "def tile_kernel(value: int) -> int:\n    return value + 1\n",
    "wrapper.py": "from kernel import tile_kernel\n\ndef launch(value: int) -> int:\n    return tile_kernel(value)\n",
    "pipeline.py": "from wrapper import launch\n\ndef run_pipeline(value: int) -> int:\n    return launch(value)\n",
    "review.py": "from pipeline import run_pipeline\n\ndef check(value: int) -> bool:\n    return run_pipeline(value) > value\n",
}
CASES = (
    ("Locate definition", "definition", "tile_kernel", None, {"kernel.py"}),
    ("Find relevant callers", "references", "tile_kernel", "kernel.py", {"wrapper.py"}),
    ("Find dependent modules", "impact", "tile_kernel", None, {"wrapper.py", "pipeline.py"}),
    ("Trace an implementation", "path", "check", "tile_kernel", {"review.py", "pipeline.py", "wrapper.py", "kernel.py"}),
    ("Identify change impact", "impact", "launch", None, {"pipeline.py", "review.py"}),
    ("Recover architectural context", "architecture", "run_pipeline", None, {"pipeline.py", "wrapper.py", "review.py"}),
)


def cli(root: Path, *args: str) -> dict:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(["--root", str(root), *args])
    if code:
        raise Error(err.getvalue().strip() or f"AEK returned status {code}")
    return json.loads(out.getvalue())


def fixture(root: Path, *, graphify: bool, serena: bool) -> None:
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True, timeout=15)
    for name, content in FILES.items():
        (root / name).write_text(content, encoding="utf-8")
    cli(root, "init", "--id", "codebase-benchmark")
    with (root / ".aek/project.toml").open("a", encoding="utf-8") as handle:
        handle.write(
            f"\n[intelligence]\ngraphify = {str(graphify).lower()}\nserena = {str(serena).lower()}\n"
            'include = ["*.py"]\n'
        )


class Host:
    """Minimal stdio client for this trusted synthetic fixture only."""

    def __init__(self, root: Path, entry: dict):
        env = intelligence_source.tool_environment() | entry["env"]
        self.messages = queue.Queue()
        self.sequence = 0
        self.calls = 0
        self.process = subprocess.Popen(
            [entry["command"], *entry["args"]], cwd=root, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8",
        )
        threading.Thread(target=self._receive, daemon=True).start()
        try:
            self.request("initialize", {
                "protocolVersion": "2025-06-18", "capabilities": {},
                "clientInfo": {"name": "aek-fixture", "version": "1"},
            })
            self._send({"method": "notifications/initialized"})
            self.tools = {item["name"] for item in self.request("tools/list", {})["tools"]}
            if not self.tools or self.tools - set(intelligence_serena.TOOLS.values()):
                raise Error("Serena advertised operations outside the read-only context")
        except Exception:
            self.close()
            raise

    def _receive(self):
        for line in self.process.stdout:
            self.messages.put(line[:500_001])
        self.messages.put(None)

    def _send(self, message):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        self.process.stdin.flush()

    def request(self, method, params):
        self.sequence += 1
        self.calls += 1
        self._send({"id": self.sequence, "method": method, "params": params})
        for _ in range(50):
            try:
                response = self.messages.get(timeout=35)
            except queue.Empty:
                raise Error("Serena host response timed out") from None
            if response is None:
                raise Error("Serena host stopped before responding")
            if len(response) > 500_000:
                raise Error("Serena host response exceeded the fixture limit")
            message = json.loads(response)
            if message.get("id") == self.sequence:
                if "error" in message:
                    raise Error("Serena host rejected a fixture request")
                return message["result"]
        raise Error("Serena host emitted too many unrelated messages")

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=12)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=10)
        self.process.stdout.close()


def _args(case, *, serena=False):
    _, intent, term, qualifier, _ = case
    args = ["query", term, "--intent", intent, "--limit", "12", "--depth", "5"]
    if intent == "path":
        args += ["--target", qualifier]
    if intent in {"definition", "references"}:
        if serena:
            args += ["--language", "python", "--host-tool", intelligence_serena.TOOLS[intent]]
        if intent == "references" and serena:
            args += ["--path", qualifier]
    return args


def _row(result, expected):
    paths = {row["path"] for row in result.get("records", []) if "path" in row}
    return paths & expected, paths - expected


def compare(root: Path, live: bool) -> dict:
    graph_available = live and bool(intelligence_source.trusted_command("graphify", root))
    serena_available = live and bool(intelligence_source.trusted_command("serena", root))
    fixture(root, graphify=graph_available, serena=serena_available)
    graph_state = {"status": "unavailable"}
    host_state = {"status": "unavailable"}
    host = None
    if graph_available:
        try:
            start = perf_counter()
            cli(root, "intelligence", "index")
            cold = (perf_counter() - start) * 1000
            start = perf_counter()
            reuse = cli(root, "intelligence", "index")
            graph_state = {"status": "verified", "cold_ms": round(cold, 2),
                           "warm_ms": round((perf_counter() - start) * 1000, 2), "reused": reuse["reused"]}
        except Error as exc:
            graph_state = {"status": "failed", "reason": str(exc)}
    if serena_available:
        try:
            config = cli(root, "intelligence", "serena-config", "--host", "codex", "--write-context")
            start = perf_counter()
            host = Host(root, config["config"]["mcp_servers"]["serena"])
            host_state = {
                "status": "verified", "startup_ms": round((perf_counter() - start) * 1000, 2),
                "setup_calls": host.calls, "tools": sorted(host.tools),
            }
        except (Error, OSError, ValueError) as exc:
            host_state = {"status": "failed", "reason": str(exc)}
    results = []
    try:
        for case in CASES:
            title, intent, _, _, expected = case
            for method in ("native", "native+serena", "native+graphify", "unified"):
                if method == "native+serena" and host is None:
                    results.append({"question": title, "method": method, "status": "unavailable"})
                    continue
                if method == "native+graphify" and graph_state["status"] != "verified":
                    results.append({"question": title, "method": method, "status": "unavailable"})
                    continue
                started = perf_counter()
                native_first = method in {"native+serena", "native+graphify"}
                executed = []
                if native_first:
                    executed.append(cli(root, "intelligence", *_args(case), "--backend", "native"))
                args = _args(case, serena=host is not None and method in {"unified", "native+serena"})
                if method == "native":
                    args += ["--backend", "native"]
                elif method == "native+graphify":
                    if intent not in intelligence.GRAPH_INTENTS:
                        args[args.index("--intent") + 1] = "architecture"
                    args += ["--backend", "graphify"]
                elif method == "native+serena" and intent not in {"definition", "references"}:
                    args += ["--backend", "native"]
                result = cli(root, "intelligence", *args)
                executed.append(result)
                calls = len(executed)
                if result["mode"] == "host-action" and host:
                    operation = result["operation"]
                    try:
                        response = host.request("tools/call", {
                            "name": operation["tool"], "arguments": operation["arguments"],
                        })
                        artifact = root / ".aek/local/benchmark-serena.json"
                        artifact.write_text(json.dumps(response), encoding="utf-8")
                        result = cli(root, "intelligence", *args, "--serena-result",
                                     artifact.relative_to(root).as_posix())
                        calls += 2
                    except (Error, OSError, ValueError) as exc:
                        result = cli(root, "intelligence", *_args(case), "--backend", "native")
                        result["host_error"] = str(exc)
                        calls += 2
                    executed.append(result)
                paths, extra = set(), set()
                for response in executed:
                    relevant, unexpected = _row(response, expected)
                    paths.update(relevant)
                    extra.update(unexpected)
                records = [item for response in executed for item in response["records"]]
                results.append({
                    "question": title, "method": method, "backend": result["backend"],
                    "status": "measured", "elapsed_ms": round((perf_counter() - started) * 1000, 2),
                    "calls": calls, "reference_coverage": len(paths) / len(expected),
                    "missing": sorted(expected - paths), "extra": sorted(extra),
                    "retrieved_bytes": len(json.dumps(records, ensure_ascii=False).encode()),
                    "estimated_context_tokens": knowledge.estimated_tokens(records),
                    "provider_input_tokens": None, "host_error": result.get("host_error"),
                })
    finally:
        if host:
            host.close()
    return {"graphify": graph_state, "serena": host_state, "cases": results}


def main_benchmark():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Run installed upstream tools on synthetic files")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="aek-codebase-bench-", ignore_cleanup_errors=True) as tmp:
        print(json.dumps(compare(Path(tmp), args.live), indent=2))


if __name__ == "__main__":
    main_benchmark()
