# E3 local delivery and recovery

Run from `examples/verification-dashboard` on Linux or WSL with Unix sockets,
IPv4 loopback, and the Chromium system libraries available. Use Node 22.23.5,
uv 0.13.6, and Python 3.12.14 for CI parity. The staged E2 host has system
Python 3.12.3 and can use that interpreter for its portable replay. Use native
PostgreSQL 16.15 with a matching runtime library and share directory. The
launcher supplies only synthetic data and creates a fresh fixture on every run.

## Install and run

Activate the pinned Node and uv executables using your local toolchain. Use an
absolute path for the browser cache because the installer and suite run from
different package directories.

```sh
uv sync --locked --python 3.12.14
npm --prefix web ci
npm --prefix browser ci
export PLAYWRIGHT_BROWSERS_PATH="$PWD/browser/.chromium"
browser/node_modules/.bin/playwright install chromium
uv run --locked python delivery/run.py --pg-bin /usr/lib/postgresql/16/bin
```

With a portable runtime, substitute its bin directory and export its matching
library directory. For example, set `PG_RUNTIME` to the top-level directory
of the extracted Ubuntu PostgreSQL runtime and run:

```sh
export LD_LIBRARY_PATH="$PG_RUNTIME/usr/lib/x86_64-linux-gnu"
uv run --locked python delivery/run.py --pg-bin "$PG_RUNTIME/usr/lib/postgresql/16/bin"
```

Append `--serve` to launch an interactive fixture. Open the printed loopback
URL and follow the dashboard README journey. Ctrl+C stops the server and deletes
the disposable cluster. The launcher owns its cluster, uses a mode-0700 temp
directory, disables TCP in PostgreSQL, and starts FastAPI via
`python -m dashboard --port 0`. Readiness requires the production HTML shell and
a live seeded Atlas API response. E2's database connection guard continues to
accept only a single numeric loopback address or a single absolute Unix socket
directory and rejects libpq service and host-address overrides. The E2 identity
selector grants access to both synthetic identities to anyone who can reach
the local app.

The test command builds the production bundle and runs TypeScript checks, web
unit tests, contract drift, all database-backed API tests, and four Chromium
specs. Browser cases run serially in isolated browser contexts. One case writes
VR-102 through FastAPI and resets its synthetic status in cleanup. Only the
loading/error case intercepts the queue request, holds it until the accessible
loading status is visible, returns one 503, then checks that a real API retry
succeeds. The browser package pins Playwright 1.65.1 and Chromium revision 1255.

## Recovery rehearsal

The native command changes VR-102 from Fail to Pass through the local API,
stops the app, and checks Pass after restarting it against the source cluster.
It stops the app again before taking a custom-format `pg_dump`. The launcher
restores the dump in a transaction to a second freshly initialized cluster. It
checks the restored 001 receipt against the SHA-256 of the checked-in migration,
replays migration verification, and starts the same app against the restored
cluster. It checks readiness and confirms VR-102 still shows Pass through the
API. Both clusters and the dump are temporary. E3 does not change the E2 app source, lockfile or database migration, so
restarting the same artifact is sufficient for this example's application
recovery rehearsal. Downgrading the schema or recovering real data is outside
this fixture.

## Ubuntu CI parity

On a Linux host with an already running local Docker Engine and installed
Chromium system libraries, run the same dependency installation and use the
container lane.

```sh
docker pull docker.io/library/postgres:16.16-bookworm
uv run --locked python delivery/run.py --container
```

The container runs without networking or published ports, sharing a Unix
socket through a private host directory. The fixture uses local trust with
synthetic data. CI runs the web, contract, API and browser gates. The full
backup and restore drill runs in native mode. The image is version-pinned by
tag. The workflow scopes push and pull request triggers to the example and its
workflow file, uses read-only contents access and uses job-local caches.
Native Windows is unqualified because the launcher requires Linux paths and
a shared Unix socket. Docker Desktop and WSL container-mode socket sharing are
also unqualified. See [E3 qualification](QUALIFICATION.md) for the recorded checks.
