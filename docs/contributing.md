# Contributing and verification

```sh
uv sync --locked --extra dev
uv run --locked ruff check
uv run --locked pytest -ra
uv run --locked aek eval run
uv run --locked aek eval run --suite all --level 2
uv build
```

Tests use temporary project directories and simulated Notion responses. Keep Hypothesis examples bounded and reproducible. New benchmark cases need an independent oracle, explicit reviewed arms and a documented failure mode. [Evaluation contribution and replay](comprehensive-evaluations.md). Adding a new integration requires normal-path coverage and a failure test for insufficient authorization or interruption. Adapter changes should preserve existing files and remain reproducible from packaged templates.

Review changes for secret exposure, undeclared external calls, path escapes and evidence gates. Keep machine-level authentication and private project records outside tracked files. The local test runner needs no provider credentials. See the [compatibility report](compatibility.md) for checks that require native clients.

To change a skill, edit its canonical definition in `src/aek/assets/skills/`. Publish installers from the updated package. Existing projects can preview differences using `aek install --dry-run` or inspect an individual generated file with `aek install --show-file PATH`. Changes to user-owned files need manual review and integration.
