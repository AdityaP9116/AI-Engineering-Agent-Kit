# Codebase intelligence validation

## Scope and environment

The `codebase-intelligence` change starts at `3d57b9a152effde050348ec88090a751d84a3efd`, the merge of Notion Knowledge System V2 in PR #1. The tested implementation is in `97befb56302b14bbb202020c94edf289b050b5a4`. The local baseline yielded 52 passes and one Windows symlink skip. This phase exercised disposable synthetic repositories on Windows 11 (build 26200) and Ubuntu under WSL. The locked Windows environment used CPython 3.14.7, the Windows benchmark used CPython 3.11.9, and Ubuntu used CPython 3.12.3.

AEK executes Git-scoped source retrieval and Graphify's pinned AST extraction. It traverses the resulting private graph to retrieve relationship evidence. It renders Serena host configuration and checks returned references against the worktree scope. Decision retrieval reuses local knowledge and the existing approval-gated Notion V2 read path.

## Verification results

| Check | Windows | Ubuntu under WSL |
|---|---|---|
| `uv run --locked ruff check` | Passed | Passed |
| `uv run --locked pytest -q -ra` | 69 passed, 3 skipped | 70 passed, 2 skipped |
| `uv run --locked aek eval run` | 6 passed | 6 passed |
| `uv build` | Wheel and source distribution built | Wheel and source distribution built |
| Live Graphify and Serena contract tests | 2 passed | External integrations were left disabled |
| Native Codex skill discovery | 15 enabled AEK skills, including codebase intelligence, with zero parse errors | Outside this run |
| Native Claude Code skill discovery | Generated adapter verified by fixture. Claude Code was unavailable on PATH. | Outside this run |

Two standard-suite skips are the opt-in upstream tests. Windows also skipped an existing symlink test because that process could not create a symlink. Ubuntu exercised the symlink test. Ubuntu's uv 0.13.6 emitted a build-tool version warning and produced both artifacts.

- The deterministic suite covers intent selection, disabled and unavailable tools, native fallback, relation direction and confidence, stale graph imports, source hashes and lines, dirty edits and branch changes, bounded retrieval, malformed responses, timeouts, Git ignore handling, scoped Serena normalization, generated skills, and install conflicts. Synthetic inputs cover credential isolation and untrusted repository text. Existing Notion V2 tests ran on both platforms.
- Live Graphify 0.9.114 from upstream commit `b582ad401aaef4378935ec6620e3b165ae8e03c1` extracted the synthetic Python repository, produced scoped JSON, reused its private receipt on the second index request, and recovered a caller through reverse traversal.
- Live Serena 2.1.0 started through a temporary stdio test client using the generated Codex entry. It advertised four symbolic reads. The opt-in test exercised `find_symbol`. The benchmark also exercised `find_referencing_symbols`. AEK recovered the expected source paths from both tool results. Implementation and symbol overview were checked for advertised availability and covered at the adapter level.
- The Windows Codex app server (`0.169.0-alpha.11.1`) listed enabled project skills through its local `skills/list` method after a fresh AEK install in a temporary Git repository. The test used a temporary Codex configuration and performed no model inference. Claude configuration and skill generation were checked with fixtures. Live skill selection during model execution remains outside these results.
- Notion permission gating and project scoping were exercised with local fixtures. No authenticated Notion call, model request, hosted graph processing, or remote repository content upload occurred during validation. The approved Notion integration remains covered by the preceding [Notion V2 audit](notion-v2-live-validation.md).

Live runs exposed a Windows user-profile dependency in the Graphify launcher and an upstream Git-ignore check on its working directory. The adapter forwards the required OS metadata and stages source outside the worktree. Serena required a `prompt` field in its custom context. AEK now generates `prompt: null`. The CLI regression test also exercises private graph-directory creation and verifies that indexing returns a count under `indexed_files`.

## Comparative benchmark

The [benchmark fixture](../../examples/codebase_intelligence_benchmark.py) uses four Python modules and six questions covering definitions, callers, dependent modules, a multi-module implementation path, change impact, and architectural context. Expected paths are specified in the fixture. The counts below treat the same extra file in two questions as two extra references. Coverage is the mean per-question recall. Latency is the median of six end-to-end question timings.

| Retrieval method | Expected coverage | Missing paths | Extra paths | Median latency | Calls | Retrieved bytes | Estimated context tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native | 65.3% | 6 | 4 | 340 ms | 6 | 2,616 | 623 |
| Native + Serena | 65.3% | 6 | 4 | 675 ms | 16 | 4,346 | 1,031 |
| Native + Graphify | 100% | 0 | 10 | 1,458 ms | 12 | 19,702 | 4,627 |
| Unified AEK | 100% | 0 | 4 | 1,100 ms | 10 | 10,670 | 2,503 |

Graphify took **2,838 ms** to build and **805 ms** to check and reuse the existing index. Serena took **2,688 ms** for the initialize and tool-discovery round trips. The per-question call counts exclude those setup calls. They include AEK lookups, host calls, and host-response normalization.

Native search found the expected definition and caller files, with additional lexical matches. Serena resolved both precisely when used by the unified router. Graphify reached the tested transitive modules and found the complete implementation path. Four extra paths in the unified result came from graph traversals beyond the fixture's expected sets. The benchmark runs methods in a fixed order and shares an initialized Serena process, so timings can reflect cache warming. The fixture establishes behavior on a small known graph. Provider token usage and engineering outcomes were outside the measurement.

## Reproduce and troubleshoot

```sh
uv sync --locked --extra dev
uv run --locked ruff check
uv run --locked pytest -q -ra
uv run --locked aek eval run
uv build
uv run --locked python examples/codebase_intelligence_benchmark.py
uv run --locked python examples/codebase_intelligence_benchmark.py --live
```

Once both optional tools are installed, set `AEK_LIVE_GRAPHIFY=1` and `AEK_LIVE_SERENA=1` and run `uv run --locked pytest -q tests/test_intelligence_live.py`. The live benchmark records all 24 cases. The offline benchmark measured 12 cases with native evidence, including unified fallback, and reported 12 optional comparisons unavailable. See the [setup and troubleshooting guide](../codebase-intelligence.md).

The initial run used a dedicated Serena test client. The hardening review below adds verification through the installed Codex app server. The upstream tools are optional and the regular CI run uses deterministic fixtures.

## PR #4 final hardening

The hardening pass started from `62699bf3560bcdb7786af700e2ddf8a66a818ff2`. It preserves the benchmark measurements above.

### Retrieval failures and recovery

| Reproduction | Observed after the fix |
|---|---|
| A ready graph exceeds the configured corpus cap during freshness checking | Both `route` and `query` report the Graphify limit and advise narrowing `intelligence.include`. The query returns bounded native evidence. Explicit index, index preview, and refresh return exit status 2 and the scope diagnostic. |
| Reading a private graph path raises a simulated access error | Routing reports the Graphify inspection failure and returns native evidence. Explicit index and refresh return exit status 2 with permissions guidance. The injected private path is absent from output. |
| A previous attempt lists `--prior graphify` | Automatic routing skips Graphify before accessing its index. An explicit `--backend graphify` can check it again. |
| Both graph inspection and native retrieval exceed the repository file limit | The CLI attempts native retrieval once and returns its failure with exit status 2. |
| Serena discovery raises a simulated access error | The query reports the preflight failure and returns native evidence. |
| An authorized Notion request encounters a simulated registration or remote read failure | The query reports which step failed and returns the local knowledge result. Each request runs the readiness check and the local knowledge lookup at most once. |

### Live integration

- **Windows upstream fixtures passed.** Both opt-in tests ran with the existing Graphify 0.9.114 and Serena 2.1.0 installations and disposable repositories.
- **Windows native Codex passed.** Codex app server `0.169.0-alpha.11.1` used a temporary `CODEX_HOME`, a trusted synthetic Git repository, and the AEK-generated Serena command, arguments, environment and read-only context. `skills/list` reported 15 enabled AEK skills with zero parse errors. After `thread/start`, `mcpServerStatus/list` showed all four expected reads and zero write tools. The test sent AEK's generated argument objects through `mcpServer/tool/call`. AEK normalized the `find_symbol` response to `kernel.py` and the `find_referencing_symbols` response to `wrapper.py`. A restricted runner initially returned Windows access-denied status when spawning Serena. Running the isolated fixture with permission to launch that executable resolved it. The test used no model inference and made no changes to global configuration.
- **Ubuntu live tools are blocked by missing dependencies.** In Ubuntu 24.04.4 LTS under WSL, neither `graphify` nor `serena` was on PATH and the installed `uv tool list` was empty. Repeating the live checks requires an approved Linux installation of the pinned Graphify and Serena releases and a working Serena Python language server. Ubuntu's deterministic checks ran using the existing environment.
- Native Claude Code discovery, live non-Python language servers and authenticated Notion retrieval remain outside this run. Notion failure cases used injected errors and accessed no remote pages.

### Final checks

| Command | Windows, CPython 3.14.7 | Ubuntu under WSL, CPython 3.12.3 |
|---|---|---|
| `uv run --locked --offline --no-sync ruff check` | Passed | Passed |
| `uv run --locked --offline --no-sync pytest -q -ra` | 77 passed, 3 skipped | 78 passed, 2 skipped |
| `uv run --locked --offline --no-sync aek eval run` | 6 passed | 6 passed |
| `uv build --offline` | Wheel and source distribution built | Wheel and source distribution built |
| `openspec validate codebase-intelligence --strict` | Passed with OpenSpec 2.1.1. The AEK wrapper verified the approved fingerprint. | Checked once on Windows |
| Both optional tests enabled in `tests/test_intelligence_live.py` | 2 passed | Blocked by missing Linux tools |

Windows skipped the existing symlink test in the restricted process. Both standard runs skipped the two opt-in tests. The Ubuntu packaging command emitted the same uv version warning as the initial run and completed successfully.
