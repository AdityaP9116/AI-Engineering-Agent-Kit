"""Private Graphify lifecycle and selective traversal of validated graph artifacts."""

from __future__ import annotations

import json
import platform
import re
import subprocess
import tempfile
from collections import defaultdict, deque
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from aek import intelligence_source as source
from aek.core import LOCAL, Error, Store, get, now, project_path, put, redact, trusted_command

VERSION = "0.9.114"
UPSTREAM_GRAPH = "graphify-out/graph.json"
KIND = "intelligence-index"
DIRECTORY = f"{LOCAL}/intelligence"
MAX_GRAPH = 16_000_000
TIMEOUT = 120
CONFIDENCE = {"EXTRACTED", "INFERRED", "AMBIGUOUS"}


def _env() -> dict:
    return source.tool_environment() | {
        "GRAPHIFY_BACKEND": "none", "GRAPHIFY_QUERY_LOG_DISABLE": "1", "GRAPHIFY_NO_TIPS": "1",
        "PYTHONUTF8": "1", "PYTHONNOUSERSITE": "1",
    }


def version(root: Path) -> tuple[str, str]:
    command = trusted_command("graphify", root)
    if not command or Path(command).suffix.lower() in {".cmd", ".bat", ".ps1"}:
        raise Error("Graphify executable not found on the trusted PATH")
    with tempfile.TemporaryDirectory(prefix="aek-graphify-version-") as scratch:
        try:
            result = subprocess.run(
                [command, "--version"], cwd=scratch, env=_env(), stdin=subprocess.DEVNULL,
                capture_output=True, timeout=10, check=False, text=True, encoding="utf-8",
            )
        except (subprocess.TimeoutExpired, UnicodeError):
            raise Error("Graphify version check failed") from None
    found = re.fullmatch(r"graphify ([\d.]+)", result.stdout.strip())
    if result.returncode or not found or found[1] != VERSION:
        raise Error(f"Install the verified Graphify {VERSION} release or import an existing graph")
    return command, found[1]


def _artifact(path: Path) -> tuple[dict, str]:
    with path.open("rb") as handle:
        raw = handle.read(MAX_GRAPH + 1)
    if len(raw) > MAX_GRAPH:
        raise Error("Graphify artifact exceeds 16 MB. Narrow the indexing scope")
    try:
        obj = json.loads(raw)
    except (ValueError, UnicodeError, RecursionError):
        raise Error("Malformed Graphify artifact") from None
    if not isinstance(obj, dict):
        raise Error("Expected a Graphify JSON object")
    return obj, source.digest(raw)


def _path(value, allowed: dict, stage: Path | None) -> str | None:
    if not isinstance(value, str):
        return None
    name = value.replace("\\", "/")
    candidate = Path(name)
    if candidate.is_absolute():
        if stage is None:
            return None
        try:
            name = candidate.relative_to(stage).as_posix()
        except ValueError:
            return None
    return name if name in allowed else None


def _line(value) -> int | None:
    match = re.match(r"^L([1-9][0-9]{0,8})(?:$|[-:])", value) if isinstance(value, str) else None
    return int(match[1]) if match else None


def _label(value) -> str:
    return redact(value)[:300] if isinstance(value, str) else ""


def parse(graph: dict, allowed: dict, stage: Path | None = None) -> dict:
    """Accept raw edges and NetworkX links. Drop paths outside the approved inventory."""
    nodes, links = graph.get("nodes"), graph.get("links", graph.get("edges"))
    if not isinstance(nodes, list) or not isinstance(links, list) or len(nodes) > 100_000 or len(links) > 200_000:
        raise Error("Expected bounded Graphify nodes and links or edges")
    mapped = {}
    seen = set()
    for item in nodes:
        if not isinstance(item, dict) or not isinstance(key := item.get("id"), str) or not 1 <= len(key) <= 1000:
            raise Error("Invalid Graphify node identifier")
        if key in seen:
            raise Error("Duplicate Graphify node identifier")
        seen.add(key)
        path = _path(item.get("source_file"), allowed, stage)
        if path and redact(key) == key:
            mapped[key] = {
                "path": path, "symbol": _label(item.get("label")), "line": _line(item.get("source_location")),
            }
    edges = []
    for item in links:
        if not isinstance(item, dict):
            raise Error("Malformed Graphify relationship")
        start, end = item.get("source"), item.get("target")
        if not isinstance(start, str) or not isinstance(end, str):
            raise Error("Invalid Graphify relationship endpoint")
        if start not in mapped or end not in mapped:
            continue
        path = _path(item.get("source_file"), allowed, stage)
        if not path:
            continue
        confidence = item.get("confidence")
        edges.append({
            "from": start, "to": end, "path": path, "line": _line(item.get("source_location")),
            "relation": _label(item.get("relation")), "confidence": (
                confidence if isinstance(confidence, str) and confidence in CONFIDENCE else "unknown"
            ),
        })
    if not mapped:
        raise Error("Graphify graph contains no nodes from the approved source scope")
    return {"nodes": mapped, "edges": edges}


def _loc(root: Path, key: str) -> Path:
    return project_path(root, f"{DIRECTORY}/{key}")


def _metadata(root: Path, cfg: dict, release: str, hashes: dict) -> dict:
    return source.revision(root) | {
        "os": platform.system(), "machine": platform.machine(), "version": release,
        "scope": {key: cfg[key] for key in ("include", "exclude")}, "files": hashes,
    }


def _receipt(root: Path) -> dict | None:
    store = Store(root)
    with store.transaction(write=False) as conn:
        return get(conn, KIND, "graphify")


def _was_interrupted(record: dict) -> bool:
    return datetime.fromisoformat(now()) - datetime.fromisoformat(record["updated"]) > timedelta(
        seconds=TIMEOUT + 180,
    )


def inspect(root: Path, cfg: dict) -> dict:
    upstream = _loc_input(root, UPSTREAM_GRAPH)
    available = bool(trusted_command("graphify", root))
    if not cfg["graphify"]:
        return {"state": "disabled", "available": available, "upstream_artifact": upstream}
    rec = _receipt(root)
    if not rec:
        return {
            "state": "not-initialized" if available or upstream else "unavailable",
            "available": available, "upstream_artifact": upstream,
        }
    base = {k: v for k, v in rec.items() if k not in {"metadata", "file", "nonce"}}
    base |= {"available": available, "upstream_artifact": upstream}
    if rec["state"] == "updating" and _was_interrupted(rec):
        return base | {"state": "failed", "reason": "Index update was interrupted"}
    if rec["state"] != "ready":
        return base
    if rec.get("imported"):
        return base | {"state": "stale", "reason": "Imported graph has unverified freshness"}
    if not _loc(root, rec["file"]).is_file():
        return base | {"state": "failed", "reason": "Private graph artifact is missing"}
    if not available:
        return base | {"state": "unavailable", "reason": "Graphify version cannot be checked"}
    try:
        _, release = version(root)
    except Error as exc:
        return base | {"state": "unavailable", "reason": str(exc)}
    hashes, _ = source.graph_inputs(root, cfg)
    current = _metadata(root, cfg, release, hashes)
    if current != rec["metadata"]:
        return base | {"state": "stale", "reason": "Branch, source bytes, scope, platform or tool changed"}
    return base


def _loc_input(root: Path, relative: str) -> str | None:
    try:
        path = project_path(root, relative)
        return relative if path.is_file() else None
    except (Error, OSError):
        return None


def build(root: Path, cfg: dict, *, force=False, import_path=None) -> dict:
    if not cfg["graphify"]:
        raise Error("Enable intelligence.graphify before requesting an index")
    if not force and not import_path:
        current = inspect(root, cfg)
        if current["state"] == "ready":
            return current | {"reused": True}
    store = Store(root)
    nonce = uuid4().hex
    with store.transaction() as conn:
        prev = get(conn, KIND, "graphify")
        if prev and prev["state"] == "updating" and not _was_interrupted(prev):
            raise Error("An index update is already in progress")
        put(conn, KIND, "graphify", {"state": "updating", "nonce": nonce, "updated": now()}, replace=True)

    def finish(record):
        with store.transaction() as conn:
            current = get(conn, KIND, "graphify")
            if not current or current["nonce"] != nonce:
                raise Error("Index update receipt was superseded")
            return put(conn, KIND, "graphify", record | {"nonce": nonce, "updated": now()}, replace=True)

    try:
        initial = source.revision(root)
        with tempfile.TemporaryDirectory(prefix="aek-graphify-index-") as workspace:
            stage = Path(workspace).resolve()
            if stage.is_relative_to(root.resolve()):
                raise Error("Graphify staging needs a temporary directory outside the worktree")
            if import_path:
                upstream, _ = _artifact(project_path(root, import_path))
                hashes, skipped = source.graph_inputs(root, cfg)
                graph = parse(upstream, hashes)
                metadata = None
            else:
                command, release = version(root)
                hashes, skipped = source.graph_inputs(root, cfg, stage)
                if not hashes:
                    raise Error("No eligible source files in the indexing scope")
                try:
                    result = subprocess.run(
                        [command, "update", ".", "--no-cluster"], cwd=stage, env=_env(),
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        timeout=TIMEOUT, check=False,
                    )
                except subprocess.TimeoutExpired:
                    raise Error("Graphify indexing timed out") from None
                if result.returncode:
                    raise Error(f"Graphify local indexing exited with status {result.returncode}")
                upstream, _ = _artifact(project_path(stage, UPSTREAM_GRAPH))
                graph = parse(upstream, hashes, stage)
                after, _ = source.graph_inputs(root, cfg)
                if after != hashes or source.revision(root) != initial:
                    raise Error("Index inputs changed during extraction. Rebuild from a stable snapshot")
                metadata = _metadata(root, cfg, release, hashes)
            name = f"graph-{nonce}.json"
            encoded = json.dumps(graph, separators=(",", ":")).encode()
            if len(encoded) > MAX_GRAPH:
                raise Error("Scoped graph exceeds 16 MB")
            artifact = _loc(root, name)
            artifact.parent.mkdir(parents=True, exist_ok=True)
            with artifact.open("xb") as handle:
                handle.write(encoded)
            record = finish({
                "state": "ready", "file": name, "metadata": metadata, "imported": bool(import_path),
                "digest": source.digest(encoded), "profile": platform.system(),
                "revision": initial["revision"] if metadata else None,
                "branch": initial["branch"] if metadata else None, "version": VERSION if metadata else None,
                "nodes": len(graph["nodes"]), "edges": len(graph["edges"]), "indexed_files": len(hashes),
                "files_skipped": skipped,
            })
            return {k: v for k, v in record.items() if k not in {"metadata", "file", "nonce"}} | {
                "state": "stale" if import_path else "ready", "reused": False,
            }
    except (Error, OSError, ValueError) as exc:
        if isinstance(exc, Error):
            reason = str(exc)
        elif isinstance(exc, OSError):
            reason = (
                f"Graphify could not access input, artifact or temporary files. "
                f"{type(exc).__name__}. Check filesystem permissions and available disk space"
            )
        else:
            reason = "Graphify artifact could not be built or read"
        finish({"state": "failed", "reason": redact(reason)})
        raise Error(reason) from None


def query(
    root: Path, cfg: dict, term: str, intent: str, limit: int, depth: int, target=None,
    *, path=None, allow_stale=False, evaluated=None,
):
    state = evaluated if evaluated is not None else inspect(root, cfg)
    if state["state"] != "ready" and not (allow_stale and state["state"] == "stale"):
        raise Error(f"Graphify index is {state['state']}. Inspect status or refresh the graph")
    rec = _receipt(root)
    if not rec or rec.get("digest") != state.get("digest"):
        raise Error("Graph changed after freshness verification")
    graph, digest = _artifact(_loc(root, rec["file"]))
    if digest != rec["digest"]:
        raise Error("Private graph digest changed. Rebuild or import again")
    nodes = graph["nodes"]
    eligible = set(source.inventory(root, cfg, code_only=True))
    if path:
        eligible = {name for name in eligible if name == path or name.startswith(f"{path}/")}
    nodes = {key: node for key, node in nodes.items() if node["path"] in eligible}

    def select(value: str):
        if value in nodes:
            return value
        matches = [
            key for key, node in nodes.items()
            if value.casefold() in {node["symbol"].casefold().removesuffix("()"), node["path"].casefold()}
        ]
        if len(matches) != 1:
            raise Error("Graph seed missing or ambiguous. Use a unique symbol or Graphify node ID")
        return matches[0]

    start = select(term)
    end = select(target) if target else None
    parents = {}
    adjacent = defaultdict(list)
    for edge in graph["edges"]:
        a, b = edge["from"], edge["to"]
        if a not in nodes or b not in nodes or edge["path"] not in eligible:
            continue
        if intent != "impact":
            adjacent[a].append((b, edge))
        if intent in {"impact", "architecture", "path"}:
            adjacent[b].append((a, edge))
    queue = deque([(start, 0)])
    visited = {start}
    selected = []
    truncated = False
    while queue:
        key, distance = queue.popleft()
        if key == end:
            break
        if distance >= depth:
            if any(peer not in visited for peer, _ in adjacent[key]):
                truncated = True
            continue
        for peer, edge in adjacent[key]:
            if peer in visited:
                continue
            if len(visited) > (2000 if end else limit):
                truncated = True
                break
            visited.add(peer)
            parents[peer] = (key, edge)
            selected.append((key, peer, edge))
            queue.append((peer, distance + 1))
    if end:
        if end not in visited:
            raise Error("Path not found within the requested graph bounds")
        selected = []
        node = end
        while node != start:
            previous, edge = parents[node]
            selected.append((previous, node, edge))
            node = previous
        selected.reverse()
    hashes = rec["metadata"]["files"] if rec["metadata"] else {}
    root_hit = nodes[start] | {"match": "seed", "sha256": hashes.get(nodes[start]["path"])}
    hits = [root_hit]
    for a, b, edge in selected:
        hits.append(nodes[b] | {
            "from_id": _label(a), "to_id": _label(b),
            "from_symbol": nodes[a]["symbol"], "from_path": nodes[a]["path"],
            "relation": edge["relation"], "edge_path": edge["path"], "edge_line": edge["line"],
            "confidence": edge["confidence"], "sha256": hashes.get(nodes[b]["path"]),
            "edge_sha256": hashes.get(edge["path"]), "direction": "forward" if edge["from"] == a else "reverse",
        })
    return hits[:limit], {
        "truncated": truncated or len(hits) > limit, "freshness": state["state"],
        "graph_revision": rec["revision"], "graph_digest": rec["digest"],
        "limitation": "Graph relationships require verification against original source.",
    }
