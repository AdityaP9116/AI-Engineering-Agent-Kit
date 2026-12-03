# E3 qualification and handoff

The isolated `aek-v2/web-delivery-e3` branch starts at E2 commit
`438b5ef`. The [E2 qualification](../QUALIFICATION.md#native-rerun-on-the-final-source)
records its separate live pass at 320, 375 and 1440 pixels.

## Native WSL replay (2026-12-03)

| Gate | Result |
| --- | --- |
| Clean locked setup | Fresh Python environment via `uv sync --locked`; `npm ci` for web and browser. Chromium revision 1255 was already staged locally. |
| Web and API contract | TypeScript lint, two web unit tests, production build and generated FastAPI OpenAPI drift check passed. |
| PostgreSQL-backed API | All nine tests passed against a fresh PostgreSQL 16.15 cluster. |
| Playwright | All four live Chromium cases passed: keyboard and layout at 320 and 1440 px, filters and persisted updates, isolation of demo identities, and recovery after a simulated queue error. |
| Recovery drill | A demo status survived an app restart, `pg_dump`, and a transactional `pg_restore` to a fresh cluster. The restored migration checksum matched and the app returned the recovered status. Both clusters and their temporary fixture were shut down and removed. |
| Static checks | Ruff and Node syntax checks passed. Workflow YAML, path filters, read-only permission, action pin syntax and shell steps were checked locally. |

The native replay used Node 22.23.5, uv 0.13.6 and Python 3.12.3.
E3 does not modify the E2 application source, web dependencies, Python lock,
or migration. The recovery check is not a schema-downgrade test.

## Remaining environment checks

The Docker engine was not running on the pilot laptop and was not started.
The Ubuntu container lane and GitHub-hosted execution are not qualified.
Nothing was pushed, released or deployed. Native Windows is not supported
by this Unix-socket launcher.
