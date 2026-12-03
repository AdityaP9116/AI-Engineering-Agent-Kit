import hashlib
import os
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

SQL = Path(__file__).resolve().parents[1] / "migrations"
FIELDS = "id, owner, title, status, evidence"


def connect():
    dsn = os.environ.get("E2_DATABASE_URL")
    if not dsn:
        raise RuntimeError("Set E2_DATABASE_URL to a dedicated local fixture")
    settings = conninfo_to_dict(dsn)
    host = settings.get("host", "")
    loopback = {"127.0.0.1", "::1"}
    if not host or not (host in loopback or host.startswith("/") and "," not in host):
        raise RuntimeError("Use a numeric loopback host or an absolute Unix socket directory")
    if (
        {"hostaddr", "service"} & settings.keys()
        or "PGHOSTADDR" in os.environ
        or "PGSERVICE" in os.environ
    ):
        raise RuntimeError("Remove libpq hostaddr and service overrides for this local fixture")
    return psycopg.connect(dsn, connect_timeout=3, row_factory=dict_row)


def migrate(conn):
    # Serialize concurrent first runs and commit DDL and receipts together.
    conn.execute("SELECT pg_advisory_xact_lock(72124001)")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS verification_migrations (
            version text PRIMARY KEY, sha256 text NOT NULL
        )
    """)
    for path in sorted(SQL.glob("[0-9][0-9][0-9]_*.sql")):
        content = path.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        version = path.name.split("_", 1)[0]
        existing = conn.execute(
            "SELECT sha256 FROM verification_migrations WHERE version = %s", (version,)
        ).fetchone()
        if existing is None:
            conn.execute(content.decode())
            conn.execute(
                "INSERT INTO verification_migrations VALUES (%s, %s)", (version, digest)
            )
        elif existing["sha256"] != digest:
            raise RuntimeError(f"Applied migration changed: {path.name}")


def list_runs(conn, owner):
    return conn.execute(
        f"SELECT {FIELDS} FROM verification_runs WHERE owner = %s ORDER BY id", (owner,)
    ).fetchall()


def get_run(conn, owner, run_id):
    return conn.execute(
        f"SELECT {FIELDS} FROM verification_runs WHERE owner = %s AND id = %s",
        (owner, run_id),
    ).fetchone()


def set_status(conn, owner, run_id, status):
    return conn.execute(
        f"UPDATE verification_runs SET status = %s WHERE owner = %s AND id = %s "
        f"RETURNING {FIELDS}",
        (status, owner, run_id),
    ).fetchone()
