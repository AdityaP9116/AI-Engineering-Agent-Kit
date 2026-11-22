# Session memory validation

Phase 5 began from merged main `c273b1e896388ab117d1df5d786e9062a0b2d542` on `session-memory`. The unchanged baseline passed 116 Windows tests and 118 Ubuntu tests, with four and two skips respectively. The roadmap calls for one optional episodic adapter and selective promotion through existing validated storage. [Issue #3](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/issues/3)

## Upstream contracts and adoption

| Candidate | Verified source and decision |
|---|---|
| Claude-Mem | Stable v16.0.3, commit `4a04765b17c46d36d6ecdd91b41f1adffffa2a81`, Apache-2.0 core license. Adopt a reviewed import path for selected host MCP results. Defer managed native capture, worker startup, and upstream writes. |
| Basic Memory | Stable v1.0.0, commit `c9bd187b83baba549d5cd16bacc180f8023d51c8`, AGPL-3.0-or-later package declaration. Defer adoption. Its human-editable Markdown graph, relations, project configuration and MCP search overlap AEK knowledge and handoffs. Local semantic retrieval could be measured separately if keyword recall falls short. Notion remains the approved durable layer. |

The Claude-Mem pin includes a Codex plugin manifest and a separate opt-in hook configuration with POSIX and Windows launch paths. The bundled Codex hook manifest does not register capture events. Claude Code's package registers broader session, prompt and tool hooks, including a setup event. The exact hook names and payload mechanisms differ by host. The reviewed package declares Node `^20.19.0 || >=22.12.0` and Bun `>=1.1.31`. Its standard installer and repair flow can install dependencies and add a launcher to user PATH. [Codex manifest](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/.codex-plugin/plugin.json), [Codex hooks](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/plugin/hooks/codex-hooks.json), [Claude Code hooks](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/plugin/hooks/hooks.json), [Pinned installation contract](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/docs/public/installation.mdx)

Claude-Mem accepts worker events for session initialization, observations, summaries and closure. It can build context on session start and condense observations and summaries through an observer. The worker uses SQLite for sessions, prompts, observations and summaries. Its Chroma sync is optional and disabling it permits SQLite-only search. The documented MCP workflow is compact search, surrounding timeline, then targeted observation expansion. AEK reviewed the interfaces without opening upstream data files or calling the worker. [MCP tools](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/src/server/mcp/recall-mcp-server.ts), [Worker storage source](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/src/services/worker/DatabaseManager.ts)

The worker normally starts on demand, listens on loopback and keeps its database, logs, PID, spool and index state below a configurable data directory. Remote delivery is separately configured and may require TLS and an ingest token. The pin includes export/import, session deletion and vector cleanup code, plus separate backups and optional cloud synchronization. The default search recency window governs ranking. It gives no storage retention guarantee. No live deletion check verified coverage of backups, transcript replay, cloud data or derived copies. [Worker configuration](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/docs/public/configuration.mdx), [Data routes](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/src/services/worker/http/routes/DataRoutes.ts), [Backup routes](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/src/services/worker/http/routes/BackupRoutes.ts)

Observer configuration supports Claude, Codex, Gemini, OpenRouter and OpenAI-compatible endpoints. The Codex provider uses the native app server and file-backed subscription authentication. Claude uses its own agent authentication. These observers can consume quota independently of the main engineering session. A hosted API backend can incur separate charges. An OpenAI-compatible local endpoint can keep inference on a chosen local server. Chroma indexing has its own runtime and model footprint, separate from the observer. Native provider effort, model costs, worker startup time, worker RAM, and observer usage were unmeasured. AEK itself made no provider, observer or embedding calls and started no worker. [Codex observer contract](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/docs/codex-provider.md), [Provider settings](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/docs/public/configuration.mdx)

Basic Memory stores editable Markdown and builds a project-scoped SQLite search and relationship index. Its MCP server supports Codex and Claude Code transports. The documented local setup supports Windows and Linux. The v1.0.0 source declares Python ≥3.12, FastEmbed and sqlite-vec. Local semantic indexing uses model assets and can run offline after setup. Hosted embeddings and optional cloud sync create separate data-transfer boundaries. Local directories can be indexed and synchronized with note edits without adopting cloud sync. This phase reviewed the released source and docs only. [Basic Memory source](https://github.com/basicmachines-co/basic-memory/blob/c9bd187b83baba549d5cd16bacc180f8023d51c8/pyproject.toml), [Local guide](https://docs.basicmemory.com/local/user-guide), [Semantic search](https://docs.basicmemory.com/concepts/semantic-search)

## Security and scope

General upstream prompt or tool capture cannot be enabled under the Phase 5 AEK policy. The pinned configuration documents session and tool exclusions but automatic credential-pattern redaction is off by default and does not cover all metadata. Deliverable copying is another separate scope. Approving a local AEK policy enables only explicitly selected categories of AEK workflow facts for a linked active session. AEK never copies the workflow evidence body, prompt, file contents or raw tool response. Optional worker failures cannot invalidate a committed workflow.

Intake rejects unknown fields, overlong content, forbidden references, credential patterns and URL queries. Review is required for free-form summaries because classifications and redaction cannot establish that private text is safe. Git and project identity checks run before imported records are admitted. Native host ownership blocks cross-OS Store reuse. Related-project access requires both a source allowlist and an explicit focused query. Tests exercised rollback on storage exhaustion, duplicate event aggregation, freshness, contradictory history, revoked access, approval digests, deletion and summary cleanup. The Store limit counts actual serialized bytes, including Unicode. Existing Notion conflict and authorization tests remained in the full suite. There were no live Notion writes. Local deletion addresses active AEK records, with no guarantee about independent exports or backups.

## Native host evidence

| Environment | AEK behavior verified | Claude-Mem runtime |
|---|---|---|
| Windows / Codex | Native Python CLI regression, generated skill, synthetic portable export | Codex found on PATH. Bun and Claude-Mem launcher absent. Pinned plugin and hook source reviewed. |
| Ubuntu/WSL / Codex | Native Python CLI regression and generated skill | Codex found on PATH. Native Node, Bun and Claude-Mem launcher absent. Pinned plugin and POSIX hook source reviewed. |
| Windows / Claude Code | Generated adapter and provider-scoped fixtures | Claude Code launcher absent. A separately approved native install and isolated authentication are required for live agent execution. |
| Ubuntu/WSL / Claude Code | Generated adapter and real native import into a Claude-only AEK project | Claude Code launcher absent. A Linux-native install and isolated authentication are required for live agent execution. |

The cross-OS demonstration used the actual CLI and two native disposable Git checkouts. Windows exported an interrupted Codex-labeled session and one synthetic observation. Ubuntu imported only the JSON into a separately initialized Claude-only project, recovered the original provenance and summary, and opened a new Claude-labeled session. The recovered revision was `c609fedf65d00a7d05cb386056641ed631081abf`. The observation ID remained `1b069ad274986e63a91279d62ac6fab1e5bfde3c8ae87803b68a8154c3759fe7`, freshness was `current-revision`, and reimport added zero observations. These labels describe the AEK fixtures. No host model session ran.

The disposable Windows fixture recorded the pinned Claude-Mem version, commit, license and documented environments as a discovered candidate in the Phase 4 skill registry. `aek memory doctor` found that entry and reported native runtime verification as false.

A live external worker check requires separate approval to stage and review the pinned runtime in isolated profiles. A no-hook verification would use synthetic data, a disposable repo, a loopback-only worker, disabled autostart and observer requests, and confirmed worker shutdown. Observer processing requires a separately approved authentication route and budget. This pass left the worker, hooks, startup settings, and native authorization untouched.

## Comparative retrieval

The same five queries covered interrupted calibration work, an accepted schema decision, a prior failed calibration attempt, an earlier benchmark, a portable handoff and contradicted rounding history. The baseline used existing AEK context and handoff retrieval. The second pass ran the same baseline with episodic references using the same default Balanced budget. Both runs used identical data and preloaded the same Git scope. The separate privacy and cross-project tests exercised rejection paths. Run `uv run --locked pytest -q -s tests/test_session_memory.py::test_comparative_retrieval` to reproduce the comparison.

| Metric | Windows baseline | Windows + memory | Ubuntu baseline | Ubuntu + memory |
|---|---:|---:|---:|---:|
| Relevant references recovered | 2/6 | 6/6 | 2/6 | 6/6 |
| Unrelated references returned across queries | 5 | 5 | 5 | 5 |
| Median retrieval wall time | 0.057 ms | 0.209 ms | 0.049 ms | 0.190 ms |
| Median estimated selected context | 73 tokens | 155 tokens | 73 tokens | 155 tokens |
| Median Python CPU time per retrieval | 0.031 ms | 0.219 ms | 0.041 ms | 0.176 ms |
| Maximum traced Python allocation per retrieval | 9,368 bytes | 29,335 bytes | 9,435 bytes | 29,258 bytes |
| Additional logical episodic storage | 0 | 3,616 bytes | 0 | 3,586 bytes |
| Duplicate records after repeated import | — | 0 | — | 0 |

Wall time is the median of five repeats per query. CPU is the median of five batches of 100 passes through the five queries, divided by the number of queries per batch. Allocation uses `tracemalloc` on a separate pass through the same queries and excludes Git child processes, native SQLite allocations and process RSS. Storage is the serialized record total at the fixture checkpoint. The newer fixture path marks contradicted and stale history, and the independent transfer kept the observation digest intact. These are deterministic recall and overhead measurements. Engineering quality, actual token counts and productivity remain unmeasured.

## Automated verification

| Check | Windows, CPython 3.14.7 | Ubuntu/WSL, CPython 3.12.3 |
|---|---|---|
| `uv run --locked --offline --no-sync pytest -q -ra --tb=short` | 129 passed, 4 skipped | 131 passed, 2 skipped |
| `uv run --locked --offline --no-sync ruff check` | Passed | Passed |
| `uv run --locked --offline --no-sync aek eval run` | 6 scenarios passed | 6 scenarios passed |
| `uv build --offline` | Wheel and source distribution built | Wheel and source distribution built |
| `aek openspec check session-memory` and `openspec validate session-memory --strict` | Passed with OpenSpec 2.1.1 | Shared specification validated using Windows |

Both suites skipped the opt-in live Graphify and Serena cases. Windows also skipped two symlink cases because the process lacked permission to create links. Ubuntu exercised those cases. The Ubuntu build emitted the pre-existing advisory about its invoking uv version and produced both artifacts. The native Ubuntu environment lacked Node.js and OpenSpec, so strict validation used the Windows CLI.

## Final hardening for PR #7

The hardening started at `9433588b74802a8b28ffc95f938b674b6ecf9f68`. Four new regression cases failed against that revision. Explicit deletion and retention cleanup each let a previously issued promotion approval succeed after its superseding observation was removed. An export kept an expired timestamp on a repeated observation, and a successor-only export omitted a required predecessor.

- Approved deletion now preserves a boolean on each surviving superseded observation in the same transaction as removal. The preview identifies the survivors affected. The flag retains neither deleted content nor the deleted successor's ID. Both deletion modes continue to block promotion with the earlier approval. Reimporting an older copy leaves the flag in place. Removing the survivor removes its flag with the rest of that record.
- Export trims expired events while preserving the observation fingerprint. Import applies the receiver's retention policy again and rejects records with no retained events. The fixtures transferred mixed-age evidence under equivalent retention, checked the same fingerprint and event count, and reimported an older export without adding expired events or duplicates.
- Export checks supersession dependencies before producing a bundle. An incomplete selection identifies the missing predecessor and explains how to include it explicitly. An expired, excluded or missing dependency returns a diagnostic without exporting its content. A complete cross-session selection imported successfully. A marked survivor also transferred without its deleted successor.
- The original comparative measurements above remain from the Phase 5 implementation run. No Claude-Mem worker, native capture hook, model API call, or Notion write ran during this hardening pass.

| Final hardening check | Windows, CPython 3.14.7 | Ubuntu/WSL, CPython 3.12.3 |
|---|---|---|
| `uv run --locked --offline --no-sync pytest -q -ra --tb=short` | 133 passed, 4 skipped | 135 passed, 2 skipped |
| `uv run --locked --offline --no-sync ruff check` | Passed | Passed |
| `uv run --locked --offline --no-sync aek eval run` | 6 passed | 6 passed |
| `uv build --offline` | Wheel and source distribution built | Wheel and source distribution built |
| `aek openspec check session-memory` and `openspec validate session-memory --strict` | Passed with OpenSpec 2.1.1 | Shared specification validated through Windows |

The same opt-in Graphify and Serena tests were skipped on both hosts. Windows also skipped two symlink cases because the process lacked symlink creation permissions. Ubuntu exercised those cases and built both artifacts with the existing advisory about the invoking uv version.
