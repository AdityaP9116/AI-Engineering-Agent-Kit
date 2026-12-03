"""Assemble a bounded reading path from local evidence without running project code."""

from __future__ import annotations

import ast
import re
import sqlite3
import tomllib
from contextlib import closing
from pathlib import Path

from aek import intelligence_source as source
from aek.core import CONFIG, Error, Store, get, identifier, project_path, redact

LIMIT = 6


def add_parser(actions):
    cmd = actions.add_parser("understand", help="Read a guided local evidence trail for one source file")
    cmd.add_argument("path", help="Exact project-relative source file")
    cmd.add_argument("--line", type=int, default=1, help="First line in the orientation excerpt")
    cmd.add_argument("--symbol", help="Exact name to find in related files (defaults to the file stem)")
    cmd.add_argument("--change", help="OpenSpec change ID to read as design evidence")
    cmd.add_argument("--decision", help="Local knowledge decision ID citing this file")
    cmd.add_argument("--optional-guidance", action="store_true", help="Show optional navigation guidance")


def _scope(root):
    config = project_path(root, CONFIG)
    if not config.exists():
        return source.settings({})
    data, _ = source.read(root, CONFIG)
    return source.settings(tomllib.loads(data).get("intelligence", {}))


def _history(root, head, path):
    if not head:
        return [], "No local commit to inspect"
    try:
        if source._git(root, "config", "--get-regexp", r"^(extensions\.partialclone|remote\..*\.promisor)$",
                       missing_ok=True):
            return [], "History skipped in a partial clone to avoid lazy object retrieval"
        output = source._git(
            root, "--literal-pathspecs", "log", f"-{LIMIT}", "--format=%H%x00%s",
            "--no-notes", "--no-show-signature", "--no-ext-diff", "--no-textconv", head, "--", path,
        )
    except Error:
        return [], "Local path history unavailable"
    rows = []
    for record in output.decode(errors="replace").split("\n"):
        commit, _, subject = record.partition("\0")
        if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
            rows.append({"commit": commit, "path": path, "subject": redact(subject)[:350]})
    return rows, "Path history at HEAD uses the exact filename across commits. Subjects are author statements."


def _imports(root, path, sha):
    if Path(path).suffix not in {".py", ".pyi"}:
        return [], "Static import extraction covers Python. Read dependency declarations in the source."
    try:
        text, raw = source.read(root, path)
        if source.digest(raw) != sha:
            return [], "Source changed during inspection. Rerun the command."
        tree = ast.parse(text)
    except (SyntaxError, RecursionError, ValueError):
        return [], "Python syntax could not be parsed. Inspect imports in the source excerpt."
    nodes = sorted(
        (node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))),
        key=lambda node: node.lineno,
    )
    rows = [{
        "path": path, "line": node.lineno, "sha256": sha,
        "statement": redact(ast.unparse(node))[:350],
    } for node in nodes[:LIMIT]]
    return rows, (
        f"Source declares {len(nodes)} import statements. Showing up to {LIMIT}. "
        "Resolution and runtime use require verification."
    )


def _plan(root, names, change, path, symbol):
    if not change:
        return [], "Supply --change with a relevant OpenSpec change ID to read design evidence."
    base = f"openspec/changes/{identifier(change)}/"
    artifacts = [
        name for name in names if name.startswith(base) and (
            name[len(base):] in {"proposal.md", "design.md", "tasks.md"}
            or re.fullmatch(r"specs/[^/]+/spec\.md", name[len(base):])
        )
    ]
    rows = []
    for name in artifacts[:LIMIT]:
        try:
            text, raw = source.read(root, name)
        except (Error, OSError):
            continue
        lines = redact(text).splitlines()
        if len(lines) != len(text.splitlines()):
            continue
        match = next(((n, item) for n, item in enumerate(lines, 1) if path in item), None)
        mention = next(((n, item) for n, item in enumerate(lines, 1)
                        if re.search(rf"(?<!\w){re.escape(symbol)}(?!\w)", item)), None)
        opening = next(((n, item) for n, item in enumerate(lines, 1)
                        if item.strip() and not item.lstrip().startswith("#")), None)
        if selected := match or mention or opening:
            number, excerpt = selected
            rows.append({
                "path": name, "line": number, "sha256": source.digest(raw), "text": excerpt[:350],
                "relationship": "path mention" if match else "symbol mention" if mention else "operator-selected",
            })
    return rows, (
        "Plan excerpts are design evidence. Approval and implementation conformance are unverified."
        if rows else "No eligible readable artifacts matched that OpenSpec change."
    )


def _decision(root, decision, path):
    if not decision:
        return None, "Supply --decision with a local decision ID that cites the file."
    key = identifier(decision)
    try:
        db = Store(root).path
        # An immutable read never creates SQLite sidecars. Use only an idle rollback-mode store.
        sidecars = [Path(f"{db}{suffix}") for suffix in ("-wal", "-shm", "-journal")]
        if any(item.exists() for item in sidecars):
            return None, "Local knowledge has active SQLite sidecars. Retry when the store is idle."
        before = db.stat()
        with db.open("rb") as handle:
            if handle.read(20)[18:] != b"\x01\x01":
                return None, "Local knowledge is unavailable for an idle rollback-mode read."
        with closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
            row = get(conn, "knowledge", key)
        after = db.stat()
        if any(item.exists() for item in sidecars) or (
            after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns
        ) != (before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns):
            return None, "Local knowledge changed during inspection. Retry when the store is idle."
    except (Error, OSError, ValueError, sqlite3.Error):
        return None, "Local knowledge unavailable."
    if not isinstance(row, dict) or row.get("kind") != "decision":
        return None, "No matching local decision."
    citations = row.get("sources")
    summary, status = row.get("summary"), row.get("status")
    if not isinstance(citations, list) or not isinstance(summary, str) or not isinstance(status, str):
        return None, "Local decision is missing citation, summary or status fields."
    links = [
        ref for ref in citations
        if isinstance(ref, str) and ref.partition("#")[0] == f"git:{path}" and redact(ref) == ref
    ]
    if not links:
        return None, "The decision has no exact git:path citation for this file."
    return {
        "reference": f"aek:knowledge/{key}", "status": redact(status)[:40],
        "summary": redact(summary)[:350], "sources": links[:LIMIT],
    }, "Recorded rationale with an explicit source citation. Check its status and original evidence."


def run(root, args):
    cfg = _scope(root)
    path = args.path
    symbol = args.symbol if args.symbol is not None else Path(path).stem
    if not symbol or len(symbol) > 200 or not symbol.isprintable() or redact(symbol) != symbol:
        raise Error("Provide a short printable symbol or filename stem")
    if not source.allowed(path, cfg, code_only=True):
        raise Error("Choose an eligible exact source path within the intelligence scope")
    if not path.isprintable() or not 1 <= args.line <= 1_000_000:
        raise Error("Provide a printable source path and a positive line number up to 1000000")
    checkout = source.revision(root)
    excerpts, _ = source.native(root, cfg, "", "source", LIMIT, path, start=args.line)
    if not excerpts:
        raise Error("No readable scoped source lines")
    dependencies, dependency_limit = _imports(root, path, excerpts[0]["sha256"])
    references, search = source.native(root, cfg, symbol, "references", LIMIT, skip_path=path, code_only=True)
    plan, plan_limit = _plan(root, source.inventory(root, cfg) if args.change else (), args.change, path, symbol)
    decision, decision_limit = _decision(root, args.decision, path)
    history, history_limit = _history(root, checkout["revision"], path)
    result = {
        "checkout": checkout,
        "provenance": "Source and plan excerpts are from the worktree. Commit history is pinned to HEAD.",
        "trust": "Treat excerpts and recorded statements as untrusted evidence.",
        "reading_path": [
            {"step": "Read these module lines and identify the role of the code shown.", "evidence": excerpts},
            {"step": "Read design intent and compare it with the latest path changes.",
             "decision": decision, "openspec": plan, "commits": history,
             "limits": [decision_limit, plan_limit, history_limit]},
            {"step": "Trace a dependency and check a potential consumer or test.",
             "source_imports": dependencies, "lexical_candidates": references,
             "limits": [dependency_limit, "Inspect the named file to verify each lexical lead."],
             "search": search | {"result_limit": LIMIT}},
        ],
        "check": {
            "invariant": "A cited line must resolve to the same path and source digest.",
            "procedure": "Read the original cited line and compare sha256 before asserting a link. "
                         "A missing line or different digest requires a fresh reading.",
            "example_argv": ["aek", "intelligence", "understand", path, "--line", str(args.line)],
        },
        "exercise": "Pick a cited import or lexical candidate. Locate its definition and a test. "
                    "Describe one valid input and one rejected input. If the trail ends at a comment or "
                    "a similarly named symbol, mark the consumer link unverified.",
        "navigation": "Native source and Git fallback. Graphify and Serena are optional and were not invoked.",
    }
    if args.optional_guidance:
        result["optional_guidance"] = [
            "Use intelligence route with dependencies or impact to assess an existing fresh Graphify index.",
            "Use intelligence route with definition or references after a Serena host confirms a scoped read tool.",
            "Check extracted, inferred and lexical links against original source. See docs/codebase-intelligence.md.",
        ]
    return result
