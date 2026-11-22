# Context optimization validation

## Scope

The Phase 7 branch `context-optimization` starts at `e2b20661b6298fc7f97f626cda698e505bdb0603`, the merged scientific research milestone. The audit applies to the implementation in this pull request. Checks ran on Windows with Python 3.14.7 and on Ubuntu under WSL2 with Python 3.12.3. The baseline passed 155 Windows tests and 157 Ubuntu tests.

AEK's intelligence router still owns native search, Graphify, Serena and registered Notion decisions. The context CLI coordinates those operations. The selection module shares budgets and provenance, the artifact module handles local logs and packages, and the documentation module handles local versions and exact public request approval. Project state, history and research reuse the corresponding local stores. The validation used synthetic artifacts and disposable checkouts. It made no model calls or remote project changes.

## Reviewed upstream contracts

| Tool | Reviewed pin and license | Decision and validation |
|---|---|---|
| Context Mode | 2.2.1 at `99c5f38b622c918a9a2abfe8a263a2737623e21b`, Elastic License 2.0 | Keep AEK's native failure selector and original-line expansion. Source review confirms file, text and URL indexing via `ctx_index`, local SQLite FTS5 search with session and worktree scopes, and separate execution and host hooks. The plugin documents zero telemetry and explicit network routes including URL indexing. Its host execution runs with the user's permissions. The hosted Gateway is a separate service. [Pinned README](https://github.com/mksglu/context-mode/blob/99c5f38b622c918a9a2abfe8a263a2737623e21b/README.md), [license](https://github.com/mksglu/context-mode/blob/99c5f38b622c918a9a2abfe8a263a2737623e21b/LICENSE). |
| Context7 | `@upstash/context7-mcp` 4.7.3, MIT. npm integrity `sha512-pQqHHZPSx0vZOCluRkQuTHIiR7WnoMToyAUEG3xjvb/0VFMztUglJ6Xjfitw37ZoEEckpS48gv139C6dXik/1w==` | AEK calls the documented JSON endpoint for an explicitly selected public library ID and exact version. The API can return a fallback version. Preview, dispatch and parsing were fixture-tested. Upstream MCP resolves IDs with `resolve-library-id` and queries with `query-docs`. Both local MCP and hosted MCP reach the hosted documentation service. The reviewed Free plan includes 1,000 authenticated API calls per month. The API guide describes lower anonymous MCP limits without a fixed allowance. Quota and billing depend on the account. [Reviewed plans](https://context7.com/docs/plans-pricing). The service documents 30-day API logs and benchmark use of some MCP queries. [MCP release metadata](https://registry.npmjs.org/@upstash%2fcontext7-mcp/4.7.3), [API parameters and quotas](https://context7.com/docs/api-guide), [data handling](https://context7.com/docs/security/data-privacy). |
| Repomix | 1.19.0 at `20cc7837e9a72e646c7dbfeeb20dbf7b6f5ea12d`, MIT | Source review covered explicit include and ignore globs, Git ignore rules, token estimation, XML/Markdown/JSON/plain output, Secretlint, Tree-sitter compression, symlink confinement in MCP sandbox mode and optional remote cloning. Native AEK packaging already provides bounded exact files, file hashes and Git state, with an option to send an even smaller local diff to the caller. Keep Repomix outside the AEK runtime. [Pinned README](https://github.com/yamadashy/repomix/blob/20cc7837e9a72e646c7dbfeeb20dbf7b6f5ea12d/README.md), [license](https://github.com/yamadashy/repomix/blob/20cc7837e9a72e646c7dbfeeb20dbf7b6f5ea12d/LICENSE). |

## Automated and native verification

| Check | Windows | Ubuntu under WSL2 |
|---|---|---|
| Locked pytest | 176 passed, 5 skipped | 179 passed, 2 skipped |
| Ruff | Passed | Passed |
| AEK evaluation scenarios | 6 passed | 6 passed |
| Offline wheel and source build | Passed | Passed |
| Strict OpenSpec | 2.1.1, wrapper and native validation passed | Native Node and OpenSpec unavailable |
| Native AEK skill discovery | Codex 0.169.0-alpha.11.1 found the canonical skill, zero parse errors | Codex 0.171.0 found the canonical skill, zero parse errors |
| Claude Code | Generated provider fixture passed. Native launcher and authentication unavailable. | Generated provider fixture passed. Native launcher and authentication unavailable. |
| Context Mode runtime | Blocked. Available Node is 24.11.0. The pin requires 24.15.0 or newer. A separate isolated setup needs approval. | Blocked. Requires native Node 24.15.0 or newer and an approved disposable host setup. |
| Context7 API and native MCP | The REST request, approval and response handling passed locally with fixtures. The live service requires a reviewed public lookup and process-local credential. Native MCP also needs an approved host configuration. | The same fixtures passed. A live MCP run additionally needs native Node 20.18.1 or newer. |
| Repomix runtime | Approved disposable Repomix 1.19.0 comparison completed with Node 24.11.0. See the results below. | Native Node 22 or newer and approved isolated installation required. |

The Codex test called `skills/list` in two disposable configurations. Both reported the exact canonical skill bytes with SHA-256 `171fff6977334062b3c0b9262f0d7d8f1288bca2b42af326534cbd46091f6b94`. The app server logged a temporary PATH helper warning on both hosts and still completed discovery. No model-driven activation was tested.

The existing optional Graphify regression passed on Windows. A separate local context CLI lookup used its current index and recovered `calls`, `contains` and import relationships with zero external operations. The optional Windows Serena MCP regression timed out waiting for initialization. Its local startup log showed that the Python language server failed its initialize request. The isolated Ubuntu Codex host connected and returned a definition and caller through Serena's read-only tools. The unified CLI retained both Serena and native-source provenance for the returned kernel and wrapper locations. The structured fixture exercises the same path without a native runtime.

The standard suites skipped the two opt-in Graphify and Serena tests. Windows also skipped three symlink tests because that process could not create links. Ubuntu exercised all three symlink cases. Ubuntu uv 0.13.6 emitted a build-tool version warning and produced both artifacts. The cross-platform GitHub Actions matrix still targets Python 3.11–3.13.

## Comparative evidence

Baseline A is the existing AEK retrieval command. B is the unified context layer. Scenarios C–E need the corresponding upstream runtime or credential and are reported separately.

| Scenario | Comparison and result |
|---|---|
| Source and callers | Native lookup recovered the scoped definition and caller. A separate identical four-result search for `estimated_tokens` returned lines 125, 166, 178 and 193 through both CLIs. The original intelligence record array estimated 176 tokens and the unified selection with orientation estimated 916. Unified retrieval keeps the map separate from the first focused excerpt and suppresses repeated unchanged excerpts in a receipt. |
| Architecture and symbol evidence | A Graphify inspection failure produces a native fallback and reason on the first request. A repeated tracked lookup skipped the failed inspection. A Serena response fixture paired a reported location with the independently read native line, emitting one excerpt with both provenance links. |
| Large compiler output and test failure | The identical 17,662-byte synthetic log contained 500 distracting warning lines and five required evidence lines. With five excerpts, A retained **0/5** required lines and B retained **5/5**. B preserved the fatal location, exact failed test, expected and observed values, numerical value and units with the workload condition, and exit status. The original hash and line anchors remain available. |
| Documentation | B read the installed AEK 0.3.0 distribution in a live local lookup and recovered a matching entry from the installation guide, marked operator-reported for the local document's version. The offline fixture labeled a 1.0.0 guide mismatched against installed 2.0.0. The approved Context7 response fixture served 2.1.0 for 2.0.0 and was labeled mismatch. A version-pinned canonical URL fixture was labeled exact. Context7 authentication, the wire response and live service retrieval remain unverified. |
| Scientific and historical retrieval | The existing scientific phase still shows its original finding after the source is removed. Focused selection excludes the stale claim and passage, and reports the missing document. A deleted memory observation could no longer be selected within an existing receipt. |
| Cross-environment handoff | The explicit native package returned the requested source file with SHA-256 and Git status, and the diff fixture returned the exact changed implementation. Git-ignored files, private file names, link traversal and out-of-budget packages were rejected. |
| Context Mode and Repomix comparison | Context Mode remains a source and policy review. The approved Windows Repomix run selected the same two files as AEK, removed a trailing newline from each, and retained the synthetic credential-like sample in its broader run. See the separate results below. |

In the log fixture, A's serialized summary estimates 136 tokens. B's five evidence items and orientation used 3,976 bytes and an estimated 995 tokens. The raw log is approximately 4,416 tokens by the same byte heuristic before framing. B's extra metadata preserves provenance and allows checked expansion. The first B lookup missed the offset cache and the second hit with identical evidence. One final Ubuntu fixture measured 51.9 ms cold and 18.0 ms warm. Timings are one sample and include local file validation. The cache avoids recomputing offsets but still reads the original file to verify the hash. There were zero external lookups. Provider-reported tokens, actual host context consumption, remote indexing resource use and CPU/RSS for the optional runtimes were unmeasured.

## Approved Windows Repomix comparison

The follow-up used AEK commit `07a90ee9646afa2937e941576272f305ac040e1d`, Node 24.11.0 and npm 11.8.0. The isolated npm install used `--save-exact --ignore-scripts --no-audit --no-fund`. The lockfile verified Repomix 1.19.0 against the registry integrity `sha512-MzzbJjbZ4OmcBDzMFNM41FxtMxQANsEcjnOpJB9X4fYJZVxuU70t3v8rRXwOqSTj9629ZOQqi9k7zEsBCPElSA==`. Both packers ran locally on a synthetic Git checkout. The test ran zero model calls and used no remote clone or sharing operation. [Pinned npm metadata](https://registry.npmjs.org/repomix/1.19.0).

For the exact-path run, both tools selected `src/driver.py` and `src/kernel.py`. AEK returned all 108 source bytes and the corresponding SHA-256 hashes. Repomix returned 106 source bytes. Both excerpts matched after restoring one final LF per file.

| File | Original and AEK SHA-256 | Repomix excerpt SHA-256 |
|---|---|---|
| `src/driver.py` | `0ead9c765433b4d348d08c6187211b9c9bec0700a09c9f42a846e712a5adc421` | `8845f508f6987ecc5bab6d892a3e60441489824da2c22e32c121b1c3357e8f6e` |
| `src/kernel.py` | `833556db828032d49efc4c58a380411c53465c917da89bf613a607a10cee2ba6` | `f8a2170255279b00fcffb4e6ec1dae50abb342c8b01b552378293e8c82af1bd0` |

The complete JSON artifacts were 921 bytes for AEK and 1,824 bytes for Repomix with their respective default report metadata. AEK estimated 100 tokens for its selected files. These figures describe one tiny fixture and two different output formats.

For the broader Repomix run, `--include "src/**/*.py" --ignore "src/extra.py"` omitted the Git-ignored file, the explicitly ignored file and the target of a Windows directory junction. The CLI ran its default scanner and retained the synthetic AWS access-key-shaped marker. A follow-up also retained a dummy PEM block. Direct calls to the installed scanner reported zero findings on both samples with Secretlint 13.1.0. AEK rejected an explicit request for the credential-like file, the Git-ignored file and the junction path. The Windows process could create a directory junction in the disposable test environment. File symlink creation remained unavailable.

Reproduce the exact-path comparison in a disposable Git checkout with two UTF-8, LF-terminated Python files. Use an empty Repomix configuration and leave its scanner enabled.

```console
aek context package src/driver.py src/kernel.py --why "Compare two synthetic source files"
node <isolated-install>/node_modules/repomix/bin/repomix.cjs <fixture-root> --config <fixture-config> --include "src/driver.py,src/kernel.py" --style json --no-git-sort-by-changes --output <local-output>
```

Hash the original files and the decoded file contents in each JSON result. Repomix remains an optional tool for staged, already approved files. AEK's native package remains the default for byte-for-byte evidence and file-scope enforcement.

## Security and storage results

- Approval binds the exact Context7 endpoint, parameters, canonical source, installed version, project scope and request ID. An incorrect digest, unavailable credential or private source type cannot send a request. A used request ID cannot dispatch again. The CLI uses `fast=true`, disallows redirects, limits response size and sanitizes failures.
- Local docs, protected files, links and Git ignore rules are checked before selection or export. The Serena structured result is evidence. A declared backend incompatible with the requested intent cannot fall through to Notion.
- Evidence content is treated as untrusted. Context7 rules are discarded, document and code content remains data, and no logs, source files, packages or workspace state are uploaded.
- Source expansion revalidates checkout policy, Git identity and exact bytes. The cache keeps local log offsets keyed by artifact hash, query and scope. Research, Notion and memory excerpts are not copied into cache. Receipts keep hashes and local expansion metadata and provide an explicit purge path.
- Existing Notion tests cover registration, authorization and retrieval scope using fixtures. The Phase 7 test did not open a live Notion workspace.
- The local budget applies to orientation and selected evidence. The wrapper and host can add overhead. Metrics distinguish a known Context7 HTTP request count from a logical Notion retrieval whose underlying HTTP count is unavailable.

## Final hardening for PR #9

The pre-fix reproduction used `465944962b65fdb8dc67f3aa582e3f2e9f9aa5ae` and failed seven targeted cases. An expansion returned successfully after the 64-operation ceiling both when every line had already been returned and when the budget was exhausted. Focused scientific context returned source entries with metadata mismatches, corrections or publication notices, and returned entries and excerpts from a source whose access was later restricted. Retracted evidence was already excluded from focused context, while explicit research search lacked a shared historical annotation on its source and passage records.

Retrieval and expansion now enforce one operation ceiling. Successful empty responses use an operation and spend zero evidence tokens. A concurrent retrieval must match its original receipt state before dispatch or commit. A reserved external read holds its receipt until completion. Context7 registers the one-use request ID and reserves the receipt in one database transaction. Notion reserves immediately before a scoped read. Tests race two expansions at operation 63, approve one mocked Context7 call while another operation competes for the same receipt, and verify that an expansion taking place before dispatch cannot spend an older approval against a changed budget.

Phase 6's `EvidenceReview` applies its existing `CITABLE_STATES`, source access and version checks to source entries and corpus passages as well as findings. Focused context excludes historical-only results before applying its candidate budget. Explicit research search, show and evidence commands retain historical records and report applicable limitations. Fixtures cover mismatched, retracted, corrected, notice and newly restricted sources. The same fixtures verify that a valid candidate can fill a request limited to one result after older evidence becomes historical.

The hardening suite passed 187 tests with five skipped on Windows and 190 tests with two skipped on Ubuntu under WSL2. Ruff, all six AEK evaluations, the wheel and source distribution builds, and strict OpenSpec 2.1.1 validation passed. The standard suites retained the earlier symlink and opt-in live-test skips.

The native Codex discovery, live Graphify and Ubuntu Serena results, Windows Serena language-server initialization failure and Windows Repomix comparison above are from the earlier native runs. Context7 remains fixture-tested. The reviewed Context Mode runtime remains unavailable for live validation in the tested environments. Native AEK remains the default for source packaging.

## Reproduction

```console
uv run --locked --offline ruff check
uv run --locked --offline pytest -q -ra
uv run --locked --offline pytest -q -s tests/test_context_optimization.py
uv run --locked --offline aek eval run
uv build --offline
aek openspec check context-optimization
openspec validate context-optimization --strict
```

Use [the CLI guide](../context-optimization.md) for verified retrieval, expansion, documentation preview and package commands. Optional integration checks have separate prerequisites. The normal test suite requires no external credentials, Node runtime, native plugin authentication or network access.
