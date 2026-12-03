"""Run the board contract via loopback (default) or in-memory HTTP streams."""

import argparse
import http.client
import io
import json
import os
import signal
import subprocess
import sys
from contextlib import contextmanager, redirect_stdout
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from unittest.mock import patch
from urllib.parse import urlsplit

import app

HERE = Path(__file__).resolve().parent


class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.elements = {}

    def handle_starttag(self, tag, attrs):
        self.elements.setdefault(tag, []).append(dict(attrs))


@contextmanager
def live(directory):
    with TemporaryDirectory(prefix="team-board-logs-") as capture:
        log_path = Path(capture) / "server.log"
        # The handler flushes logs before writing the response body.
        with log_path.open("wb") as output, subprocess.Popen(
            [sys.executable, str(HERE / "app.py"), "--data-dir", directory, "--port", "0"],
            stdout=output, stderr=subprocess.STDOUT,
        ) as process:
            logs = []
            try:
                try:
                    deadline = perf_counter() + 10
                    while True:
                        with log_path.open(errors="replace") as captured:
                            line = captured.readline()
                        if line.endswith("\n"):
                            break
                        if process.poll() is not None:
                            raise RuntimeError("Board exited before announcing its address")
                        if perf_counter() >= deadline:
                            raise TimeoutError("Board did not announce its address within 10 seconds")
                        sleep(0.01)
                    address = urlsplit(line.strip())
                    if address.hostname != "127.0.0.1" or not address.port:
                        raise RuntimeError(f"Board failed to start: {address.geturl()}")

                    def request(method, path, body=None, headers=None):
                        connection = http.client.HTTPConnection(address.hostname, address.port, timeout=5)
                        try:
                            connection.request(method, path, body, headers or {})
                            response = connection.getresponse()
                            return response.status, response.read()
                        finally:
                            connection.close()

                    yield request, logs
                finally:
                    try:
                        if process.poll() is None:
                            process.send_signal(signal.SIGINT if os.name != "nt" else signal.SIGTERM)
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                        raise
                    finally:
                        logs.extend(log_path.read_text(errors="replace").splitlines())
            except Exception as exc:
                if logs:
                    exc.add_note("\n".join(logs))
                raise
            del logs[:1]  # Exclude the startup address from the request logs.
            if os.name != "nt":
                assert process.returncode == 0, logs


class StreamServer:
    def __init__(self, address, handler):
        assert address == ("127.0.0.1", 0)
        self.server_port = 8000
        self.handler = handler

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        pass

    def serve_forever(self):
        raise KeyboardInterrupt

    def finish_request(self, method, path, body, headers):
        incoming = io.BytesIO(
            (f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:8000\r\n"
             f"Content-Length: {len(body)}\r\n"
             + "".join(f"{key}: {value}\r\n" for key, value in headers.items())
             + "\r\n").encode() + body
        )
        outgoing = io.BytesIO()

        class Connection:
            def settimeout(self, _timeout):
                pass

            def makefile(self, _mode, _size):
                return incoming

            def sendall(self, data):
                outgoing.write(data)

        self.handler(Connection(), ("127.0.0.1", 0), self)
        head, body = outgoing.getvalue().split(b"\r\n\r\n", 1)
        return int(head.split()[1]), body


@contextmanager
def streams(directory):
    server = StreamServer(("127.0.0.1", 0), app.BoardHandler)
    output = io.StringIO()

    def request(method, path, body=None, headers=None):
        return server.finish_request(method, path, body or b"", headers or {})

    logs = []
    with (patch.object(app, "ThreadingHTTPServer", return_value=server) as constructor,
          patch.object(sys, "argv", ["app.py", "--data-dir", directory, "--port", "0"]),
          redirect_stdout(output)):
        app.main()
        constructor.assert_called_once_with(("127.0.0.1", 0), app.BoardHandler)
        assert output.getvalue().startswith("http://127.0.0.1:8000/")
        yield request, logs
    logs.extend(output.getvalue().splitlines())


def verify(start, directory):
    title = "Reserve the demo room"
    api = "/api/requests"
    headers = {"Content-Type": "application/json"}
    with start(directory) as (request, logs):
        pages = [request("GET", path) for path in ("/", "/style.css", "/app.js")]
        assert all(code == 200 for code, _ in pages)
        size = sum(len(body) for _, body in pages)
        assert size < 12 * 1024, size
        markup = Markup()
        markup.feed(pages[0][1].decode())
        elements = markup.elements
        assert elements["html"][0]["lang"] == "en"
        assert len(elements["main"]) == len(elements["h1"]) == 1
        assert any(meta.get("name") == "viewport" for meta in elements["meta"])
        assert elements["label"][0]["for"] == elements["input"][0]["id"]
        assert {"required", "maxlength", "aria-describedby"} <= elements["input"][0].keys()
        assert any(p.get("role") == "status" for p in elements["p"])
        assert any(p.get("role") == "alert" for p in elements["p"])
        assert request("GET", api) == (200, b"[]")
        for body in (b"{}", b"{", b'{"title":"  "}', b'{"title":42}',
                     json.dumps({"title": "x" * 81}).encode(), b"x" * 1025):
            assert request("POST", api, body, headers)[0] == 400
        assert request("POST", api, b"title=demo",
                       {"Content-Type": "application/x-www-form-urlencoded"})[0] == 415
        assert request("GET", api) == (200, b"[]")
        body = json.dumps({"title": f" {title} "}).encode()
        code, result = request("POST", api, body, headers)
        saved = {"id": 1, "title": title}
        assert code == 201 and json.loads(result) == saved
        assert request("GET", "/missing")[0] == 404
        times = []
        for _ in range(20):
            before = perf_counter()
            code, result = request("GET", api)
            times.append((perf_counter() - before) * 1000)
            assert code == 200 and json.loads(result) == [saved]
        p95 = sorted(times)[18]
        assert p95 < 250, times
    assert any("route=/api/requests status=201 elapsed_ms=" in line for line in logs)
    assert any("route=/api/requests status=400 elapsed_ms=" in line for line in logs)
    assert all(title not in line for line in logs)
    with start(directory) as (request, _):
        assert json.loads(request("GET", api)[1]) == [saved]
        for _ in range(99):
            assert request("POST", api, body, headers)[0] == 201
        assert request("POST", api, body, headers)[0] == 409
        assert len(json.loads(request("GET", api)[1])) == 100
    assert sorted(p.name for p in Path(directory).iterdir()) == ["team-board.sqlite3"]
    print(f"PASS {start.__name__}: API, persistence across restart, limits, markup and logs")
    print(f"UI {size} bytes (<12288); GET p95 {p95:.2f} ms (<250; 20 sequential reads)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--streams", action="store_true", help="Use local streams without sockets")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="team-board-") as directory:
        verify(streams if args.streams else live, directory)
