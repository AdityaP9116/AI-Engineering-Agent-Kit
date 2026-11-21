"""Opt-in contract tests using real upstream installers and synthetic input."""

import os
import runpy
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "examples/codebase_intelligence_benchmark.py"


@pytest.mark.skipif(os.environ.get("AEK_LIVE_GRAPHIFY") != "1", reason="Requires pinned external Graphify")
def test_live_graphify(tmp_path):
    bench = runpy.run_path(str(BENCH))
    cli = bench["cli"]
    bench["fixture"](tmp_path, graphify=True, serena=False)
    built = cli(tmp_path, "intelligence", "index")
    assert built["state"] == "ready" and built["nodes"] >= 4
    assert cli(tmp_path, "intelligence", "index")["reused"]
    hit = cli(tmp_path, "intelligence", "query", "tile_kernel", "--intent", "impact", "--depth", "4")
    assert hit["backend"] == "graphify"
    assert any(row["path"] == "wrapper.py" for row in hit["records"])
    dependent = cli(tmp_path, "intelligence", "query", "launch", "--intent", "dependencies", "--depth", "3")
    assert dependent["backend"] == "graphify"
    assert any(row["path"] == "kernel.py" for row in dependent["records"])
    path = tmp_path / "kernel.py"
    path.write_text(path.read_text(encoding="utf-8").replace("value + 1", "value + 2"), encoding="utf-8")
    assert cli(tmp_path, "intelligence", "status")["graphify"]["state"] == "stale"


@pytest.mark.skipif(os.environ.get("AEK_LIVE_SERENA") != "1", reason="Requires installed Serena and Python LSP")
def test_live_serena_host(tmp_path):
    import json

    bench = runpy.run_path(str(BENCH))
    cli = bench["cli"]
    bench["fixture"](tmp_path, graphify=False, serena=True)
    config = cli(tmp_path, "intelligence", "serena-config", "--host", "codex", "--write-context")
    host = bench["Host"](tmp_path, config["config"]["mcp_servers"]["serena"])
    try:
        assert "find_symbol" in host.tools
        response = host.request("tools/call", {
            "name": "find_symbol",
            "arguments": {"name_path_pattern": "tile_kernel", "relative_path": "kernel.py"},
        })
    finally:
        host.close()
    path = tmp_path / ".aek/local/host-result.json"
    path.write_text(json.dumps(response), encoding="utf-8")
    hit = cli(tmp_path, "intelligence", "query", "tile_kernel", "--intent", "definition",
              "--serena-result", ".aek/local/host-result.json")
    assert hit["backend"] == "serena"
    assert any(row["path"] == "kernel.py" for row in hit["records"])
