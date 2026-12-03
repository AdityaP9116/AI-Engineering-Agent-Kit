"""Loopback-only team request board for disposable synthetic data."""

import argparse
import json
import sqlite3
from contextlib import closing
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter

ASSETS = Path(__file__).with_name("public")
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
API = "/api/requests"
MAX_BODY = 1024
MAX_TITLE = 80
CAPACITY = 100


class BoardHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self, *_args):
        # The default request line can contain user-supplied data.
        pass

    def respond(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        route = self.path if self.path in STATIC or self.path == API else "unknown"
        print(f"route={route} status={status.value} "
              f"elapsed_ms={(perf_counter() - self.started) * 1000:.2f}", flush=True)
        self.wfile.write(body)

    def json_response(self, status, value):
        self.respond(status, json.dumps(value).encode(), "application/json")

    def check_local(self):
        self.started = perf_counter()
        authority = f"127.0.0.1:{self.server.server_port}"
        if (self.headers.get_all("Host") != [authority]
                or self.headers.get("Origin") not in (None, f"http://{authority}")):
            self.json_response(HTTPStatus.FORBIDDEN, {"error": "Use the local board URL."})
            return False
        return True

    def do_GET(self):
        if not self.check_local():
            return
        if self.path in STATIC:
            filename, content_type = STATIC[self.path]
            self.respond(HTTPStatus.OK, (ASSETS / filename).read_bytes(), content_type)
        elif self.path == API:
            try:
                with closing(sqlite3.connect(self.server.database)) as db:
                    rows = db.execute("SELECT id, title FROM requests ORDER BY id DESC").fetchall()
            except sqlite3.Error:
                self.storage_error()
                return
            self.json_response(HTTPStatus.OK, [{"id": key, "title": title} for key, title in rows])
        else:
            self.json_response(HTTPStatus.NOT_FOUND, {"error": "Page not found."})

    def read_title(self):
        sizes = self.headers.get_all("Content-Length", [])
        if (len(sizes) != 1 or not sizes[0].isascii() or not sizes[0].isdigit()
                or len(sizes[0]) > 4 or int(sizes[0]) > MAX_BODY):
            raise ValueError("Send a JSON body of at most 1024 bytes.")
        try:
            payload = json.loads(self.rfile.read(int(sizes[0])).decode("utf-8"))
        except (ValueError, TimeoutError, RecursionError):
            raise ValueError("Send a valid JSON request.") from None
        if not isinstance(payload, dict) or payload.keys() != {"title"}:
            raise ValueError("Provide only a title.")
        title = payload["title"]
        if not isinstance(title, str) or not title.strip() or not title.strip().isprintable():
            raise ValueError("Enter a title using printable text.")
        title = title.strip()
        if len(title) > MAX_TITLE:
            raise ValueError("Use at most 80 characters.")
        return title

    def storage_error(self):
        self.json_response(HTTPStatus.SERVICE_UNAVAILABLE,
                           {"error": "Storage is unavailable. Try loading the board again."})

    def do_POST(self):
        if not self.check_local():
            return
        if self.path != API:
            self.json_response(HTTPStatus.NOT_FOUND, {"error": "Page not found."})
            return
        if (self.headers.get_content_type() != "application/json"
                or self.headers.get("Transfer-Encoding") is not None):
            self.json_response(HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                               {"error": "Send JSON with a content length."})
            return
        try:
            title = self.read_title()
        except ValueError as error:
            self.json_response(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        try:
            with closing(sqlite3.connect(self.server.database)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                count = db.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
                key = None
                if count < CAPACITY:
                    key = db.execute("INSERT INTO requests (title) VALUES (?)", (title,)).lastrowid
        except sqlite3.Error:
            self.storage_error()
            return
        if key is None:
            self.json_response(HTTPStatus.CONFLICT, {"error": "This board has 100 requests."})
            return
        self.json_response(HTTPStatus.CREATED, {"id": key, "title": title})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True, help="Disposable demo data directory")
    parser.add_argument("--port", type=int, default=8000, help="Local port, or 0 for automatic")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    with ThreadingHTTPServer(("127.0.0.1", args.port), BoardHandler) as server:
        args.data_dir.mkdir(parents=True, exist_ok=True)
        server.database = args.data_dir / "team-board.sqlite3"
        with closing(sqlite3.connect(server.database)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS requests (id INTEGER PRIMARY KEY, title TEXT NOT NULL "
                f"CHECK (length(title) BETWEEN 1 AND {MAX_TITLE}))"
            )
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
