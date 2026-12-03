import logging
import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from dashboard import db
from dashboard.api import app
from dashboard.contract import TARGET, generate

client = TestClient(app)
ATLAS = {"X-E2-Identity": "atlas"}
BEACON = {"X-E2-Identity": "beacon"}


def test_generated_openapi_matches_typed_client():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert generate(response.json()) == TARGET.read_text(encoding="utf-8")


@pytest.mark.parametrize("headers", [{}, {"X-E2-Identity": "unknown"}])
def test_identity_is_required(headers):
    assert client.get("/api/v1/runs", headers=headers).status_code == 401
    assert client.get("/api/v1/runs/VR-101", headers=headers).status_code == 401
    response = client.patch("/api/v1/runs/VR-101", headers=headers, json={"status": "pass"})
    assert response.status_code == 401


@pytest.mark.parametrize("body", [{"status": "invalid"}, {"status": "pass", "owner": "Beacon"}])
def test_status_payload_validation(body):
    assert client.patch("/api/v1/runs/VR-101", headers=ATLAS, json=body).status_code == 422


def test_unavailable_database_reports_correlated_error(monkeypatch, caplog):
    def unavailable():
        raise psycopg.OperationalError("test marker should stay private")

    monkeypatch.setattr(db, "connect", unavailable)
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        response = client.get("/api/v1/runs", headers=ATLAS)
    assert response.status_code == 503
    assert response.json() == {"detail": "Local database unavailable"}
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"] in caplog.text
    assert "route=/api/v1/runs status=503" in caplog.text
    assert "test marker" not in caplog.text


@pytest.fixture
def database():
    if not os.getenv("E2_DATABASE_URL"):
        pytest.skip("Set E2_DATABASE_URL to an empty disposable PostgreSQL fixture")
    with db.connect() as conn:
        db.migrate(conn)
        conn.execute((db.SQL / "seed.sql").read_text())
    return db.connect


def test_migration_and_seed_are_repeatable(database):
    with database() as conn:
        db.migrate(conn)
        db.migrate(conn)
        conn.execute((db.SQL / "seed.sql").read_text())
        assert conn.execute("SELECT count(*) AS n FROM verification_runs").fetchone()["n"] == 10
        receipt = conn.execute("SELECT version FROM verification_migrations").fetchall()
        assert receipt == [{"version": "001"}]
        index = conn.execute("SELECT to_regclass('verification_runs_owner_id') AS name")
        assert index.fetchone()["name"] == "verification_runs_owner_id"


@pytest.mark.parametrize("own,other,id_,other_id,count,owner", [
    (ATLAS, BEACON, "VR-101", "VR-201", 8, "Atlas"),
    (BEACON, ATLAS, "VR-201", "VR-101", 2, "Beacon"),
])
def test_each_identity_reads_and_updates_only_own_runs(database, own, other, id_, other_id,
                                                       count, owner):
    list_response = client.get("/api/v1/runs", headers=own)
    assert list_response.status_code == 200
    rows = list_response.json()
    assert len(rows) == count
    assert {row["owner"] for row in rows} == {owner}

    route = f"/api/v1/runs/{id_}"
    denied_route = f"/api/v1/runs/{other_id}"
    before = client.get(route, headers=own).json()
    other_before = client.get(denied_route, headers=other).json()
    assert client.get(denied_route, headers=own).status_code == 404
    denied = client.patch(denied_route, headers=own, json={"status": "fail"})
    assert denied.status_code == 404
    assert client.get(denied_route, headers=other).json() == other_before

    new_status = "fail" if before["status"] != "fail" else "queued"
    try:
        saved = client.patch(route, headers=own, json={"status": new_status})
        assert saved.status_code == 200
        assert saved.json() == {**before, "status": new_status}
        assert TestClient(app).get(route, headers=own).json() == saved.json()
        with database() as conn:
            conn.execute((db.SQL / "seed.sql").read_text())
            assert db.get_run(conn, owner, id_)["status"] == new_status
    finally:
        client.patch(route, headers=own, json={"status": before["status"]})
