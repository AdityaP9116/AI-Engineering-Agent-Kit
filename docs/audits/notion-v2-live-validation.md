# Notion V2 live validation audit

**November 21, 2026** · **Live validation blocked by missing integration credentials**

This audit tested implementation commit `bf204b105e2c7eb11c0f7a79be80ebe3cc0347fe` (AEK 0.3.0) on `notion-knowledge-v2`. The working tree was clean at baseline. The checkout and open PR #1 agreed on the head commit. The authorized scope was the single disposable Notion sandbox supplied for this audit. The public report omits its identifier.

## Environment and automated checks

| Environment | Toolchain | Results |
|---|---|---|
| Windows PowerShell | CPython 3.14.7 in the locked test environment, uv 0.12.6, Ruff 0.17.6 | 51 pytest cases passed. One real symlink test skipped because the Windows sandbox denied link creation. Ruff and all six evaluations passed. |
| Ubuntu under WSL | CPython 3.12.3, uv 0.13.6, Ruff 0.17.6 | All 52 pytest cases passed, including the symlink case. Ruff, all six evaluations, and source and wheel builds passed. |
| Offline CLI fixture on Windows | CPython 3.11.9 running the checked-out AEK CLI | Initialization, registration validation, schema preview, six record previews, phase update preview, local context reopening, and authorization checks passed. |
| OpenSpec | OpenSpec 2.1.1 | Strict validation of `notion-knowledge-v2` passed. |

The automated baseline ran locked dependencies, `ruff check`, `pytest -q -ra`, and `aek eval run`. The six evaluation scenarios were CUDA debugging, NMR research, portfolio initialization, handoff context, failed verification, and the premium gate. Audited paths were the REST gateway, schema setup and recovery, row projection and synchronization, the CLI and its Notion guides, and the related tests.

## Results by test

| Test | Outcome | Evidence |
|---|---|---|
| 1. Baseline | Passed locally | Verified branch and PR head, ran the automated suite, reviewed the V2 implementation, and initialized isolated project `aek-notion-v2-live-audit`. SHA-256 checks confirmed that the primary project configuration and state database had identical bytes before and after the fixture run. |
| 2. Provisioning | Live blocked. Simulation passed. | The offline schema exposed all six databases. The existing suite exercised property types, ownership checks, data-source identifiers, and relation target and direction checks through fixtures. A separate CLI run created the six databases against the same in-process mock. |
| 3. Setup idempotency | Live blocked. Simulation passed. | Repeated mock provisioning returned the identical portfolio ID, hub ID, six database IDs, and six data-source IDs. The mock recorded zero additional mutations. No live identifiers were obtained. |
| 4. Synchronization | Local and simulated checks passed. Live blocked. | Created the CUDA fixture with `research`, `knowledge`, `workflow`, and `handoff`. Ran all six `notion sync --dry-run` commands. The mock CLI then created one row per supported kind in dependency order. The fixtures checked phase, source, experiment, decision, task and handoff links and citations. |
| 5. Retrieval and continuity | Local and simulated checks passed. Live blocked. | A fresh CLI process recovered `audit-handoff` through `context brief CUDA --budget 700` and `context show handoff audit-handoff`. Mock queries recovered a handoff by key, found the experiment by `observed` status and the term `fixture`, and returned one of two sources with `more_results=true` under `--limit 1`. |
| 6. Duplicates and conflicts | Local and simulated checks passed. Live blocked. | Repeating all six mock syncs reused all six row IDs and recorded zero mutations. Moving the local phase from `ANALYSIS` to `EXPERIMENTS` changed the offline projection at the same key. In the mock, a subsequent phase advance updated the same row. A direct edit to the mock row's summary caused the next sync to fail before another mutation. The existing suite exercised ambiguous create and update outcomes without a network call. |
| 7. Security | Local and simulated checks passed. Live scope test blocked. | Unapproved setup and sync were rejected. With credentials absent, setup with approval and a scoped read both stopped at the credential check. The mock suite checked project scope, duplicate keys, archived rows and cross-project reference controls. The isolated live fixture retained zero remote receipts. The audit made zero Notion requests and zero paid model API calls. |
| 8. Diagnosis and remediation | Authentication prerequisite identified | `AEK_NOTION_TOKEN` was absent in the Windows CLI process, the Windows user and machine environments, and the Ubuntu process. The synthetic workflow completed its local verification, review, and record stages. Live validation remains open. The repository change is limited to this audit. |

## Synthetic records

| Record | Key | Purpose |
|---|---|---|
| Research phase | `cuda-correctness` | Bounds correctness for partial CUDA tiles |
| Technical source | `cuda-correctness/sanitizer-docs` | Original NVIDIA memcheck documentation |
| Hypothesis | `cuda-correctness/edge-mask` | A masked tail tile preserves the reference output |
| Controlled experiment | `cuda-correctness/tail-tiles` | Fixed inputs and edge shapes compared with a deterministic host reference |
| Result | `cuda-correctness/fixture-run` | Fabricated zero-mismatch result, labeled **SYNTHETIC TEST DATA** |
| Architecture decision | `cuda-correctness/guarded-tail` | Bounds-checked tail design with source and result evidence |
| Engineering task | `cuda-audit-task` | Prepare and verify the offline projections |
| Agent handoff | `audit-handoff` | Resume validation when live credentials are available |

No CUDA kernel was run. Hypothesis and result records remain local research objects. The experiment projection carries the synthetic result and artifact citation. The decision preview reported links to the phase, technical source and experiment. [NVIDIA Compute Sanitizer documentation](https://docs.nvidia.com/compute-sanitizer/ComputeSanitizer/index.html#memcheck-tool)

## Sanitized errors

The local CLI emitted the following guards before reaching the HTTP transport. The audit captured no live HTTP status, request ID, or API error body.

```text
aek: Notion writes require --approve-write
aek: Set AEK_NOTION_TOKEN to an explicitly scoped integration token
```

The simulated conflict produced this message and recorded zero subsequent mutations.

```text
aek: Remote managed fields differ from the last verified sync. Review the conflict in Notion
```

The credential inspection reported booleans only. The synthetic records and their local SQLite files were kept outside the repository.

## Live verification pending

Provide `AEK_NOTION_TOKEN` through an approved secret manager to the process that runs AEK. The Notion internal integration needs read, insert, and update capabilities and must be connected to the supplied disposable sandbox. The REST CLI uses this token. Hosted MCP authorization is separate. See the [Notion V2 setup guide](../notion-v2.md).

With that prerequisite met, run `aek notion setup --parent SANDBOX_PAGE_ID --approve-write` in the isolated project. Verify the six databases, property types, ownership markers, and relation targets in the live responses. Capture the portfolio, hub, database, and data-source IDs before and after a second run. Compare live row IDs on repeat sync, verify the updated row and the filtered queries from a fresh CLI process, and exercise a controlled conflicting edit only on the disposable row. Keep ambiguous network outcomes in the test fixtures.

Treat the current audit as an offline baseline. The live provisioning, idempotency, synchronization, retrieval, conflict handling, and authorization checks require the approved credential and sandbox connection before they can be signed off.
