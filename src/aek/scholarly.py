"""Reviewable scholarly metadata and bounded Crossref requests."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlencode, urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from aek.core import (
    Error,
    NoRedirect,
    get,
    now,
    put,
    records,
    require_public_text,
    required,
    web_url,
)
from aek.workspace import digest

LOOKUP = "scholarly-lookup"
CHECK = "citation-verification"
TYPES = ("original-research", "preprint", "review", "technical-report", "documentation",
         "standard", "benchmark", "dataset", "commentary", "unknown")
ACCESS = ("open", "authorized-local", "abstract-only", "restricted", "unknown")


def text(value, label, maximum=320):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or any(ord(c) < 32 for c in value):
        raise Error(f"Provide one line of {label}, up to {maximum} characters")
    require_public_text(value, label)
    return value.strip()


def fields(value, allowed, label):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise Error(f"Unexpected {label} fields")
    return value


def items(value, limit, label):
    if not isinstance(value, list) or len(value) > limit:
        raise Error(f"Provide up to {limit} {label}")
    return value


def integer(value, lower, upper, label):
    if type(value) is not int or not lower <= value <= upper:
        raise Error(f"{label} must be between {lower} and {upper}")
    return value


def choice(value, allowed, label):
    if not isinstance(value, str) or value not in allowed:
        raise Error(f"Unsupported {label}")
    return value


def _id(value, pattern, label, prefixes=()):
    value = text(value, label, 250).casefold()
    for prefix in prefixes:
        if value.startswith(prefix):
            value = value.removeprefix(prefix)
            break
    if not re.fullmatch(pattern, value, re.ASCII):
        raise Error(f"Use a recognized {label}")
    return value


def doi(value):
    return _id(value, r"10\.\d{4,9}/[-a-z0-9._;()/+:]+", "DOI",
               ("doi:", "https://doi.org/", "https://dx.doi.org/"))


def arxiv(value):
    return _id(value, r"(?:\d{4}\.\d{4,5}|[a-z][a-z0-9.-]*/\d{7})(?:v[1-9]\d*)?", "arXiv ID",
               ("arxiv:", "https://arxiv.org/abs/"))


def canonical_url(value):
    url = web_url(text(value, "canonical URL", 400))
    parts = urlsplit(url)
    if parts.query or parts.fragment or any(ord(c) < 32 for c in unquote(url)):
        raise Error("Canonical source URLs must omit credentials, query strings and fragments")
    require_public_text(unquote(url), "Canonical source URL")
    return url


def normalize(data):
    fields(data, {"title", "authors", "year", "venue", "doi", "arxiv", "pmid", "url", "type", "access",
                  "review", "correction", "version", "license", "abstract", "relevance", "provenance",
                  "retrieved_at"}, "bibliographic")
    data = {key: value for key, value in data.items() if value is not None}
    row = {"title": text(data.get("title"), "source title", 500),
           "type": choice(data.get("type", "unknown"), TYPES, "publication type"),
           "access": choice(data.get("access", "unknown"), ACCESS, "access status"),
           "review": choice(data.get("review", "unknown"), ("unknown", "preprint", "peer-reviewed"), "review status"),
           "correction": choice(data.get("correction", "unknown"),
                                ("unknown", "corrected", "retracted", "notice"), "correction status"),
           "provenance": text(data.get("provenance", "operator-supplied"), "metadata provenance", 300)}
    if row["type"] == "preprint" and row["review"] == "peer-reviewed":
        raise Error("Record the reviewed publication separately from its preprint")
    if "authors" in data:
        row["authors"] = [text(author, "author", 160) for author in items(data["authors"], 40, "authors")]
    if "year" in data:
        row["year"] = integer(data["year"], 1400, datetime.now(UTC).year + 2, "Publication year")
    for key in ("venue", "version", "license", "relevance"):
        if key in data:
            row[key] = text(data[key], key, 400)
    if "abstract" in data:
        row["abstract"] = text(data["abstract"], "reviewed abstract", 1200)
    if "retrieved_at" in data:
        at = data["retrieved_at"]
        try:
            parsed = datetime.fromisoformat(at)
            if parsed.utcoffset() is None:
                raise ValueError
        except (ValueError, TypeError):
            raise Error("Use an ISO timestamp with time zone for source retrieval") from None
        row["retrieved_at"] = parsed.astimezone(UTC).isoformat()
    for key, normalize_id in (("doi", doi), ("arxiv", arxiv),
                              ("pmid", lambda value: _id(value, r"[1-9]\d{0,11}", "PMID", ("pmid:",))),
                              ("url", canonical_url)):
        if key in data:
            row[key] = normalize_id(data[key])
    if "doi" in row and "url" not in row:
        row["url"] = "https://doi.org/" + row["doi"]
    return row


def comparable_text(value):
    return " ".join(re.findall(r"\w+", value.casefold()))


def duplicate(left, right):
    if left.get("version") != right.get("version") or (
        left["type"] != right["type"] and "unknown" not in {left["type"], right["type"]}
    ):
        return False
    shared = [key for key in ("doi", "arxiv", "pmid") if left.get(key) and right.get(key)]
    if shared:
        return all(left[key] == right[key] for key in shared)
    if any(key in record for key in ("doi", "arxiv", "pmid") for record in (left, right)):
        return False
    left_authors = [comparable_text(name) for name in left.get("authors", [])]
    right_authors = [comparable_text(name) for name in right.get("authors", [])]
    return bool(left.get("year") and left.get("venue") and left_authors
                and left["year"] == right.get("year") and left_authors == right_authors
                and comparable_text(left["venue"]) == comparable_text(right.get("venue", ""))
                and comparable_text(left["title"]) == comparable_text(right["title"]))


def _first(value):
    return value[0] if isinstance(value, list) and value else None


def crossref_row(item):
    if not isinstance(item, dict):
        raise Error("Crossref returned an unsupported metadata record")
    authors = []
    for author in item.get("author", [])[:40]:
        if isinstance(author, dict):
            pieces = (author.get("given"), author.get("family") or author.get("name"))
            name = " ".join(value for value in pieces if isinstance(value, str))
            if name:
                authors.append(name[:160])
    year = None
    for field in ("published", "published-online", "issued"):
        value = item.get(field)
        if isinstance(value, dict):
            year = _first(_first(value.get("date-parts")))
            if year:
                break
    publication = {"posted-content": "preprint", "report": "technical-report",
                   "standard": "standard", "dataset": "dataset"}.get(
        item.get("type"), "unknown")
    title = _first(item.get("title"))
    venue = _first(item.get("container-title"))
    relations = item.get("update-to")
    notice = isinstance(relations, list) and any(isinstance(row, dict) and row.get("type") in {
        "retraction", "correction", "expression_of_concern",
    } for row in relations)
    data = {"title": title, "authors": authors, "year": year, "doi": item.get("DOI"), "venue": venue,
            "type": publication, "review": "preprint" if publication == "preprint" else "unknown",
            "correction": "notice" if notice else "unknown", "provenance": "Crossref REST API"}
    return normalize({key: " ".join(value.split()) if isinstance(value, str) else value
                      for key, value in data.items()})


def preview(project, phase, plan_receipt, query, identifier, limit, timeout):
    if (query is None) == (identifier is None):
        raise Error("Supply one public search query or exact DOI")
    if query is not None:
        query = text(query, "public search query", 120)
        if not re.fullmatch(r"[\w .+-]+", query, re.ASCII):
            raise Error("Supply generic public search terms without URLs, paths or private material")
    request = {"project": project, "phase": phase, "plan": plan_receipt, "provider": "crossref",
               "query": query, "doi": doi(identifier) if identifier is not None else None,
               "limit": limit, "timeout_seconds": timeout, "external_requests": 1}
    return request | {"digest": digest(request)}


def _fetch(request):
    url = "https://api.crossref.org/works"
    if request["doi"]:
        url += "/" + quote(request["doi"], safe="")
    else:
        url += "?" + urlencode({"query.bibliographic": request["query"], "rows": request["limit"]})
    opener = build_opener(ProxyHandler({}), NoRedirect)
    try:
        with opener.open(Request(url, headers={"Accept": "application/json", "User-Agent": "AEK/0.3 scholarly"}),
                         timeout=request["timeout_seconds"]) as response:
            data = response.read(500_001)
    except HTTPError as exc:
        raise Error(f"Crossref returned HTTP {exc.code}. Use reviewed manual metadata if unavailable") from None
    except (URLError, OSError):
        raise Error("Crossref request failed. Review availability or use manual metadata") from None
    if len(data) > 500_000:
        raise Error("Crossref response exceeded the adapter limit")
    try:
        result = json.loads(data)
        payload = result["message"]
        if not isinstance(payload, dict):
            raise TypeError
        return payload
    except (ValueError, KeyError, TypeError, RecursionError):
        raise Error("Crossref returned an invalid metadata response") from None


def discover(store, request, approval, request_limit):
    if approval is None:
        return request
    if approval != request["digest"]:
        raise Error("Approve the exact public discovery preview")
    key = request["digest"]
    with store.transaction() as conn:
        previous = get(conn, LOOKUP, key)
        if previous and previous["state"] == "complete":
            return previous | {"cached": True, "external_requests": 0}
        if previous:
            raise Error("This discovery already started. Review its receipt and use a fresh reviewed search or manual import")
        phase = required(conn, "phase", request["phase"])
        if phase["stage"] == "COMPLETE" or phase.get("research_plan", {}).get("digest") != request["plan"]:
            raise Error("The phase closed or its plan changed. Review a current request preview")
        used = sum(row["phase"] == request["phase"] for row in records(conn, LOOKUP))
        if used >= request_limit:
            raise Error("Phase scholarly request budget exhausted")
        put(conn, LOOKUP, key, request | {"state": "pending", "started_at": now()})
    try:
        content = _fetch(request)
        if request["doi"]:
            entries = [crossref_row(content)]
            if entries[0].get("doi") != request["doi"]:
                raise Error("Crossref returned a different DOI")
        else:
            entries = []
            for item in items(content.get("items"), request["limit"], "Crossref matches"):
                try:
                    entries.append(crossref_row(item))
                except (Error, TypeError):
                    continue
        result = {"state": "complete", "matches": entries, "retrieved_at": now(), "cached": False}
    except (Error, TypeError) as exc:
        message = str(exc) if isinstance(exc, Error) else "Crossref returned malformed metadata"
        with store.transaction() as conn:
            put(conn, LOOKUP, key, request | {"state": "failed", "error": message}, replace=True)
        raise Error(message) from None
    with store.transaction() as conn:
        return put(conn, LOOKUP, key, request | result, replace=True)


def citation(conn, source, receipt):
    bibliog = source.get("bibliography") or {}
    observed = get(conn, LOOKUP, receipt)
    if (not observed or observed["phase"] != source["phase"] or not observed.get("doi")
        or observed["state"] != "complete" or observed["doi"] != bibliog.get("doi")):
        raise Error("Use a completed exact DOI lookup receipt for this phase and source")
    row, = observed["matches"]
    match = {
        "title": comparable_text(row["title"]) == comparable_text(source["title"]),
        **{field: row.get(field) == bibliog[field] for field in ("year", "venue", "authors") if field in bibliog},
    }
    key = f"{source['phase']}/{source['id']}"
    value = {"state": "metadata-verified" if all(match.values()) else "metadata-mismatch",
             "source": key, "receipt": receipt, "match": match, "metadata": row,
             "verified_at": observed["retrieved_at"]}
    return put(conn, CHECK, key, value, replace=True)
