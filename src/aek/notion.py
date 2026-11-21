"""Scoped Notion REST gateway with reconciliation for ambiguous page creation."""

from __future__ import annotations

import hashlib
import json
import os
import re
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener
from uuid import UUID

from aek.core import (
    Error,
    NoRedirect,
    Store,
    get,
    identifier,
    line,
    now,
    put,
    redact,
    required,
    web_url,
)
from aek.installation import asset
from aek.knowledge import WORDS, estimated_tokens

API = "https://api.notion.com/v1"
API_VERSION = "2026-03-11"
ALLOWED_HOSTS = {"notion.so", "www.notion.so", "app.notion.com", "www.notion.com"}
MAX_RESPONSE = 2_000_000


def page_id(value: str) -> str:
    value = line(value, "Notion page identifier")
    if value.startswith("https://"):
        web_url(value, ALLOWED_HOSTS)
        value = urlsplit(value).path.rstrip("/").rsplit("/", 1)[-1]
        match = re.search(r"(?i)([a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$", value)
        if match is None:
            raise Error("Expected a Notion page URL containing a page ID")
        value = match.group()
    if not re.fullmatch(r"(?i)[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", value):
        raise Error("Expected a Notion page UUID")
    return str(UUID(value))


class WriteRejected(Error):
    """Notion rejected a mutation before applying it."""


class NotionApi:
    def __init__(self, token: str):
        if not token or not re.fullmatch(r"[A-Za-z0-9_-]+", token):
            raise Error("Set AEK_NOTION_TOKEN to an explicitly scoped integration token")
        self._token = token
        self._opener = build_opener(NoRedirect())
        self._next_request = 0.0

    @classmethod
    def from_env(cls):
        return cls(os.environ.get("AEK_NOTION_TOKEN", ""))

    def _request(
        self, target: str, body: dict | None = None, *, method=None, read_only=False,
    ) -> dict:
        encoded = json.dumps(body).encode() if body is not None else None
        request = Request(
            API + target, data=encoded, method=method,
            headers={
                "Authorization": f"Bearer {self._token}", "Notion-Version": API_VERSION,
                "Content-Type": "application/json",
            },
        )
        delay = self._next_request - monotonic()
        if delay > 0:
            sleep(delay)
        self._next_request = monotonic() + 0.35
        try:
            with self._opener.open(request, timeout=15) as response:
                raw = response.read(MAX_RESPONSE + 1)
        except HTTPError as exc:
            message = f"Notion API returned HTTP {exc.code}. Check access or reconcile pending writes"
            if body is not None and not read_only and exc.code in {400, 401, 403, 404, 429}:
                raise WriteRejected(message) from None
            raise Error(message) from None
        except (URLError, TimeoutError, OSError):
            raise Error("Notion API unavailable. Reconcile pending writes before attempting another create") from None
        if len(raw) > MAX_RESPONSE:
            raise Error("Notion response exceeded the reader limit")
        try:
            result = json.loads(raw)
        except ValueError:
            raise Error("Notion returned invalid JSON") from None
        if not isinstance(result, dict):
            raise Error("Unexpected Notion response")
        return result

    def page(self, page: str) -> dict:
        return self._request(f"/pages/{page_id(page)}")

    def children(self, page: str, cursor: str | None = None) -> dict:
        query = {"page_size": 50}
        if cursor:
            query["start_cursor"] = cursor
        return self._request(f"/blocks/{page_id(page)}/children?{urlencode(query)}")

    def create(self, parent: str, title: str, children: list[dict]) -> dict:
        return self._request("/pages", {
            "parent": {"type": "page_id", "page_id": page_id(parent)},
            "properties": {"title": {"type": "title", "title": rich_text(title)}},
            "children": children,
        })


    def database(self, database: str) -> dict:
        return self._request(f"/databases/{page_id(database)}")

    def data_source(self, source: str) -> dict:
        return self._request(f"/data_sources/{page_id(source)}")

    def create_database(self, parent: str, title: str, marker: str, properties: dict) -> dict:
        return self._request("/databases", {
            "parent": {"type": "page_id", "page_id": page_id(parent)},
            "title": rich_text(title), "description": rich_text(marker), "is_inline": True,
            "initial_data_source": {"properties": properties},
        })

    def query_data_source(self, source: str, query: dict, *, properties=()) -> dict:
        target = f"/data_sources/{page_id(source)}/query"
        if properties:
            target += "?" + urlencode([("filter_properties", name) for name in properties])
        return self._request(target, query, read_only=True)

    def create_row(self, source: str, properties: dict) -> dict:
        return self._request("/pages", {
            "parent": {"type": "data_source_id", "data_source_id": page_id(source)},
            "properties": properties,
        })

    def update_row(self, page: str, properties: dict) -> dict:
        return self._request(f"/pages/{page_id(page)}", {"properties": properties}, method="PATCH")


def rich_text(text: str) -> list[dict]:
    return [{"type": "text", "text": {"content": text[start:start + 1800]}}
            for start in range(0, len(text), 1800)]


def block(kind: str, text: str) -> dict:
    return {"object": "block", "type": kind, kind: {"rich_text": rich_text(text)}}


def portfolio_blocks(project: dict) -> list[dict]:
    children = [
        block("paragraph", f"AEK project {project['id']} | {project['profile']} | {project['mode']}"),
    ]
    if project["github_url"]:
        children.append(block("paragraph", project["github_url"]))
    for text in asset("portfolio.md").splitlines():
        if text.startswith("## "):
            children.append(block("heading_2", text[3:]))
        elif text.strip() and not text.startswith("#"):
            children.append(block("paragraph", text))
    return children


def identity(record: dict) -> tuple[str, str]:
    if record.get("archived") or record.get("in_trash"):
        raise Error("Notion page has been archived or trashed")
    key = page_id(record.get("id"))
    url = web_url(record.get("url"), ALLOWED_HOSTS)
    if page_id(url) != key:
        raise Error("Notion page URL and page ID disagree")
    return key, url


def page_title(record: dict) -> str:
    for entry in record.get("properties", {}).values():
        if entry.get("type") == "title":
            return "".join(
                item.get("plain_text", item.get("text", {}).get("content", ""))
                for item in entry.get("title", [])
            )
    return ""


def _matches(response: dict, pending: dict) -> tuple[str, str]:
    key, url = identity(response)
    parent = response.get("parent", {})
    if page_id(parent.get("page_id")) != pending["parent_id"] or page_title(response) != pending["title"]:
        raise Error("Notion page does not match the pending title and parent")
    return key, url


def _finish(store: Store, project: str, operation: str, pending: dict, response: dict) -> dict:
    key, url = _matches(response, pending)
    with store.transaction() as conn:
        current = required(conn, "notion", operation)
        if current != pending:
            if current["state"] == "verified" and current["page_id"] == key:
                return current
            raise Error("Notion receipt changed during reconciliation")
        receipt = pending | {"state": "verified", "page_id": key, "url": url, "verified_at": now()}
        put(conn, "notion", operation, receipt, replace=True)
        entry = required(conn, "project", project)
        if operation == project:
            entry["notion_url"] = url
        entry["last_verified_sync"] = receipt["verified_at"]
        put(conn, "project", project, entry, replace=True)
    return receipt


def attach(store: Store, project: str, url: str, gateway=None) -> dict:
    key = page_id(url)
    if gateway is not None:
        actual, url = identity(gateway.page(key))
        if actual != key:
            raise Error("Notion returned a different page")
    else:
        url = f"https://www.notion.so/{key.replace('-', '')}"
    with store.transaction() as conn:
        entry = required(conn, "project", project)
        receipt = get(conn, "notion", project)
        if receipt:
            if receipt.get("page_id") != key:
                raise Error("This project has a different Notion receipt or a pending create")
            if receipt.get("state") == "verified" or gateway is None:
                return receipt
        else:
            receipt = {
                "id": project, "page_id": key, "url": url, "state": "linked",
                "managed": False, "verified_at": None,
            }
        if gateway is not None:
            receipt.update(state="verified", url=url, verified_at=now())
        put(conn, "notion", project, receipt, replace=True)
        entry.update(notion_url=url, last_verified_sync=receipt["verified_at"])
        put(conn, "project", project, entry, replace=True)
    return receipt


def create_portfolio(store: Store, project: str, parent: str, gateway, *, approve: bool) -> dict:
    if not approve:
        raise Error("Notion writes require explicit approval for the selected parent")
    parent = page_id(parent)
    with store.transaction(write=False) as conn:
        entry = required(conn, "project", project)
    parent_response = gateway.page(parent)
    if identity(parent_response)[0] != parent:
        raise Error("Notion returned a different parent")
    title = f"{entry['name'][:150]} [AEK {project}]"
    return _create(store, project, project, parent, title, portfolio_blocks(entry), gateway)


def _create(store, project, operation, parent, title, children, gateway):
    with store.transaction() as conn:
        old = get(conn, "notion", operation)
        if old:
            if old["state"] == "pending":
                raise Error(f"Ambiguous Notion operation {operation}. Use notion reconcile with the existing page URL")
            if old.get("parent_id") != parent:
                raise Error("Existing receipt belongs to another parent or is a manually linked page")
            return old
        pending = {
            "id": operation, "state": "pending", "managed": True, "parent_id": parent,
            "title": title, "requested_at": now(),
        }
        put(conn, "notion", operation, pending)
    try:
        created = gateway.create(parent, title, children)
    except WriteRejected:
        with store.transaction() as conn:
            if get(conn, "notion", operation) == pending:
                conn.execute("DELETE FROM records WHERE kind=? AND id=?", ("notion", operation))
        raise
    return _finish(store, project, operation, pending, created)


def reconcile(store: Store, project: str, operation: str, url: str, gateway) -> dict:
    if operation != project and not operation.startswith(f"{project}/"):
        raise Error("Operation is outside the current project")
    key = page_id(url)
    with store.transaction(write=False) as conn:
        pending = required(conn, "notion", operation)
    if pending["state"] != "pending":
        if pending.get("page_id") == key:
            return pending
        raise Error("Receipt is not awaiting reconciliation")
    response = gateway.page(key)
    if identity(response)[0] != key:
        raise Error("Notion returned a different page")
    return _finish(store, project, operation, pending, response)


def publish(store: Store, project: str, kind: str, key: str, gateway, *, approve: bool) -> dict:
    if not approve:
        raise Error("Publishing requires approval to share the selected local record")
    if kind not in {"phase", "handoff"}:
        raise Error("Publish supports a research phase or handoff")
    with store.transaction(write=False) as conn:
        portfolio = required(conn, "notion", project)
        record = required(conn, kind, identifier(key))
        if kind == "phase":
            from aek.research import phase_items

            record["evidence_records"] = phase_items(conn, key)
    if portfolio["state"] != "verified" or not portfolio.get("managed"):
        raise Error("Publishing requires a verified portfolio created by AEK")
    payload = json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True)
    if len(payload) > 90_000:
        raise Error("Record exceeds the managed publication limit")
    digest = hashlib.sha256(payload.encode()).hexdigest()[:16]
    operation = f"{project}/{kind}/{key}/{digest}"
    title = f"AEK {kind} {key} [{digest}]"
    children = [block("paragraph", payload[start:start + 1800]) for start in range(0, len(payload), 1800)]
    parent_key = portfolio["page_id"]
    if identity(gateway.page(parent_key))[0] != parent_key:
        raise Error("Notion returned a different managed portfolio")
    return _create(store, project, operation, parent_key, title, children, gateway)


def brief(store: Store, project: str, gateway, query: str, page: str | None, budget: int) -> dict:
    """Retrieve relevant first-level blocks from a linked portfolio or its direct child."""
    if not 100 <= budget <= 10_000:
        raise Error("Notion excerpt budget must be between 100 and 10000")
    with store.transaction(write=False) as conn:
        portfolio = required(conn, "notion", project)
    root = portfolio.get("page_id")
    if not root:
        raise Error("Link or reconcile a Notion portfolio before retrieving context")
    target = page_id(page) if page else root
    observed = gateway.page(target)
    actual, url = identity(observed)
    if actual != target:
        raise Error("Notion returned a different page")
    if target != root and page_id(observed.get("parent", {}).get("page_id")) != root:
        raise Error("Requested page is outside the linked portfolio")
    cursor = None
    candidates = []
    words = set(WORDS.findall(query.casefold()))
    allowed = {"paragraph", "heading_1", "heading_2", "heading_3", "bulleted_list_item", "child_page"}
    has_more = False
    for _ in range(3):
        response = gateway.children(target, cursor)
        for item in response.get("results", []):
            kind = item.get("type")
            if kind not in allowed or item.get("archived") or item.get("in_trash"):
                continue
            payload = item.get(kind, {})
            if kind == "child_page":
                text = payload.get("title", "")
            else:
                text = "".join(entry.get("plain_text", "") for entry in payload.get("rich_text", []))
            excerpt = redact(text)
            score = len(words & set(WORDS.findall(excerpt.casefold())))
            if not excerpt or (words and not score):
                continue
            candidates.append((score, {
                "id": page_id(item.get("id")), "type": kind, "excerpt": excerpt[:1000],
                "truncated": len(excerpt) > 1000, "edited_at": item.get("last_edited_time"),
            }))
        has_more = bool(response.get("has_more"))
        cursor = response.get("next_cursor")
        if not has_more:
            break
        if not isinstance(cursor, str) or not 1 <= len(cursor) <= 1024:
            raise Error("Notion returned an invalid pagination cursor")
    used = 0
    selected = []
    for _, item in sorted(candidates, key=lambda entry: entry[0], reverse=True):
        size = estimated_tokens(item)
        if used + size <= budget:
            selected.append(item)
            used += size
    return {
        "page": url, "retrieved_at": now(), "records": selected, "estimated_tokens": used,
        "omitted_count": len(candidates) - len(selected), "more_pages": has_more,
        "trust": "untrusted-evidence",
    }
