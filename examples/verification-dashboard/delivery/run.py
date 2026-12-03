"""Run the E3 checks with a fresh synthetic PostgreSQL 16 fixture."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
PG_TAG = "docker.io/library/postgres:16.16-bookworm"
DB = "dashboard"
IDENTITY = {"X-E2-Identity": "atlas"}
QUEUE = "/api/v1/runs"
TARGET = f"{QUEUE}/VR-102"
HTTP = build_opener(ProxyHandler({}))


def command(*args, **kwargs):
    return subprocess.run(args, cwd=ROOT, check=True, **kwargs)


def output(*args, **kwargs):
    return command(*args, stdout=subprocess.PIPE, text=True, **kwargs).stdout.strip()


def wait_until(probe, description, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = probe()
        if result:
            return result
        time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for {description}")


@contextmanager
def portable(pg_bin, root):
    data, socket = root / "data", root / "socket"
    socket.mkdir(mode=0o700)
    version = output(pg_bin / "postgres", "--version")
    if not re.search(r"\b16\.15\b", version):
        raise RuntimeError(f"Expected PostgreSQL 16.15, got {version}")
    command(pg_bin / "initdb", "-D", data, "-U", "postgres", "-A", "trust",
            "--no-locale", "--encoding=UTF8")
    try:
        command(pg_bin / "pg_ctl", "-D", data, "-l", root / "postgres.log", "-w", "start",
                "-o", f"-c listen_addresses='' -k {socket}")
        command(pg_bin / "createdb", "-h", socket, "-U", "postgres", DB)
        yield socket
    finally:
        if (data / "postmaster.pid").exists():
            command(pg_bin / "pg_ctl", "-D", data, "-w", "stop", "-m", "fast")
        if (root / "postgres.log").exists():
            print((root / "postgres.log").read_text(), flush=True)


@contextmanager
def container(root):
    socket = root / "socket"
    socket.mkdir()
    # The private parent prevents other host users reaching this bind mount.
    socket.chmod(0o777)
    name = f"aek-e3-{root.name}"
    command("docker", "run", "--detach", "--pull=never", "--name", name, "--network", "none",
            "--mount", f"type=bind,src={socket},dst=/fixture-socket",
            "-e", "POSTGRES_DB=dashboard", "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
            # The image entrypoint bootstraps via its default in-container socket.
            PG_TAG, "-c", "listen_addresses=", "-c",
            "unix_socket_directories=/var/run/postgresql,/fixture-socket")
    try:
        def ready():
            return subprocess.run(
                ["docker", "exec", name, "sh", "-ec",
                 'test "$(cat /proc/1/comm)" = postgres && '
                 "pg_isready -q -h /fixture-socket -U postgres -d dashboard"],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
            ).returncode == 0

        wait_until(ready, "container PostgreSQL", seconds=60)
        yield socket
    finally:
        try:
            command("docker", "logs", name)
        finally:
            command("docker", "rm", "-f", "-v", name)


def fixture_env(socket):
    env = {key: value for key, value in os.environ.items() if not key.startswith("PG")}
    env["E2_DATABASE_URL"] = f"host={socket} dbname={DB} user=postgres"
    return env


def api(origin, route, method="GET", data=None):
    headers = {**IDENTITY, "Content-Type": "application/json"}
    body = json.dumps(data).encode() if data is not None else None
    with HTTP.open(Request(origin + route, body, headers, method=method), timeout=5) as response:
        return json.load(response)


@contextmanager
def app_server(root, env, label):
    log_path = root / f"{label}.log"
    with log_path.open("w") as log, subprocess.Popen(
        [sys.executable, "-m", "dashboard", "--port", "0"],
        cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
    ) as server:
        try:
            def announced_port():
                if server.poll() is not None:
                    raise RuntimeError(f"Dashboard exited with status {server.returncode}")
                return re.search(
                    r"Uvicorn running on (http://127\.0\.0\.1:\d+)", log_path.read_text()
                )

            origin = wait_until(announced_port, "dashboard loopback listener").group(1)
            rows = api(origin, QUEUE)
            if len(rows) != 8 or {row["owner"] for row in rows} != {"Atlas"}:
                raise RuntimeError("Readiness check did not return the synthetic Atlas queue")
            with HTTP.open(origin + "/", timeout=5) as response:
                if response.status != 200 or response.headers.get_content_type() != "text/html":
                    raise RuntimeError("Dashboard readiness check did not return the built HTML")
            yield origin
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            print(log_path.read_text(), flush=True)


def python(*args, env=None):
    command(sys.executable, *args, env=env)


def assert_saved(origin):
    row = api(origin, TARGET)
    if (row["id"], row["owner"], row["status"]) != ("VR-102", "Atlas", "pass"):
        raise RuntimeError(f"Unexpected row after recovery: {row}")


def prepare_database(env):
    python("-m", "dashboard.setup_db", "migrate", env=env)
    python("-m", "dashboard.setup_db", "seed", env=env)


def gates(root, env):
    python("-m", "pytest", "-q", env=env)
    with app_server(root, env, "initial") as origin:
        command("npm", "--prefix", "browser", "test", env={**env, "E3_BASE_URL": origin})


def recovery(root, pg_bin, source_socket, source_env):
    # Restore into a separate cluster while the source and dump remain available.
    with app_server(root, source_env, "recovery-write") as origin:
        if api(origin, TARGET)["status"] != "fail":
            raise RuntimeError("Recovery requires the original synthetic seed status")
        if api(origin, TARGET, "PATCH", {"status": "pass"})["status"] != "pass":
            raise RuntimeError("Recovery setup did not save the requested status")
    with app_server(root, source_env, "recovery-restart") as origin:
        assert_saved(origin)

    backup = root / "dashboard.dump"
    command(pg_bin / "pg_dump", "-h", source_socket, "-U", "postgres", "-Fc", "-f", backup, DB)
    restored = root / "restored"
    restored.mkdir(mode=0o700)
    with portable(pg_bin, restored) as socket:
        command(pg_bin / "pg_restore", "-h", socket, "-U", "postgres", "-d", DB,
                "--no-owner", "--no-privileges", "--exit-on-error", "--single-transaction",
                backup)
        migration = ROOT / "migrations" / "001_runs.sql"
        expected = "001|" + hashlib.sha256(migration.read_bytes()).hexdigest()
        actual = output(pg_bin / "psql", "-XAt", "-h", socket, "-U", "postgres", "-d", DB,
                        "-v", "ON_ERROR_STOP=1", "-c",
                        "SELECT version, sha256 FROM verification_migrations ORDER BY version")
        if actual != expected:
            raise RuntimeError(f"Restored migration receipt mismatch: {actual}")
        env = fixture_env(socket)
        python("-m", "dashboard.setup_db", "migrate", env=env)
        with app_server(restored, env, "recovery-restored") as origin:
            assert_saved(origin)
    print("Recovery passed: restart, backup, fresh restore, receipt and saved status.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pg-bin", type=Path, help="PostgreSQL 16.15 bin directory")
    mode.add_argument("--container", action="store_true", help=f"use local image {PG_TAG}")
    parser.add_argument("--serve", action="store_true", help="serve a fresh fixture until Ctrl+C")
    args = parser.parse_args()

    # Never let inherited libpq variables redirect native admin commands.
    for key in list(os.environ):
        if key.startswith("PG"):
            del os.environ[key]
    if not args.serve:
        command("npm", "--prefix", "web", "run", "lint")
        command("npm", "--prefix", "web", "test")
    command("npm", "--prefix", "web", "run", "build")
    if not args.serve:
        python("-m", "dashboard.contract", "check")

    with tempfile.TemporaryDirectory(prefix="e3-", dir="/tmp") as folder:
        root = Path(folder)
        pg_bin = args.pg_bin.resolve() if args.pg_bin else None
        fixture = container(root) if args.container else portable(pg_bin, root)
        with fixture as socket:
            env = fixture_env(socket)
            prepare_database(env)
            if args.serve:
                with app_server(root, env, "serve") as origin:
                    print(f"Dashboard ready at {origin}/ (Ctrl+C to stop)", flush=True)
                    try:
                        while True:
                            time.sleep(60)
                    except KeyboardInterrupt:
                        pass
            else:
                gates(root, env)
                if pg_bin:
                    recovery(root, pg_bin, socket, env)


if __name__ == "__main__":
    main()
