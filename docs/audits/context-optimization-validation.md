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
| Context7 API and native MCP | API key unavailable. A live public lookup needs a reviewed request and process-local credential. A native MCP run also needs an independently approved host configuration. | Same prerequisite. The standard MCP package additionally needs native Node 20.18.1 or newer. |
| Repomix runtime | Available Node meets the minimum. The isolated installation was pending approval during validation. | Native Node 22 or newer and approved isolated installation required. |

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
| Context Mode and Repomix comparison | Context Mode source and policy review plus native AEK measurements were feasible. Repomix's file scope and output contract were compared through source review. Repomix packing was not executed. |

In the log fixture, A's serialized summary estimates 136 tokens. B's five evidence items and orientation used 3,976 bytes and an estimated 995 tokens. The raw log is approximately 4,416 tokens by the same byte heuristic before framing. B's extra metadata preserves provenance and allows checked expansion. The first B lookup missed the offset cache and the second hit with identical evidence. One final Ubuntu fixture measured 51.9 ms cold and 18.0 ms warm. Timings are one sample and include local file validation. The cache avoids recomputing offsets but still reads the original file to verify the hash. There were zero external lookups. Provider-reported tokens, actual host context consumption, remote indexing resource use and CPU/RSS for the optional runtimes were unmeasured.

## Security and storage results

- Approval binds the exact Context7 endpoint, parameters, canonical source, installed version, project scope and request ID. An incorrect digest, unavailable credential or private source type cannot send a request. A used request ID cannot dispatch again. The CLI uses `fast=true`, disallows redirects, limits response size and sanitizes failures.
- Local docs, protected files, links and Git ignore rules are checked before selection or export. The Serena structured result is evidence. A declared backend incompatible with the requested intent cannot fall through to Notion.
- Evidence content is treated as untrusted. Context7 rules are discarded, document and code content remains data, and no logs, source files, packages or workspace state are uploaded.
- Source expansion revalidates checkout policy, Git identity and exact bytes. The cache keeps local log offsets keyed by artifact hash, query and scope. Research, Notion and memory excerpts are not copied into cache. Receipts keep hashes and local expansion metadata and provide an explicit purge path.
- Existing Notion tests cover registration, authorization and retrieval scope using fixtures. The Phase 7 test did not open a live Notion workspace.
- The local budget applies to orientation and selected evidence. The wrapper and host can add overhead. Metrics distinguish a known Context7 HTTP request count from a logical Notion retrieval whose underlying HTTP count is unavailable.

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
