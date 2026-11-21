import json
from io import BytesIO
from urllib.error import HTTPError

import pytest

from aek import knowledge, notion, routing
from aek.cli import main
from aek.core import Error, get, required
from aek.evaluation import PortfolioFixture, run_evaluation

STANDARD = {
    "id": "standard-fixture", "provider": "openai", "tier": "STANDARD",
    "efforts": ["low", "medium"], "context": 8000, "tools": [],
    "available": True, "billing": "included",
}
PREMIUM = STANDARD | {
    "id": "premium-fixture", "tier": "FRONTIER", "billing": "additional", "efforts": ["high"],
}


def test_route_availability_skill_fit_and_billing():
    task = {"category": "research", "complexity": 3, "independent_specialties": ["math", "review"]}
    models = [STANDARD, PREMIUM]
    route = routing.recommend(task, models, "deep-research", allow_paid=True)
    assert route["model"] == STANDARD["id"] and route["blocked_model"] == PREMIUM["id"]
    assert len(route["specialists"]) == 2
    with_approval = routing.recommend(
        task, models, "deep-research", allow_paid=True, approval="review/42",
    )
    assert with_approval["model"] == PREMIUM["id"] and with_approval["dispatches"] == 0
    assert routing.recommend(task, [PREMIUM | {"available": False}], "balanced")["model"] is None
    assert routing.recommend(task | {"tools": ["vision"]}, models, "balanced")["model"] is None
    assert routing.recommend(task, models, "balanced", host="claude")["strategy"] == "current-session"
    assert routing.recommend({"category": "mechanical"}, [], "economy")["strategy"] == "deterministic"
    with pytest.raises(Error, match="positive"):
        routing.registry([STANDARD | {"context": True}])


def test_usage_unknown_and_zero_preserved(project):
    _, store = project
    with store.transaction() as conn:
        knowledge.usage(conn, "one", {"source": "git:logs/one", "provider": "provider", "input_tokens": 7})
        knowledge.usage(conn, "two", {"source": "git:logs/two", "provider": "provider", "input_tokens": 0})
        report = knowledge.usage_report(conn)
    assert report["known_totals"] == {"input_tokens": 7}
    assert report["records_per_metric"] == {"input_tokens": 2}


def test_notion_reconcile_timeout_without_duplicate_writes(project):
    _, store = project

    class TimeoutGateway(PortfolioFixture):
        def create(self, parent, title, children):
            super().create(parent, title, children)
            raise Error("Simulated timeout after commit")

    fixture = TimeoutGateway()
    with pytest.raises(Error, match="approval"):
        notion.create_portfolio(store, "sample", fixture.parent, fixture, approve=False)
    assert fixture.calls == 0
    with pytest.raises(Error, match="timeout"):
        notion.create_portfolio(store, "sample", fixture.parent, fixture, approve=True)
    with store.transaction(write=False) as conn:
        assert required(conn, "notion", "sample")["state"] == "pending"
        assert required(conn, "project", "sample")["notion_url"] is None
    with pytest.raises(Error, match="Ambiguous"):
        notion.create_portfolio(store, "sample", fixture.parent, fixture, approve=True)
    recovered = notion.reconcile(store, "sample", "sample", fixture.child, fixture)
    assert recovered["state"] == "verified" and fixture.calls == 4
    assert notion.create_portfolio(store, "sample", fixture.parent, fixture, approve=True) == recovered


def test_notion_missing_auth_linked_scope_and_validation(project, capsys, monkeypatch):
    root, store = project
    fixture = PortfolioFixture()
    monkeypatch.delenv("AEK_NOTION_TOKEN", raising=False)
    assert main(["--root", str(root), "notion", "create", "--parent", fixture.parent]) == 2
    assert "--approve-write" in capsys.readouterr().err
    assert main(["--root", str(root), "notion", "create", "--parent", fixture.parent, "--approve-write"]) == 2
    assert "AEK_NOTION_TOKEN" in capsys.readouterr().err
    with store.transaction(write=False) as conn:
        assert get(conn, "notion", "sample") is None
    assert notion.attach(store, "sample", fixture.parent)["state"] == "linked"
    assert notion.attach(store, "sample", fixture.parent, fixture)["state"] == "verified"
    with store.transaction() as conn:
        knowledge.handoff(conn, "brief", {"objective": "Review", "next_action": "Verify"})
    with pytest.raises(Error, match="created by AEK"):
        notion.publish(store, "sample", "handoff", "brief", fixture, approve=True)
    with pytest.raises(Error, match="permitted host"):
        notion.page_id(f"https://www.notion.so.evil.example/{fixture.parent}")


def test_notion_rest_header_body_and_no_server_error_leak(monkeypatch):
    class Response(BytesIO):
        pass

    fixture = PortfolioFixture()
    token = "ntn_fixture012345678"
    api = notion.NotionApi(token)
    requests = []

    def open_response(req, timeout):
        requests.append(req)
        return Response(b'{"fixture":true}')

    monkeypatch.setattr(api._opener, "open", open_response)
    assert api.create(fixture.parent, "test", []) == {"fixture": True}
    request = requests[0]
    assert request.full_url == "https://api.notion.com/v1/pages"
    assert request.get_header("Notion-version") == "2026-03-11"
    assert request.get_header("Authorization") == f"Bearer {token}"
    assert json.loads(request.data)["parent"]["page_id"] == fixture.parent

    def fail(req, timeout):
        raise HTTPError(req.full_url, 401, token, {}, Response(token.encode()))

    monkeypatch.setattr(api._opener, "open", fail)
    with pytest.raises(Error, match="HTTP 401") as info:
        api.page(fixture.parent)
    assert token not in str(info.value)


def test_notion_brief_portfolio_scope_and_content_budget(project):
    _, store = project

    class ReadGateway(PortfolioFixture):
        def children(self, key, cursor):
            return {
                "results": [{
                    "id": self.child, "type": "paragraph", "last_edited_time": "2026-11-20",
                    "paragraph": {"rich_text": [{"plain_text": "Research design fixture"}]},
                }],
                "has_more": False,
            }

    fixture = ReadGateway()
    notion.attach(store, "sample", fixture.parent, fixture)
    brief = notion.brief(store, "sample", fixture, "research", None, 100)
    assert brief["records"][0]["excerpt"] == "Research design fixture"
    assert brief["trust"] == "untrusted-evidence"
    assert not notion.brief(store, "sample", fixture, "unrelated", None, 100)["records"]
    fixture.created = {
        "id": fixture.child, "url": f"https://www.notion.so/{fixture.child}",
        "parent": {"page_id": fixture.child},
    }
    with pytest.raises(Error, match="outside"):
        notion.brief(store, "sample", fixture, "", fixture.child, 100)


def test_definitely_rejected_write_removes_pending_receipt(project):
    _, store = project

    class RejectedGateway(PortfolioFixture):
        def create(self, parent, title, children):
            raise notion.WriteRejected("Fixture: request rejected")

    fixture = RejectedGateway()
    with pytest.raises(notion.WriteRejected):
        notion.create_portfolio(store, "sample", fixture.parent, fixture, approve=True)
    with store.transaction(write=False) as conn:
        assert get(conn, "notion", "sample") is None
    accepted = PortfolioFixture()
    assert notion.create_portfolio(store, "sample", accepted.parent, accepted, approve=True)["state"] == "verified"


def test_local_behavior_scenarios():
    result = run_evaluation()
    assert result["passed"]
    assert len(result["scenarios"]) == 6
