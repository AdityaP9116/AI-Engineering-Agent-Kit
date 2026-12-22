# Verification dashboard

E2 is a local React and TypeScript verification queue backed by FastAPI and
PostgreSQL. It uses the warm paper canvas, semantic status tokens, split
queue and detail panels, and stacked mobile rows from the [E1 B Rune
mock](../frontend-e1/builds/rune/DESIGN.md). The [three text guides](guidance/README.md)
and Rune are optional. E2 keeps the visual reference in its own stylesheet.

## Run the fixture

Use Python 3.12 or 3.13, uv, Node 22, and an empty PostgreSQL database you own
for this test. Normal dependency resolution requires a package registry or a
complete local cache. See [qualification](QUALIFICATION.md) for this checkout's
environment limits.

```sh
cd examples/verification-dashboard
uv sync --locked --python 3.12
npm --prefix web ci
npm --prefix web run build
```

If an existing local Docker engine and a local PostgreSQL 16 image are
available, the following creates a dedicated fixture on a random loopback
port. Keep these shell variables in the same shell until cleanup. The
password shown here is disposable synthetic configuration.

```sh
fixture="e2-dashboard-$(python3 -c 'import uuid; print(uuid.uuid4().hex[:12])')"
docker run -d --pull=never --name "$fixture" -p 127.0.0.1::5432 \
  -e POSTGRES_DB=e2_dashboard -e POSTGRES_PASSWORD=e2_fixture postgres:16
docker exec "$fixture" pg_isready -U postgres -d e2_dashboard
```

Repeat the last readiness check if the database is still starting, then run
the following. For your own portable PostgreSQL fixture, set
`E2_DATABASE_URL` to its numeric loopback address or private Unix socket instead.

```sh
db_port=$(docker port "$fixture" 5432/tcp | cut -d: -f2)
export E2_DATABASE_URL="postgresql://postgres:e2_fixture@127.0.0.1:$db_port/e2_dashboard"
uv run --locked python -m dashboard.setup_db migrate
uv run --locked python -m dashboard.setup_db seed
uv run --locked python -m dashboard --port 8000
```

Open `http://127.0.0.1:8000`. Select **Atlas**, search for *compatibility*,
and filter by **Fail**. Open **API contract compatibility**, choose **Pass**,
and save. The current status filter resets if it would hide the changed run.
Reload to check persistence, then select **Beacon** and confirm its queue
contains only Beacon runs. Search for an absent phrase to see the empty
results state, then use **Reset filters**. For a loading check, throttle the
network in your local browser. For an error and retry check, pause only your
own disposable database fixture, reload, resume it and choose **Retry**.
At a phone viewport, verify that rows stack and that **Back to selected run**
returns keyboard focus from the detail panel.

After stopping the app, remove only the disposable container you created with
`docker rm -f -v "$fixture"`. The repeatable seed preserves status changes
already made in the fixture. A fresh database resets the sample.

## Checks

```sh
uv run --locked ruff check .
uv run --locked python -m dashboard.contract check
uv run --locked pytest -q
npm --prefix web run lint
npm --prefix web test
npm --prefix web run build
```

Set `E2_DATABASE_URL` when running pytest to exercise migration replay,
persistent writes across connections, and read/update isolation in both
directions. The database cases skip if the variable is absent. Set it only to
a disposable synthetic database. `/openapi.json` exposes the live FastAPI
contract. Use `python -m dashboard.contract openapi` to print it locally.
After a deliberate contract change, regenerate the client file with
`python -m dashboard.contract write`, then run the drift check and TypeScript
lint. The generator checks the consumer's route, method, identity header,
success and request types. API tests cover selected error behavior separately.

## Boundaries

The `X-E2-Identity` request header selects `atlas` or `beacon`. Anyone who can
reach the fixture can select either identity. It provides no authentication
or account management. The server maps the selector to an owner and includes
that owner in every read and write. A foreign run and a nonexistent run both
return 404. The local entry point listens on IPv4 loopback and serves the
static build from the same origin.

The queue loads a small owned dataset once per identity and filters in the
browser. Status saves replace the status with a permitted value and use
last-write-wins semantics. The app uses one database connection per request
and application-layer authorization. There is no pooling, database-level
tenant policy, deploy configuration, telemetry export, or automatic migration
during startup. The composite index supports ordered owner lookups without a
performance claim. The web build uses the React 18 production browser
distributions and TypeScript declarations for the shared hook and root APIs.

## E3 delivery and browser gates

Use the [E3 runbook](delivery/README.md) for a fresh socket-only fixture, the
locked Chromium suite, Ubuntu CI replay, and the native backup and restore drill.

## Read-only orchestration view

The static application also includes `/monitor.html`, a separate local report reader exported by `aek monitor report`. It has no server endpoint, no identity selector, no write action and no provider traffic. The existing verification queue is unchanged. See [offline monitoring](../../docs/offline-monitoring.md) for exact distinctions and a monitor-only build.
