import json
from copy import deepcopy
from io import BytesIO
from urllib.error import HTTPError
from uuid import UUID

import pytest

from aek import installation, knowledge, notion, notion_sync, notion_v2, research, workflow
from aek.cli import main
from aek.core import Error, Store


class NotionFixture:
    """Exercise real Notion request/response shapes without network operations."""

    def __init__(self):
        self.pages = {}
        self.databases = {}
        self.sources = {}
        self.blocks = {}
        self.writes = []
        self.queries = []
        self.selected_properties = []
        self.fail = None
        self.sequence = 0
        self.root = self.seed_page("User portfolio")

    def key(self):
        self.sequence += 1
        return str(UUID(int=self.sequence))

    def identity(self, key):
        return {"id": key, "url": f"https://www.notion.so/{key}", "in_trash": False}

    def seed_page(self, title, parent=None, entries=()):
        key = self.key()
        self.pages[key] = self.identity(key) | {
            "properties": {"title": {"type": "title", "title": notion.rich_text(title)}},
            "parent": {"type": "page_id", "page_id": parent} if parent else {"type": "workspace"},
        }
        self.blocks[key] = list(entries)
        if parent:
            self.blocks[parent].append({"id": key, "type": "child_page", "child_page": {"title": title}})
        return key

    def page(self, page):
        return deepcopy(self.pages[page])

    def children(self, page, cursor):
        items = self.blocks[page]
        offset = int(cursor or 0)
        end = min(offset + 4, len(items))
        return {
            "results": deepcopy(items[offset:end]), "has_more": end < len(items),
            "next_cursor": str(end) if end < len(items) else None,
        }

    def _write(self, kind, key, action):
        self.writes.append((kind, key))
        fail = self.fail
        if fail and fail[0] == kind:
            self.fail = None
            if fail[1] == "rejected":
                raise notion.WriteRejected("Fixture confirmed a rejection")
            if fail[1] == "missing":
                raise Error("Fixture timed out before recording")
            action()
            raise Error("Fixture committed then timed out")
        return action()

    def create(self, parent, title, children):
        return self._write("page", parent, lambda: self.page(self.seed_page(title, parent, children)))

    def database(self, key):
        return deepcopy(self.databases[key])

    def data_source(self, key):
        return deepcopy(self.sources[key])

    def create_database(self, parent, title, marker, properties):
        def create():
            key, source = self.key(), self.key()
            self.databases[key] = self.identity(key) | {
                "parent": {"type": "page_id", "page_id": parent},
                "title": notion.rich_text(title), "description": notion.rich_text(marker),
                "data_sources": [{"id": source, "name": title}],
            }
            self.sources[source] = {
                "id": source, "parent": {"type": "database_id", "database_id": key},
                "properties": {
                    name: {"type": next(iter(spec))} | deepcopy(spec) for name, spec in properties.items()
                },
            }
            self.blocks[parent].append({
                "id": key, "type": "child_database", "child_database": {"title": title},
            })
            return self.database(key)

        return self._write("database", title, create)

    def _match(self, row, clause):
        if "and" in clause:
            return all(self._match(row, item) for item in clause["and"])
        if "or" in clause:
            return any(self._match(row, item) for item in clause["or"])
        prop = row["properties"][clause["property"]]
        typ = prop["type"]
        actual = notion_v2.rich_value(prop[typ])
        if "equals" in clause[typ]:
            return actual == clause[typ]["equals"]
        return clause[typ]["contains"].casefold() in actual.casefold()

    def query_data_source(self, source, query, *, properties=()):
        self.queries.append(deepcopy(query))
        self.selected_properties.append(properties)
        found = [
            page for page in self.pages.values()
            if page["parent"].get("data_source_id") == source
            and (query["archive_status"] == "all" or not page["in_trash"])
            and self._match(page, query["filter"])
        ]
        found.sort(key=lambda item: item["properties"]["Local updated"]["date"]["start"], reverse=True)
        limit = query["page_size"]
        results = deepcopy(found[:limit])
        if properties:
            for row in results:
                row["properties"] = {name: row["properties"][name] for name in properties}
        return {"results": results, "has_more": len(found) > limit}

    def create_row(self, source, properties):
        def create():
            key = self.key()
            self.pages[key] = self.identity(key) | {
                "parent": {"type": "data_source_id", "data_source_id": source}, "properties": {},
            }
            self._set(key, properties)
            return self.page(key)

        return self._write("create", source, create)

    def update_row(self, key, properties):
        def update():
            self._set(key, properties)
            return self.page(key)

        return self._write("update", key, update)

    def _set(self, key, properties):
        values = self.pages[key]["properties"]
        for name, prop in properties.items():
            typ = next(iter(prop))
            values[name] = {"type": typ} | deepcopy(prop)


@pytest.fixture
def remote(project):
    _, store = project
    service = NotionFixture()
    setup = notion_v2.setup(store, "sample", service, portfolio=service.root, approve=True)
    return store, service, setup


def _phase(store, key="design", objective="Assess landing gear"):
    with store.transaction() as conn:
        research.new_phase(conn, key, {"objective": objective, "questions": ["Which metrics matter?"]})


def test_setup_preserves_existing_portfolio_and_reuses_schema(project):
    _, store = project
    service = NotionFixture()
    original = notion.block("paragraph", "User's existing notes")
    service.blocks[service.root].append(original)
    with pytest.raises(Error, match="approve-write"):
        notion_v2.setup(store, "sample", service, portfolio=service.root)
    assert service.writes == []
    first = notion_v2.setup(store, "sample", service, portfolio=service.root, approve=True)
    assert service.blocks[service.root][0] == original
    assert len(service.blocks[service.root]) == 2
    assert len(first["databases"]) == 6 and len(service.writes) == 7
    assert notion_v2.setup(store, "sample", service, approve=True) == first
    assert len(service.writes) == 7
    experiment = service.sources[first["databases"]["experiment"]["data_source_id"]]
    assert experiment["properties"]["Sources"]["relation"]["data_source_id"] == (
        first["databases"]["source"]["data_source_id"]
    )


def test_new_portfolio_can_be_discovered_from_another_checkout(project, tmp_path):
    _, store = project
    service = NotionFixture()
    first = notion_v2.setup(store, "sample", service, parent=service.root, approve=True)
    second_checkout = tmp_path / "other"
    second_checkout.mkdir()
    installation.init(second_checkout, key="sample", name="Renamed local checkout")
    other = Store(second_checkout)
    attached = notion_v2.setup(other, "sample", service, parent=service.root, approve=True)
    assert attached["portfolio_id"] == first["portfolio_id"]
    assert attached["hub"]["page_id"] == first["hub"]["page_id"]
    assert len(service.writes) == 8


def test_schema_timeout_recovery_and_wrong_relation_target(project):
    _, store = project
    service = NotionFixture()
    service.fail = ("database", "committed")
    with pytest.raises(Error, match="timed out"):
        notion_v2.setup(store, "sample", service, portfolio=service.root, approve=True)
    assert notion_v2.receipt(store, "sample/db/phase")["state"] == "pending"
    result = notion_v2.setup(store, "sample", service, approve=True)
    assert len(service.writes) == 7
    assert result["databases"]["phase"]["state"] == "verified"
    sources = result["databases"]["source"]["data_source_id"]
    service.sources[sources]["properties"]["Phase"]["relation"]["data_source_id"] = service.root
    with pytest.raises(Error, match="relation target"):
        notion_v2.setup(store, "sample", service, approve=True)
    service.sources[sources]["properties"]["Phase"]["relation"] = {
        "data_source_id": result["databases"]["phase"]["data_source_id"], "type": "dual_property",
    }
    with pytest.raises(Error, match="relation target"):
        notion_v2.setup(store, "sample", service, approve=True)
    assert len(service.writes) == 7


@pytest.mark.parametrize("failure", ["missing", "rejected"])
def test_schema_missing_result_never_silently_replays(project, failure):
    _, store = project
    service = NotionFixture()
    service.fail = ("database", failure)
    with pytest.raises(Error, match="Fixture"):
        notion_v2.setup(store, "sample", service, portfolio=service.root, approve=True)
    if failure == "missing":
        with pytest.raises(Error, match="missing or pending"):
            notion_v2.setup(store, "sample", service, approve=True)
        assert len(service.writes) == 2
    else:
        result = notion_v2.setup(store, "sample", service, approve=True)
        assert len(result["databases"]) == 6


def test_same_title_without_markers_is_never_adopted(project):
    _, store = project
    service = NotionFixture()
    service.seed_page(notion_v2.hub_title("sample"), service.root)
    with pytest.raises(Error, match="ownership"):
        notion_v2.setup(store, "sample", service, portfolio=service.root, approve=True)
    assert not service.writes


def test_sync_all_typed_records_and_selective_handoff(remote):
    store, service, setup = remote
    _phase(store)
    with store.transaction() as conn:
        research.add_item(conn, "design", "source", "paper", {
            "title": "Fixture paper", "reference": "doi:10.1234/example",
            "method": "Comparative study", "limitations": "Synthetic fixture",
        })
        research.advance(conn, "design", {"next_action": "Design experiment"})
        research.add_item(conn, "design", "hypothesis", "h", {
            "claim": "Fixture hypothesis", "prediction": "A change", "falsifier": "No change",
        })
        research.add_item(conn, "design", "experiment", "e", {
            "hypothesis": "h", "method": "Simulation", "baseline": "Control", "metric": "Peak load",
            "configuration": "One fixture", "stop_condition": "Complete the run",
        })
        research.add_item(conn, "design", "result", "trial", {
            "experiment": "e", "observed": "Fixture outcome", "limitations": "One run", "artifact": "git:run",
        })
        research.add_item(conn, "design", "decision", "d", {
            "choice": "Use control setup", "rationale": "Fixture evidence",
            "reversal_condition": "Different loads", "evidence": ["paper", "trial"],
        })
        workflow.create(conn, "t", "Create bench", ["Check controls"], {})
        knowledge.handoff(conn, "handoff", {
            "objective": "Resume bench", "next_action": "Review controls",
            "task_id": "t", "sources": ["git:run"], "tests": ["Checked setup"],
        })
    ids = {}
    for kind, key in (
        ("phase", "design"), ("source", "design/paper"), ("experiment", "design/e"),
        ("decision", "design/d"), ("task", "t"), ("handoff", "handoff"),
    ):
        result = notion_sync.sync(store, "sample", kind, key, {}, service, approve=True)
        ids[kind] = result["page_id"]
        assert result["action"] == "created"
        assert result["parent_id"] == setup["databases"][kind]["data_source_id"]
    row = service.pages[ids["decision"]]["properties"]
    assert row["Sources"]["relation"] == [{"id": ids["source"]}]
    assert row["Experiments"]["relation"] == [{"id": ids["experiment"]}]
    assert service.pages[ids["source"]]["properties"]["Source URL"]["url"] == "https://doi.org/10.1234/example"
    handoff = notion_sync.query(
        store, "sample", "handoff", service, text="bench", state="recorded", limit=1,
        include_details=True,
    )["records"][0]
    assert handoff["next_action"] == "Review controls"
    assert handoff["citations"] == ["git:run"] and "Checked setup" in handoff["details"]
    assert handoff["relations"]["task"] == [f"https://www.notion.so/{ids['task'].replace('-', '')}"]
    query = service.queries[-1]
    assert query["page_size"] == 1 and query["filter"]["and"][0]["rich_text"]["equals"] == "sample"
    compact = notion_sync.query(store, "sample", "handoff", service, key="handoff")["records"][0]
    assert "details" not in compact and "Details" not in service.selected_properties[-1]


def test_sync_replays_safely_preserves_unmanaged_fields_and_detects_conflict(remote):
    store, service, _ = remote
    _phase(store)
    with pytest.raises(Error, match="approve-write"):
        notion_sync.sync(store, "sample", "phase", "design", {}, service)
    service.fail = ("create", "committed")
    with pytest.raises(Error, match="timed out"):
        notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)
    recovered = notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)
    assert recovered["action"] == "recovered"
    assert notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)["action"] == "unchanged"
    page = recovered["page_id"]
    service.pages[page]["properties"]["User annotation"] = {"type": "rich_text", "rich_text": []}
    with store.transaction() as conn:
        research.add_item(conn, "design", "source", "paper", {
            "title": "Fixture paper", "reference": "git:source", "method": "Review", "limitations": "Sample",
        })
        research.advance(conn, "design", {"next_action": "Design experiment"})
    service.fail = ("update", "committed")
    with pytest.raises(Error, match="timed out"):
        notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)
    assert notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)["action"] == "recovered"
    assert "User annotation" in service.pages[page]["properties"]
    service._set(page, {"Summary": {"rich_text": notion.rich_text("Edited remotely")}})
    with pytest.raises(Error, match="Remote managed fields"):
        notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)
    assert [kind for kind, _ in service.writes[-2:]] == ["create", "update"]


def test_sync_uses_minute_precision_and_recovers_an_old_pending_receipt(remote, monkeypatch):
    store, service, setup = remote
    full_timestamp = "2026-11-21T18:23:37.137+00:00"
    monkeypatch.setattr(research, "now", lambda: full_timestamp)
    _phase(store)
    sync = notion_sync.sync
    row = sync(store, "sample", "phase", "design", {}, service, approve=True)
    page = row["page_id"]
    properties = service.pages[page]["properties"]
    assert properties["Local updated"]["date"]["start"] == "2026-11-21T18:23:00.000+00:00"
    source = setup["databases"]["phase"]["data_source_id"]
    _, _, values = notion_sync._snapshot(service.page(page), "sample", "phase", source)
    old_values = values | {"Local updated": full_timestamp}
    key = "sample/row/phase/design"
    verified = notion_v2.receipt(store, key)
    pending = verified | {"state": "pending", "fingerprint": notion_sync._digest(old_values)}
    notion_v2._save(store, verified, pending)
    writes = len(service.writes)
    service._set(page, {"Summary": {"rich_text": notion.rich_text("Edited remotely")}})
    with pytest.raises(Error, match="remains pending"):
        sync(store, "sample", "phase", "design", {}, service, approve=True)
    service._set(page, {"Summary": {"rich_text": notion.rich_text(values["Summary"])}})
    recovered = sync(store, "sample", "phase", "design", {}, service, approve=True)
    assert recovered["action"] == "recovered" and recovered["page_id"] == page
    assert recovered["fingerprint"] == verified["fingerprint"]
    assert len(service.writes) == writes


def test_unconfirmed_row_create_never_replays(remote):
    store, service, _ = remote
    _phase(store)
    service.fail = ("create", "missing")
    with pytest.raises(Error, match="timed out"):
        notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)
    before = len(service.writes)
    with pytest.raises(Error, match="remains pending"):
        notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)
    assert len(service.writes) == before


def test_duplicate_and_missing_rows_fail_closed(remote):
    store, service, _ = remote
    _phase(store)
    original = notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)
    other = service.key()
    original_page = service.page(original["page_id"])
    service.pages[other] = original_page | service.identity(other)
    with pytest.raises(Error, match="Multiple Notion rows"):
        notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)
    del service.pages[other]
    service.pages[original["page_id"]]["in_trash"] = True
    with pytest.raises(Error, match="archived or trashed"):
        notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)
    del service.pages[original["page_id"]]
    with pytest.raises(Error, match="verified Notion row is missing"):
        notion_sync.sync(store, "sample", "phase", "design", {}, service, approve=True)
    assert service.writes[-1][0] == "create"


def test_cross_project_refs_require_explicit_matching_scope(remote, tmp_path):
    store, service, _ = remote
    _phase(store)
    target = tmp_path / "cross"
    target.mkdir()
    installation.init(target, key="allowed")
    other = Store(target)
    other_root = service.seed_page("A different user's portfolio")
    notion_v2.setup(other, "allowed", service, portfolio=other_root, approve=True)
    _phase(other)
    existing = notion_sync.sync(other, "allowed", "phase", "design", {}, service, approve=True)
    data = {"references": [{"project": "allowed", "kind": "phase", "key": "design"}]}
    before = len(service.writes)
    with pytest.raises(Error, match="explicitly selected"):
        notion_sync.sync(store, "sample", "phase", "design", data, service, approve=True)
    assert len(service.writes) == before
    notion_sync.sync(store, "sample", "phase", "design", data, service, related={"allowed": other}, approve=True)
    row = notion_sync.query(store, "sample", "phase", service)["records"][0]
    assert row["cross_project_links"] == [{"label": "allowed/phase/design", "url": existing["url"]}]


def test_cli_offline_and_approval_guards(project, capsys, monkeypatch):
    root, store = project
    _phase(store)
    prefix = ["--root", str(root), "notion"]
    monkeypatch.delenv("AEK_NOTION_TOKEN", raising=False)
    assert main(prefix + ["schema"]) == 0
    assert len(json.loads(capsys.readouterr().out)["databases"]) == 6
    assert main(prefix + ["sync", "phase", "design", "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["record"]["AEK Key"] == "design"
    assert main(prefix + ["setup", "--portfolio", str(UUID(int=1))]) == 2
    assert "approve-write" in capsys.readouterr().err
    assert main(prefix + ["sync", "phase", "design", "--approve-write"]) == 2
    assert "AEK_NOTION_TOKEN" in capsys.readouterr().err


def test_cli_setup_sync_and_query_use_the_configured_gateway(project, capsys, monkeypatch):
    root, store = project
    _phase(store)
    service = NotionFixture()
    monkeypatch.setattr(notion.NotionApi, "from_env", lambda: service)
    prefix = ["--root", str(root), "notion"]
    assert main(prefix + ["setup", "--portfolio", service.root, "--approve-write"]) == 0
    setup = json.loads(capsys.readouterr().out)
    assert len(setup["databases"]) == 6
    assert main(prefix + ["sync", "phase", "design", "--approve-write"]) == 0
    row = json.loads(capsys.readouterr().out)
    assert main(prefix + ["query", "phase", "--key", "design", "--limit", "1"]) == 0
    assert json.loads(capsys.readouterr().out)["records"][0]["id"] == row["page_id"]
    assert main(prefix + ["status"]) == 0
    assert len(json.loads(capsys.readouterr().out)["knowledge_v2"]) == 8


def test_v2_rest_methods_and_query_error_class(monkeypatch):
    service = NotionFixture()
    key = service.root
    api = notion.NotionApi("fixture-token")
    calls = []

    def response(request, timeout):
        calls.append((request.get_method(), request.full_url, json.loads(request.data)))
        return BytesIO(b'{"fixture":true}')

    monkeypatch.setattr(notion, "sleep", lambda duration: None)
    monkeypatch.setattr(api._opener, "open", response)
    api.create_database(key, "Phases", "marker", {"Name": {"title": {}}})
    api.create_row(key, {"Name": {"title": []}})
    api.update_row(key, {"Name": {"title": []}})
    api.query_data_source(key, {"page_size": 1}, properties=("Name", "AEK Key"))
    assert calls[0][2]["initial_data_source"] == {"properties": {"Name": {"title": {}}}}
    assert calls[1][2]["parent"] == {"type": "data_source_id", "data_source_id": key}
    assert calls[2][0] == "PATCH"
    assert calls[3][1].endswith(
        f"/data_sources/{key}/query?filter_properties=Name&filter_properties=AEK+Key",
    )

    def rejected(request, timeout):
        raise HTTPError(request.full_url, 403, "private", {}, BytesIO(b"private"))

    monkeypatch.setattr(api._opener, "open", rejected)
    with pytest.raises(Error, match="HTTP 403") as failure:
        api.query_data_source(key, {"page_size": 1})
    assert not isinstance(failure.value, notion.WriteRejected)
