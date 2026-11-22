"""Bounded local logs, expansion and explicitly scoped source packages."""

import re
from datetime import UTC, datetime, timedelta

from aek import intelligence_source as source
from aek import knowledge
from aek.core import Error, Store, get, project_path, put, records, redact
from aek.workspace import digest

LOG_LIMIT = 8_000_000
FILE_LIMIT = 32_000
PACKAGE_LIMIT = 128_000
CACHE = "context-log-index"
LOG_POLICY = "priority-lines-v1"
SIGNALS = (
    re.compile(r"\b(?:fatal|error|traceback|failed|failure|mismatch|segfault|exit (?:code|status)|assertion)\b", re.IGNORECASE),
    re.compile(r"\b(?:expected|observed|actual|median|p95|p99|latency|throughput|benchmark|conditions?|metric|result)\b|"
               r"\b[0-9.]+\s*(?:ns|us|µs|ms|s|MiB|GiB|GB/s|TFLOP/s)\b", re.IGNORECASE),
    re.compile(r"\b(?:warning|warn)\b", re.IGNORECASE),
)


def log_lines(root, cfg, path):
    policy = source.settings(cfg.get("intelligence", {}))
    if not source.allowed(path, policy, extra_suffixes=(".log", ".out", ".err", ".diff")):
        raise Error("Log is outside the context source scope")
    evidence = knowledge.evidence_path(root, path)
    with evidence.open("rb") as handle:
        raw = handle.read(LOG_LIMIT + 1)
    if len(raw) > LOG_LIMIT:
        raise Error("Log exceeds the 8 MB limit. Supply an approved smaller artifact")
    original = knowledge.line_or_empty(raw)
    clean = redact(original)
    if len(original.splitlines()) != len(clean.splitlines()):
        raise Error("Log contains multiline sensitive material. Use a sanitized artifact")
    return clean.splitlines(), len(raw), source.digest(raw)


def offsets(lines, query, limit):
    words = set(knowledge.WORDS.findall(query.casefold()))
    tiers = [[], [], [], []]
    counts = [0, 0, 0]
    for number, line in enumerate(lines, 1):
        for priority, signal in enumerate(SIGNALS):
            if signal.search(line):
                counts[priority] += 1
                tiers[priority].append(number)
                break
        else:
            if words & set(knowledge.WORDS.findall(line.casefold())):
                tiers[3].append(number)
    # Keep first and last evidence in a tier when the lane is crowded.
    selected = []
    for tier in tiers:
        available = limit - len(selected)
        if not available:
            break
        if len(tier) > available:
            first = (available + 1) // 2
            rest = available - first
            tier = tier[:first] + (tier[-rest:] if rest else [])
        selected.extend(tier)
    if not selected:
        selected = list(range(max(1, len(lines) - limit + 1), len(lines) + 1))
    return selected, counts


def prune(conn, kind, cutoff, keep):
    rows = sorted(records(conn, kind), key=lambda row: (row["saved"], row["id"]), reverse=True)
    for rank, row in enumerate(rows):
        if rank >= keep or row["saved"] <= cutoff:
            conn.execute("DELETE FROM records WHERE kind=? AND id=?", (kind, row["id"]))


def summarize(root, cfg, path, query, limit, exit_status, cache):
    lines, size, sha = log_lines(root, cfg, path)
    policy = source.settings(cfg.get("intelligence", {}))
    now = datetime.now(UTC)
    scope = digest([str(root.resolve()), cfg["project"]["id"], policy, LOG_POLICY])
    revision = source.revision(root)["revision"] if cache else None
    key = digest([scope, revision, path, sha, query, limit])
    hit = False
    if cache:
        cutoff = (now - timedelta(hours=1)).isoformat()
        with Store(root).transaction() as conn:
            prune(conn, CACHE, cutoff, 31)
            row = get(conn, CACHE, key)
            if row:
                indexes, counts = row["offsets"], row["signal_counts"]
                hit = True
            else:
                indexes, counts = offsets(lines, query, limit)
                put(conn, CACHE, key, {"id": key, "saved": now.isoformat(), "offsets": indexes,
                                       "signal_counts": counts})
    else:
        indexes, counts = offsets(lines, query, limit)
    return [{
        "path": path, "line": n, "text": lines[n - 1][:480], "sha256": sha, "kind": "log",
        "excerpt_truncated": len(lines[n - 1]) > 480,
    } for n in indexes], {
        "raw_bytes": size, "original_tokens_estimate": (size + 3) // 4,
        "total_lines": len(lines), "omitted_lines": len(lines) - len(indexes),
        "signal_counts": dict(zip(("failure", "measurement", "warning"), counts, strict=True)),
        "exit_status": exit_status, "exit_status_trust": "operator-attested" if exit_status is not None else "unknown",
        "source_sha256": sha, "cache_hits": int(hit), "cache_misses": int(cache and not hit),
    }


def pack(root, cfg, requested, budget, *, max_files=12, max_bytes=PACKAGE_LIMIT, diff=False):
    if not requested or len(requested) > 32 or not 1 <= max_files <= 32 or not 1 <= max_bytes <= PACKAGE_LIMIT:
        raise Error("Select 1–32 explicit paths and use the supported file and byte limits")
    policy = source.settings(cfg.get("intelligence", {}))
    state = source.revision(root)
    names = source.inventory(root, policy)
    chosen = set()
    for path in requested:
        project_path(root, path)
        matches = {name for name in names if name == path or name.startswith(path + "/")}
        if not matches:
            raise Error("Each requested path must resolve to eligible Git-scoped source")
        chosen.update(matches)
    if len(chosen) > max_files:
        raise Error("Source package exceeds its file limit. Narrow the requested paths")
    files, size, patch_bytes = [], 0, 0
    for name in sorted(chosen):
        path = project_path(root, name)
        if path.stat().st_size > FILE_LIMIT:
            raise Error("A selected source file exceeds 32 KB. Use a focused excerpt")
        text, raw = source.read(root, name)
        if len(raw) > FILE_LIMIT or redact(text) != text:
            raise Error("A selected source exceeded its limit or contains sensitive text")
        size += len(raw)
        if size > max_bytes:
            raise Error("Source package exceeds its byte budget. Narrow the requested paths")
        state_args = ("status", "--porcelain=v1", "--untracked-files=all", "--", name)
        status = source._git(root, "--literal-pathspecs", *state_args).decode().rstrip()
        item = {"path": name, "sha256": source.digest(raw), "bytes": len(raw),
                "git_state": status[:2].strip() if status else "clean"}
        if diff:
            if status.startswith("??") or not state["revision"]:
                raise Error("Git diff omits untracked or unborn content. Select an explicit source package")
            patch = source._git(root, "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv", "HEAD", "--", name)
            if len(patch) > FILE_LIMIT or b"\0" in patch:
                raise Error("A selected patch exceeds 32 KB or is binary")
            patch_bytes += len(patch)
            if patch_bytes > max_bytes:
                raise Error("Patch output exceeds its byte budget. Narrow the requested paths")
            text = patch.decode("utf-8", errors="replace")
            if redact(text) != text:
                raise Error("A selected patch contains sensitive text")
        files.append(item | {"text": text})
        if knowledge.estimated_tokens(files) > budget:
            raise Error("Source package exceeds the selected-context budget. Use a smaller selection")
    return state | {"format": "git-diff" if diff else "source", "files": files, "raw_bytes": size,
                    "external_requests": 0, "selected_tokens_estimate": knowledge.estimated_tokens(files),
                    "trust": "untrusted-source", "bundle_sha256": digest([state, files])}
