"""Local documentation and the reviewed Context7 JSON interface."""

import json
import os
import re
import tomllib
from importlib import metadata
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from aek import intelligence_source as source
from aek.core import Error, NoRedirect, Store, identifier, now, project_path, put, redact, web_url
from aek.workspace import digest

ENDPOINT = "https://context7.com/api/v2/context"
VERSION = re.compile(r"[vV]?[0-9]+(?:\.[0-9]+){1,3}(?:[a-zA-Z0-9.+-]{0,24})")
LIBRARY = re.compile(r"/[a-zA-Z0-9][a-zA-Z0-9._-]{0,60}/[a-zA-Z0-9][a-zA-Z0-9._-]{0,70}")
PUBLIC = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.,?()'+-]{0,159}")
MAX_RESPONSE = 524_288


def version(value):
    if isinstance(value, str) and VERSION.fullmatch(value):
        return value.lstrip("vV")
    return None


def installed(root, name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", name):
        raise Error("Supply a public library distribution name")
    try:
        actual = version(metadata.version(name))
    except metadata.PackageNotFoundError:
        actual = None
    manifest = project_path(root, "pyproject.toml")
    declared = []
    if manifest.is_file() and manifest.stat().st_size <= 128_000:
        with manifest.open("rb") as stream:
            project = tomllib.load(stream).get("project", {})
        canonical_name = re.sub(r"[-_.]+", "-", name).casefold()
        for entry in project.get("dependencies", []):
            matched = re.match(r"^[A-Za-z0-9._-]+", entry)
            if matched and re.sub(r"[-_.]+", "-", matched[0]).casefold() == canonical_name and redact(entry) == entry and "@" not in entry:
                declared.append(entry[:180])
    return actual, declared[:8]


def provenance(value, library, official):
    try:
        value = web_url(value)
    except Error:
        return False
    url = urlsplit(value)
    if url.query or len(value) > 480 or redact(value) != value or "ctx7sk" in value.casefold():
        return False
    host = urlsplit(official).netloc.casefold()
    if url.netloc.casefold() in {"github.com", "raw.githubusercontent.com"}:
        return url.path.casefold().startswith(library.casefold() + "/")
    return url.netloc.casefold() == host and host not in {"github.com", "raw.githubusercontent.com"}


def local(root, cfg, args, doc):
    policy = source.settings(cfg.get("intelligence", {}))
    if PurePosixPath(args.path).suffix.casefold() not in {".md", ".rst", ".txt"}:
        raise Error("Select an eligible local documentation file")
    resolved = version(args.local_version)
    if args.local_version and not resolved:
        raise Error("Specify an exact numeric local documentation version")
    hits, diagnostics = source.native(root, policy, args.query, "text", args.limit, args.path)
    match = "unknown" if not resolved or not doc["requested_version"] else (
        "operator-reported-match" if resolved == doc["requested_version"] else "mismatch"
    )
    return [row | {"document_version": resolved} for row in hits], diagnostics | {
        "documentation": doc | {"resolved_version": resolved, "version_match": match},
    }


def preview(root, cfg, args, doc):
    library = args.library_id
    query = args.query
    project = cfg["project"]["id"]
    terms = set(re.findall(r"[A-Za-z0-9_.-]+", query.casefold()))
    if (
        not library or not LIBRARY.fullmatch(library)
        or library.split("/")[1].casefold() in {"files", "pdf", "docx", "openapi", "llmstxt", "websites"}
        or library.casefold().startswith("/notion-")
        or not PUBLIC.fullmatch(query) or redact(query) != query or "ctx7sk" in query.casefold()
        or ".." in query or any(len(word) > 48 for word in terms)
        or project.casefold() in terms or project.casefold() in library.casefold().split("/")
        or not doc["requested_version"] or not doc["canonical_source"]
    ):
        raise Error("Use a public GitHub library ID, exact version, official HTTPS page and generic public question")
    request = {
        "method": "GET", "endpoint": ENDPOINT, "request_id": identifier(args.request_id or "context7"),
        "parameters": {"libraryId": library + "@v" + doc["requested_version"], "query": query,
                       "type": "json", "fast": "true"},
        "canonical_source": doc["canonical_source"], "external_requests": 1,
    }
    request["approval_digest"] = digest([request, project, str(root.resolve()), doc["installed_version"]])
    return request


def fetch(request, key):
    url = request["endpoint"] + "?" + urlencode(request["parameters"])
    message = Request(url, headers={"Authorization": "Bearer " + key, "Accept": "application/json"})
    try:
        with build_opener(NoRedirect(), ProxyHandler({})).open(message, timeout=10) as response:
            if response.status != 200:
                raise Error(f"Context7 returned HTTP {response.status}. Use the official documentation fallback")
            raw = response.read(MAX_RESPONSE + 1)
    except HTTPError as exc:
        raise Error(f"Context7 returned HTTP {exc.code}. Review version, access or quota before another request") from None
    except (URLError, OSError, TimeoutError):
        raise Error("Context7 request failed or timed out. Use the official documentation fallback") from None
    if len(raw) > MAX_RESPONSE:
        raise Error("Context7 response exceeded the 512 KB limit")
    try:
        return json.loads(raw), len(raw)
    except (ValueError, UnicodeError, RecursionError):
        raise Error("Context7 returned invalid JSON") from None


def normalize(payload, library, doc, limit):
    if not isinstance(payload, dict) or not isinstance(payload.get("infoSnippets"), list) or not isinstance(
        payload.get("codeSnippets"), list
    ):
        raise Error("Context7 returned an unexpected documentation response")
    reported = payload.get("version")
    resolved = version(reported.get("served")) if isinstance(reported, dict) else None
    exact = resolved == doc["requested_version"] and isinstance(reported, dict) and reported.get("status") == "verified"
    rows = []
    for entries, url_key, text_key, title_key in (
        (payload["infoSnippets"], "pageId", "content", "breadcrumb"),
        (payload["codeSnippets"], "codeId", "codeDescription", "codeTitle"),
    ):
        for entry in entries[:100]:
            if not isinstance(entry, dict) or entry.get("isDynamic"):
                continue
            ref, text = entry.get(url_key), entry.get(text_key)
            if not isinstance(text, str) or not provenance(ref, library, doc["canonical_source"]):
                continue
            if text_key == "codeDescription" and isinstance(entry.get("codeList"), list):
                code = next((row["code"] for row in entry["codeList"]
                             if isinstance(row, dict) and isinstance(row.get("code"), str)), "")
                if code:
                    text = text[:150] + "\n" + code
            title = entry.get(title_key)
            rank = entry.get("rank")
            git_path = urlsplit(ref).path.split("/")
            pinned = len(git_path) > 4 and git_path[3] in {"blob", "tree"} and (
                version(git_path[4]) == doc["requested_version"]
            ) and urlsplit(ref).netloc == "github.com"
            rows.append((rank if type(rank) is int else 1000, {
                "kind": "documentation", "reference": ref,
                "title": redact(title)[:180] if isinstance(title, str) else "", "text": redact(text)[:480],
                "evidence_version": doc["requested_version"] if (pinned and not reported) or exact else resolved,
                "excerpt_truncated": len(text) > 480,
            }))
    rows.sort(key=lambda entry: (entry[0], entry[1]["reference"], entry[1]["text"]))
    items = [row for _, row in rows[:limit]]
    pinned = bool(items) and all(row["evidence_version"] == doc["requested_version"] for row in items)
    match = "exact" if exact or (reported is None and pinned) else ("mismatch" if reported else "unknown")
    return items, {"documentation": doc | {
        "resolved_version": resolved or (doc["requested_version"] if match == "exact" else None),
        "version_match": match,
    }, "truncated": len(rows) > limit}


def retrieve(root, cfg, args, reserve):
    installed_version, declared = installed(root, args.library)
    requested = version(args.version) if args.version else installed_version
    if args.version and not requested:
        raise Error("Supply an exact numeric documentation version")
    if args.official_url:
        web_url(args.official_url)
        if urlsplit(args.official_url).query or len(args.official_url) > 480 or redact(args.official_url) != args.official_url:
            raise Error("Use an official documentation URL without query parameters or credentials")
    doc = {"library": args.library, "installed_version": installed_version, "declared_dependencies": declared,
           "requested_version": requested, "resolved_version": None, "version_match": "unknown",
           "canonical_source": args.official_url, "retrieved_at": now()}
    if args.path:
        hits, detail = local(root, cfg, args, doc)
        return "local-docs", hits, detail
    if not args.library_id:
        return "official-manual", [], {"documentation": doc, "reason": "Review the applicable official version manually"}
    request = preview(root, cfg, args, doc)
    if not args.approved_digest:
        return "context7", [], {"documentation": doc, "preview": request, "reason": "Exact external approval required"}
    if args.approved_digest != request["approval_digest"]:
        raise Error("Context7 approval differs from the exact request preview")
    key = os.environ.get("CONTEXT7_API_KEY")
    if not key or not re.fullmatch(r"[A-Za-z0-9_-]{16,400}", key):
        return "official-manual", [], {"documentation": doc, "reason": "Set CONTEXT7_API_KEY for the approved call"}
    reserve()
    with Store(root).transaction() as conn:
        put(conn, "context7-request", request["request_id"], {"fingerprint": request["approval_digest"], "at": now()})
    try:
        payload, size = fetch(request, key)
        hits, detail = normalize(payload, args.library_id, doc, args.limit)
    except Error as exc:
        return "official-manual", [], {"documentation": doc, "external_requests": 1, "reason": str(exc)}
    return "context7", hits, detail | {"external_requests": 1, "raw_bytes": size}
