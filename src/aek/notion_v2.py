"""Managed Notion portfolio resources and durable write receipts."""

from aek import notion
from aek.core import Error, Store, get, identifier, now, put, records, required
from aek.notion_records import COMMON, EXTRA, KINDS, RELATIONS

RECEIPTS = "notion-v2"
SCAN_PAGES = 20


def info() -> dict:
    return {
        "version": 2,
        "databases": {
            kind: {"title": title, "properties": COMMON | EXTRA[kind], "relations": RELATIONS[kind]}
            for kind, title in KINDS.items()
        },
    }


def status(conn, project: str) -> list[dict]:
    return [item for item in records(conn, RECEIPTS) if item["project"] == project]


def receipt(store, key):
    with store.transaction(write=False) as conn:
        return get(conn, RECEIPTS, key)


def _save(store, expected, value):
    with store.transaction() as conn:
        current = get(conn, RECEIPTS, value["id"])
        if current != expected:
            raise Error("A concurrent operation changed the Notion receipt. Recheck remote state")
        put(conn, RECEIPTS, value["id"], value, replace=True)
        if value["state"] == "verified":
            project = value["project"]
            entry = required(conn, "project", project)
            entry["last_verified_sync"] = value["verified_at"]
            put(conn, "project", project, entry, replace=True)
    return value


def verified(store, project, key, expected, evidence):
    return _save(store, expected, {
        "project": project, "id": key, "state": "verified", "verified_at": now(), **evidence,
    })


def mutation(store, project, key, expected, evidence, request, verify):
    """A rejected write restores the prior state. An unknown outcome retains the receipt."""
    reservation = _save(store, expected, {
        "project": project, "id": key, "state": "pending", "requested_at": now(), **evidence,
    })
    try:
        response = request()
    except notion.WriteRejected:
        with store.transaction() as conn:
            if get(conn, RECEIPTS, key) == reservation:
                if expected is None:
                    conn.execute("DELETE FROM records WHERE kind=? AND id=?", (RECEIPTS, key))
                else:
                    put(conn, RECEIPTS, key, expected, replace=True)
        raise
    return verified(store, project, key, reservation, verify(response))


def rich_value(parts: list[dict]) -> str:
    return "".join(part.get("plain_text", part.get("text", {}).get("content", "")) for part in parts)


def _children(gateway, parent: str) -> list[dict]:
    result = []
    cursor = None
    used = set()
    for _ in range(SCAN_PAGES):
        payload = gateway.children(parent, cursor)
        blocks = payload.get("results")
        if not isinstance(blocks, list):
            raise Error("Notion returned an invalid child list")
        result.extend(block for block in blocks if not block.get("archived") and not block.get("in_trash"))
        if not payload.get("has_more"):
            return result
        cursor = payload.get("next_cursor")
        if not isinstance(cursor, str) or not 1 <= len(cursor) <= 1024 or cursor in used:
            raise Error("Notion returned an invalid pagination cursor")
        used.add(cursor)
    raise Error("Could not inspect all child blocks. Select a smaller Notion parent")


def _matching_child(children: list[dict], kind: str, matches) -> str | None:
    found = [
        notion.page_id(child.get("id")) for child in children
        if child.get("type") == kind and matches(child.get(kind, {}).get("title") or "")
    ]
    if len(found) > 1:
        raise Error("Multiple matching Notion children exist. Resolve the conflict in Notion before resuming")
    return next(iter(found), None)


def _has_marker(gateway, key, predicate):
    return any(
        block.get("type") == "paragraph" and predicate(rich_value(block["paragraph"]["rich_text"]))
        for block in _children(gateway, key)
    )


def _parent(response: dict, kind: str) -> str:
    value = response.get("parent", {}).get(kind)
    if not value:
        raise Error("Unexpected Notion parent type")
    return notion.page_id(value)


def _portfolio(store, project, gateway, parent, portfolio):
    with store.transaction(write=False) as conn:
        local = get(conn, "notion", project)
    if portfolio:
        return notion.attach(store, project, portfolio, gateway)
    if parent:
        parent = notion.page_id(parent)
        if local and local.get("state") == "pending" and local["parent_id"] != parent:
            raise Error("A portfolio creation is pending under a different parent")
        if local and local.get("page_id"):
            page = gateway.page(local["page_id"])
            if notion.identity(page)[0] != local["page_id"] or _parent(page, "page_id") != parent:
                raise Error("The linked portfolio is not under the selected parent")
            return notion.attach(store, project, local["page_id"], gateway)
        chosen = _matching_child(
            _children(gateway, parent), "child_page", lambda title: title.endswith(f" [AEK {project}]")
        )
        if chosen:
            page = gateway.page(chosen)
            key, url = notion.identity(page)
            if key != chosen or _parent(page, "page_id") != parent or not _has_marker(
                gateway, key, lambda text: text.startswith(f"AEK project {project} | ")
            ):
                raise Error("Portfolio title matched but its ownership marker or parent did not")
            if local and local["state"] == "pending":
                return notion.reconcile(store, project, project, url, gateway)
            return notion.attach(store, project, url, gateway)
        return notion.create_portfolio(store, project, parent, gateway, approve=True)
    if local and local.get("page_id"):
        return notion.attach(store, project, local["page_id"], gateway)
    raise Error("Select --parent to create a portfolio or --portfolio to attach one")


def hub_title(project):
    return f"AEK Knowledge V2 [{project}]"


def _hub_evidence(gateway, project, root, response):
    key, url = notion.identity(response)
    if (
        _parent(response, "page_id") != root or notion.page_title(response) != hub_title(project)
        or not _has_marker(gateway, key, lambda text: text == hub_title(project))
    ):
        raise Error("Knowledge page ownership marker or portfolio parent did not match")
    return {"parent_id": root, "page_id": key, "url": url}


def _resource(store, project, operation, parent, candidate, read, create, verify):
    previous = receipt(store, operation)
    if previous and previous["parent_id"] != parent:
        raise Error("The selected Notion parent does not match the saved receipt")
    if candidate:
        evidence = verify(read(candidate))
        if evidence["page_id"] != candidate:
            raise Error("Notion returned a different resource")
        if previous and previous["state"] == "verified":
            if any(previous.get(key) != value for key, value in evidence.items() if key != "url"):
                raise Error("Managed Notion resource identity changed. Review the conflict before proceeding")
            return previous
        return verified(store, project, operation, previous, evidence)
    if previous:
        raise Error("Expected Notion resource is missing or pending. Verify its outcome before retrying")
    return mutation(store, project, operation, None, {"parent_id": parent}, create, verify)


def fields(kind: str, resources: dict) -> dict:
    properties = {name: {typ: {}} for name, typ in (COMMON | EXTRA[kind]).items()}
    for name, target in RELATIONS[kind].items():
        properties[name] = {
            "relation": {
                "data_source_id": resources[target]["data_source_id"],
                "type": "single_property", "single_property": {},
            },
        }
    return properties


def _database_marker(project, kind):
    return f"{hub_title(project)}/{kind}"


def _database_evidence(gateway, project, hub, kind, expected, response):
    key, url = notion.identity(response)
    if (
        _parent(response, "page_id") != hub or rich_value(response.get("title", [])) != KINDS[kind]
        or rich_value(response.get("description", [])) != _database_marker(project, kind)
    ):
        raise Error(f"Notion database ownership or parent conflict for {kind}")
    sources = response.get("data_sources", [])
    if len(sources) != 1:
        raise Error(f"Expected exactly one data source in the managed {kind} database")
    source = notion.page_id(sources[0].get("id"))
    data = gateway.data_source(source)
    if (
        notion.page_id(data.get("id")) != source or data.get("in_trash")
        or _parent(data, "database_id") != key
    ):
        raise Error(f"Notion data source identity conflict for {kind}")
    actual = data.get("properties", {})
    for name, spec in expected.items():
        typ = next(iter(spec))
        prop = actual.get(name, {})
        if prop.get("type") != typ:
            raise Error(f"Notion schema conflict for {kind}.{name}")
        if typ == "relation":
            relation = prop.get("relation") or {}
            target = relation.get("data_source_id")
            if (
                relation.get("type") != "single_property" or not target
                or notion.page_id(target) != spec["relation"]["data_source_id"]
            ):
                raise Error(f"Notion relation target conflict for {kind}.{name}")
    return {"parent_id": hub, "page_id": key, "url": url, "data_source_id": source}


def _install_database(store, project, gateway, hub, kind, resources, children):
    title = KINDS[kind]
    expected = fields(kind, resources)
    candidate = _matching_child(children, "child_database", lambda name: name == title)
    return _resource(
        store, project, f"{project}/db/{kind}", hub, candidate,
        gateway.database,
        lambda: gateway.create_database(hub, title, _database_marker(project, kind), expected),
        lambda response: _database_evidence(gateway, project, hub, kind, expected, response),
    )


def setup(store: Store, project: str, gateway, *, parent=None, portfolio=None, approve=False) -> dict:
    if not approve:
        raise Error("Notion setup requires explicit --approve-write")
    identifier(project)
    if parent and portfolio:
        raise Error("Select a parent or an existing portfolio")
    root = _portfolio(store, project, gateway, parent, portfolio)["page_id"]
    title = hub_title(project)
    hub = _resource(
        store, project, f"{project}/hub", root,
        _matching_child(_children(gateway, root), "child_page", lambda name: name == title),
        gateway.page,
        lambda: gateway.create(root, title, [
            notion.block("paragraph", title),
            notion.block("paragraph", "Research and engineering records synchronized from the AEK project."),
        ]),
        lambda response: _hub_evidence(gateway, project, root, response),
    )
    hub_id = hub["page_id"]
    children = _children(gateway, hub_id)
    resources = {}
    for kind in KINDS:
        resources[kind] = _install_database(store, project, gateway, hub_id, kind, resources, children)
    return {"project": project, "portfolio_id": root, "hub": hub, "databases": resources}


class Scope:
    """Validate a checkout's recorded hub and requested data sources against Notion once per command."""

    def __init__(self, store: Store, project: str, gateway):
        self.project = project
        self.gateway = gateway
        self.checked = set()
        with store.transaction(write=False) as conn:
            root = required(conn, "notion", project)
            hub = required(conn, RECEIPTS, f"{project}/hub")
            self.databases = {
                kind: required(conn, RECEIPTS, f"{project}/db/{kind}") for kind in KINDS
            }
        if (
            root["state"] != "verified" or hub["state"] != "verified"
            or hub["parent_id"] != root["page_id"]
            or any(db["state"] != "verified" or db["parent_id"] != hub["page_id"]
                   for db in self.databases.values())
        ):
            raise Error("Notion schema is incomplete or out of scope. Complete approved setup")
        self.hub = hub["page_id"]
        evidence = _hub_evidence(gateway, project, root["page_id"], gateway.page(self.hub))
        if evidence["page_id"] != self.hub:
            raise Error("Notion returned a different knowledge page")

    def source(self, kind) -> str:
        db = self.databases[kind]
        if kind not in self.checked:
            expected = fields(kind, self.databases)
            verified_db = _database_evidence(
                self.gateway, self.project, self.hub, kind, expected, self.gateway.database(db["page_id"]),
            )
            if verified_db["data_source_id"] != db["data_source_id"] or verified_db["page_id"] != db["page_id"]:
                raise Error("The Notion data source differs from the local receipt")
            self.checked.add(kind)
        return db["data_source_id"]
