"""Approved structured row synchronization and selective Notion reads."""

import hashlib
import json
from dataclasses import asdict
from datetime import datetime

from aek import notion, notion_records, notion_v2
from aek.core import Error, Store, redact, require_public_text, web_url

LINKS = "Cross-project links"


def preview(store: Store, project: str, kind: str, key: str, data: dict) -> dict:
    selected = notion_records.references(project, data)
    with store.transaction(write=False) as conn:
        record, links = notion_records.project_record(conn, project, kind, key, selected)
    return {"kind": kind, "record": record, "references": [asdict(link) for link in links]}


def _filter(field, value, *, typ="rich_text", op="equals"):
    return {"property": field, typ: {op: value}}


def _read_rows(
    scope, kind, *, key=None, state=None, text=None, limit=10, properties=(), include_archived=False,
):
    source = scope.source(kind)
    clauses = [_filter("Project", scope.project)]
    if key:
        clauses.append(_filter("AEK Key", key))
    if state:
        clauses.append(_filter("Status", state))
    if text:
        clauses.append({"or": [
            _filter("Name", text, typ="title", op="contains"),
            _filter("Summary", text, op="contains"),
        ]})
    query = {
        "filter": clauses[0] if len(clauses) == 1 else {"and": clauses},
        "sorts": [{"property": "Local updated", "direction": "descending"}],
        "page_size": limit, "result_type": "page",
        "archive_status": "all" if include_archived else "active",
    }
    payload = scope.gateway.query_data_source(source, query, properties=properties)
    pages = payload.get("results")
    if not isinstance(pages, list) or len(pages) > limit:
        raise Error("Notion returned an invalid result list")
    return source, pages, bool(payload.get("has_more"))


def _serialize(name, typ, value):
    if name == LINKS:
        return {"rich_text": [
            {"type": "text", "text": {"content": label, "link": {"url": url}}}
            for label, url in value
        ]}
    if typ in {"rich_text", "title"}:
        return {typ: notion.rich_text(value)}
    if typ == "relation":
        return {"relation": [{"id": row} for row in value]}
    if typ == "date":
        return {"date": {"start": value} if value else None}
    return {"url": value}


def _types(kind: str) -> dict:
    return (
        notion_records.COMMON | notion_records.EXTRA[kind]
        | dict.fromkeys(notion_records.RELATIONS[kind], "relation")
    )


def _decoded(name: str, typ: str, prop: dict):
    if prop.get("type") != typ:
        raise Error(f"Notion row property {name} is missing or has a different type")
    value = prop.get(typ)
    if name == LINKS:
        return [
            [notion_v2.rich_value([part]), (part.get("text", {}).get("link") or {}).get("url")]
            for part in value
        ]
    if typ in {"rich_text", "title"}:
        return notion_v2.rich_value(value)
    if typ == "relation":
        if prop.get("has_more"):
            raise Error("Notion returned a truncated relation. Resolve the row conflict in Notion")
        return sorted(notion.page_id(row.get("id")) for row in value)
    if typ == "date":
        if value and value.get("end"):
            raise Error("The managed Local updated date contains a user-edited range")
        return notion_records.timestamp(value["start"]) if value else None
    return value


def _snapshot(row, project, kind, source, key=None, *, columns=None):
    page, url = notion.identity(row)
    if notion.page_id(row.get("parent", {}).get("data_source_id")) != source:
        raise Error("Notion row belongs to a different data source")
    properties = row.get("properties", {})
    try:
        value = {
            name: _decoded(name, typ, properties.get(name, {}))
            for name, typ in _types(kind).items() if columns is None or name in columns
        }
    except (AttributeError, TypeError, KeyError):
        raise Error("Notion returned malformed row properties") from None
    if value["Project"] != project or (key is not None and value["AEK Key"] != key):
        raise Error("Notion row has a different project or stable key")
    notion_records.record_key(kind, value["AEK Key"])
    return page, url, value


def _find(scope, kind, key):
    source, results, more = _read_rows(
        scope, kind, key=key, limit=2, properties=("AEK Key",), include_archived=True,
    )
    if more or len(results) > 1:
        raise Error(f"Multiple Notion rows match {kind}/{key}. Resolve duplicates before syncing")
    if not results:
        return None
    page, _ = notion.identity(results[0])
    live = scope.gateway.page(page)
    observed = _snapshot(live, scope.project, kind, source, key)
    if observed[0] != page:
        raise Error("Notion returned a different row")
    return observed


def _digest(record):
    encoded = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _resolve(scope, kind, outgoing, references, related):
    # Initialize all managed fields explicitly so removal of a local link is reflected in Notion.
    outgoing = {
        name: outgoing.get(name, [] if typ == "relation" or name == LINKS else None if typ == "url" else "")
        for name, typ in _types(kind).items()
    }
    names = {target: name for name, target in notion_records.RELATIONS[kind].items()}
    others = {}
    for ref in references:
        project = ref["project"]
        if project == scope.project:
            target = scope
        else:
            if project not in others:
                others[project] = notion_v2.Scope(related[project], project, scope.gateway)
            target = others[project]
        resolved = _find(target, ref["kind"], ref["key"])
        if resolved is None:
            raise Error(f"Sync the referenced record {project}/{ref['kind']}/{ref['key']} first")
        if project == scope.project:
            outgoing[names[ref["kind"]]].append(resolved[0])
        else:
            outgoing[LINKS].append([f"{project}/{ref['kind']}/{ref['key']}", resolved[1]])
    for name in names.values():
        outgoing[name].sort()
    require_public_text(outgoing, "Notion record")
    return outgoing


def sync(store: Store, project: str, kind: str, key: str, data: dict, gateway, *, related=None, approve=False):
    if not approve:
        raise Error("Notion sync requires explicit --approve-write")
    payload = preview(store, project, kind, key, data)
    key = payload["record"]["AEK Key"]
    related = related or {}
    foreign = {ref["project"] for ref in payload["references"]} - {project}
    if foreign - set(related):
        raise Error("Cross-project references require an explicitly selected --related checkout")
    scope = notion_v2.Scope(store, project, gateway)
    source = scope.source(kind)
    previous = notion_v2.receipt(store, operation := f"{project}/row/{kind}/{key}")
    if previous and previous["parent_id"] != source:
        raise Error("Saved row receipt points to a different data source")
    current = _find(scope, kind, key)
    current_digest = _digest(current[2]) if current else None
    if previous and previous.get("page_id") and (current is None or current[0] != previous["page_id"]):
        raise Error("The verified Notion row is missing or has a different page ID")
    pending = previous and previous["state"] == "pending"
    if pending and current is None:
        raise Error("An earlier Notion write remains pending. Review the remote row before another write")
    if not pending or current_digest != previous["fingerprint"]:
        desired = _resolve(scope, kind, payload["record"], payload["references"], related)
        original_digest = _digest(desired) if pending else None
        # Notion date properties retain minute precision on a write.
        updated = datetime.fromisoformat(desired["Local updated"]).replace(second=0, microsecond=0)
        desired["Local updated"] = updated.isoformat(timespec="milliseconds")
        digest = _digest(desired)
    if pending:
        # A receipt written before timestamp normalization may hold the original fingerprint.
        if current_digest != previous["fingerprint"] and (
            original_digest != previous["fingerprint"] or current_digest != digest
        ):
            raise Error("An earlier Notion write remains pending. Review the remote row before another write")
        return notion_v2.verified(store, project, operation, previous, {
            "parent_id": source, "fingerprint": current_digest, "page_id": current[0], "url": current[1],
        }) | {"action": "recovered"}
    if current_digest == digest:
        if previous and previous["fingerprint"] == digest:
            return previous | {"action": "unchanged"}
        return notion_v2.verified(store, project, operation, previous, {
            "parent_id": source, "fingerprint": digest, "page_id": current[0], "url": current[1],
        }) | {"action": "unchanged"}
    if current and (not previous or current_digest != previous["fingerprint"]):
        raise Error("Remote managed fields differ from the last verified sync. Review the conflict in Notion")
    properties = {name: _serialize(name, typ, desired[name]) for name, typ in _types(kind).items()}
    evidence = {"parent_id": source, "fingerprint": digest}
    if current:
        evidence["page_id"] = current[0]

    def verify(response):
        page, url, values = _snapshot(response, project, kind, source, key)
        if (current and page != current[0]) or _digest(values) != digest:
            raise Error("Notion write did not return the expected row and values")
        return evidence | {"page_id": page, "url": url}

    def request():
        if current:
            return gateway.update_row(current[0], properties)
        return gateway.create_row(source, properties)

    result = notion_v2.mutation(store, project, operation, previous, evidence, request, verify)
    return result | {"action": "updated" if current else "created"}


def _safe_text(value, limit=1200):
    if not isinstance(value, str):
        return value
    return redact(value)[:limit]


def query(store, project, kind, gateway, *, key=None, state=None, text=None, limit=10, include_details=False):
    if kind not in notion_records.KINDS or not 1 <= limit <= 25:
        raise Error("Select a Notion record kind and a limit between 1 and 25")
    if key:
        key = notion_records.record_key(kind, key)
    for term in (state, text):
        if term and (len(term) > 200 or redact(term) != term):
            raise Error("Notion filters must be short and contain no credentials")
    scope = notion_v2.Scope(store, project, gateway)
    hidden = {"Details", *notion_records.EXTRA[kind]} - {"Next action"}
    columns = tuple(field for field in _types(kind) if include_details or field not in hidden)
    source, rows, more = _read_rows(
        scope, kind, key=key, state=state, text=text, limit=limit, properties=columns,
    )
    result = []
    keys = set()
    for row in rows:
        page, url, record = _snapshot(row, project, kind, source, key, columns=columns)
        row_key = record["AEK Key"]
        if row_key in keys:
            raise Error(f"Duplicate Notion row key {row_key} in the query result")
        keys.add(row_key)
        record.pop("Project")
        cross_links = record.pop(LINKS)
        relation_names = notion_records.RELATIONS[kind]
        relations = {relation_names[name]: record.pop(name) for name in relation_names}
        extra = {} if not include_details else {
            "details": _safe_text(record["Details"], 5000),
            "fields": {
                name: _safe_text(value, 5000) for name, value in record.items()
                if name in notion_records.EXTRA[kind]
            },
        }
        result.append({
            "id": page, "url": url, "key": row_key, "name": _safe_text(record["Name"]),
            "status": _safe_text(record["Status"]), "summary": _safe_text(record["Summary"]),
            "next_action": _safe_text(record.get("Next action")),
            "citations": [_safe_text(citation) for citation in record["Citations"].splitlines()[:20]],
            "relations": {
                target: [f"https://www.notion.so/{rel.replace('-', '')}" for rel in refs]
                for target, refs in relations.items()
            },
            "cross_project_links": [
                {"label": _safe_text(label), "url": web_url(link, notion.ALLOWED_HOSTS)}
                for label, link in cross_links if link and redact(link) == link
            ],
            "updated": record["Local updated"], **extra,
        })
    return {
        "project": project, "kind": kind, "records": result, "more_results": more,
        "trust": "untrusted-evidence",
    }
