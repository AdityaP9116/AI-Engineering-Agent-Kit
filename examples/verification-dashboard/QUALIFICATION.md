# E2 qualification and handoff

Branch `aek-v2/web-reference-e2`. E2 adds only this example directory. The
frozen E1 experiment and base AEK dependencies stayed at their original
revisions. See the [runbook](README.md) for the synthetic user journey and
[pinned source review](guidance/README.md) for the three guidance bundles.

| Entry point | Result |
| --- | --- |
| `npm --prefix web ci`, `npm --prefix web run lint`, `npm --prefix web test`, `npm --prefix web run build` | Passed with Node 22.23.5 and a disposable cache populated from existing package artifacts. Both web tests passed. The static build uses the React 18 production distributions and TypeScript. The Vite trial stopped at its unavailable platform-native Rollup package. |
| `uv lock --check --offline --python 3.12` and `ruff check --no-cache .` | Passed. The Python lock resolved 26 packages in the staged sibling scratch project, whose manifest matches byte for byte. The example also has a fresh npm lockfile. |
| `python -m dashboard.contract check` and `python -m dashboard.contract openapi` | Passed using the staged Python 3.12 environment. FastAPI OpenAPI generation matched the TypeScript consumer file exactly. |
| `pytest -q -p no:cacheprovider` with no database URL | Six passed and three database cases skipped in the sandbox. The ordinary TestClient run stalled because the async event loop's socketpair was unavailable. A scratch pipe-backed wakeup loop let the unchanged tests execute in-process. The same harness fetched the built shell and nine linked assets through FastAPI. |
| PostgreSQL 16.15 standalone backend | `postgres --single -j -D <owned-data-dir> postgres` ran the versioned migration SQL and seed twice in the owned scratch database. It verified the owner index, 8 Atlas and 2 Beacon rows, foreign reads and writes returning no rows in both directions, rejection of an invalid status, and an allowed write visible in a second standalone invocation. This checks real PostgreSQL SQL and disk persistence. |
| AEK skill lifecycle | All three bundles passed `skills inspect` and `skills evaluate`, with six of six deterministic cases and zero findings. All were absent before opt-in. Applying an unapproved digest failed. Explicitly approved fixture installs wrote matching `SKILL.md` and `LICENSE` bytes, and the approved disable previews removed them. Disposable Codex CLI 0.171.0 stdio discovery reported zero, three enabled, then zero entries. No model behavior was tested. |
| Focused AEK suite | 55 passed with the sandbox-sensitive registry case excluded. The unfiltered run had 55 passes and one failure, `test_git_metadata_and_registry`, which rejected the AEK home as inside a Git checkout. E1 records the same failure on its unmodified baseline. |

## Socket and browser evidence

The sandbox's `docker info --format '{{.ServerVersion}}'` failed with WSL
vsock `socket failed 1`. The portable fixture initialized after loading
the staged libpq. `pg_ctl start` with a dedicated Unix socket path failed
at bind with `Operation not permitted`. With the staged Python packages,
`python -m dashboard.setup_db migrate` reached psycopg, which hit the same
OS denial on the connection. `python -m dashboard --port 8000` reached
Uvicorn startup but failed to bind IPv4 loopback. These limits prevented
a native browser and the database-backed API assertions inside this sandbox.

The separately staged host's `api-browser.log`, `pg.log`, and
`pg-browser.log` recorded portable PostgreSQL startup and shutdown and
successful live queue GET and status PATCH requests through Uvicorn. I
matched that fixture's Python and SQL files, initial web source and built
assets, and Python lock against this checkout. Independent QA reported nine
passing PostgreSQL-backed API tests, including both ownership directions.
Chromium measured 327 px of document width at a 320 px viewport and located
the overflow at the identity picker. Its 1440 px capture had no overflow.
The phone masthead now stacks the picker and its visible label. The browser
measurement predates that CSS adjustment. This branch has no screenshots.

## Next action

Independently run the README journey at desktop and phone widths with a
dedicated PostgreSQL fixture and native browser. Confirm the phone masthead
at 320 px, then capture desktop and phone screenshots and loading, retry,
and keyboard focus evidence. Delivery and browser automation packaging
remain separate work.

## Native rerun on the final source

The locked application was rebuilt from a separate clean copy of the E2
files. With an owned PostgreSQL 16.15 fixture, all nine API tests ran and
passed, including migration replay, isolation, and persisted status. OpenAPI
drift, Ruff, TypeScript, both web tests, and the production web build passed.

Chromium rechecked the revised masthead at 320, 375, and 1440 CSS pixels.
Document width matched viewport width in all cases, and the test identity
control remained 44 px high. At each width, the live queue supported filtering,
saving a status, reloading to verify persistence, and switching to the other
fixture identity without seeing the first identity's rows. No page errors or
failed HTTP responses occurred. Screenshots were captured outside the checkout.
Automated loading/retry and explicit keyboard checks are E3 work. These local
fixture identities are not production authentication.
