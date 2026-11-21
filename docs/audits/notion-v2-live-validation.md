# Notion V2 live validation audit

**November 21, 2026** · **Authenticated live validation passed after a timestamp fix**

The original offline baseline tested implementation commit `bf204b105e2c7eb11c0f7a79be80ebe3cc0347fe` (AEK 0.3.0) on `notion-knowledge-v2`. The working tree was clean at baseline. The checkout and open PR #1 agreed on the head commit. The authorized scope was the single disposable Notion sandbox supplied for this audit. The public report omits its identifier.

## Environment and automated checks

| Environment | Toolchain | Results |
|---|---|---|
| Windows PowerShell | CPython 3.14.7 in the locked test environment, uv 0.12.6, Ruff 0.17.6 | 51 pytest cases passed. One real symlink test skipped because the Windows sandbox denied link creation. Ruff and all six evaluations passed. |
| Ubuntu under WSL | CPython 3.12.3, uv 0.13.6, Ruff 0.17.6 | All 52 pytest cases passed, including the symlink case. Ruff, all six evaluations, and source and wheel builds passed. |
| Offline CLI fixture on Windows | CPython 3.11.9 running the checked-out AEK CLI | Initialization, registration validation, schema preview, six record previews, phase update preview, local context reopening, and authorization checks passed. |
| OpenSpec | OpenSpec 2.1.1 | Strict validation of `notion-knowledge-v2` passed. |

The automated baseline ran locked dependencies, `ruff check`, `pytest -q -ra`, and `aek eval run`. The six evaluation scenarios were CUDA debugging, NMR research, portfolio initialization, handoff context, failed verification, and the premium gate. Audited paths were the REST gateway, schema setup and recovery, row projection and synchronization, the CLI and its Notion guides, and the related tests.

## Original baseline results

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

## Original baseline errors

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

## Authenticated live results

The resumed audit started at PR #1 commit `913871b` under WSL Ubuntu with CPython 3.12, uv 0.13.6, and Codex CLI 0.171.0. The shell supplied the integration credential to AEK. The managed shell required network approval for the REST calls. The same isolated project and synthetic records were reused from a copy of the original fixture. All live reads and writes targeted the authorized sandbox or its fixture descendants. Resource IDs and receipts are kept with the private fixture.

| Test | Live evidence |
|---|---|
| Provisioning | Created one portfolio, one V2 hub, and six databases using the approved CLI setup. The REST responses verified ownership markers, parents, one data source per database, the managed property types, and single-property relation targets. |
| Setup idempotency | Repeat setup reused the portfolio, hub, six database IDs, and six data-source IDs. Gateway instrumentation counted zero write requests. |
| Sync and relationships | Recovered one committed phase row and created the other five record kinds. Fresh CLI queries returned the six verified row IDs, the expected relation targets from each projection, and matching citations. Repeating all six syncs returned `unchanged` with the same row IDs and zero write requests. |
| Retrieval and continuity | Filtered the experiment by `observed` status and the term `fixture`. A second synthetic source made a limited query return one row with `more_results=true`. Separate CLI processes resolved the remote handoff by key and reopened the local handoff and CUDA context. |
| Updates and conflict detection | Advanced the phase from `EXPERIMENTS` to `SYNTHESIS` and verified the new status at the original row ID. A controlled edit to the remote summary was detected before any sync write. Restoring the summary returned the row to `unchanged`. |
| Duplicate keys and project scope | Temporarily gave the second source the first source's stable key. Sync rejected the duplicate. Changing the second source's project excluded it from the scoped live query, and an unselected cross-project reference was rejected. Both original source rows returned `unchanged` after restoration. |
| Permissions | The authenticated sandbox read succeeded. An intentionally invalid credential returned HTTP 401. Setup and sync without explicit write approval were rejected. |
| Isolation | SHA-256 checks confirmed that the primary project configuration and SQLite state were unchanged. The synthetic validation portfolio and its records remain in the disposable sandbox. |

### Timestamp mismatch and recovery

The first phase create committed remotely, but AEK reported `Notion write did not return the expected row and values` and retained a pending receipt. The follow-up read compared every managed field. The only difference was `Local updated`, which went from `18:23:37.137+00:00` in the outgoing projection to `18:23:00.000+00:00` in Notion.

AEK now sends UTC dates at minute precision. To reconcile a receipt created before the fix, AEK requires the original full-precision fingerprint to match the intended values and the normalized fingerprint to match the live row. The retry recovered the existing phase page without a second create. A regression case covers the normalized write, rejection of a conflicting legacy pending row, and successful reconciliation after the row is restored.

The locked regression environment passed 53 pytest cases, Ruff, and all six local evaluations. Ambiguous transport outcomes and archived-row behavior remain covered by automated fixtures. The audit tested access within the sandbox and credential rejection. The one authorized parent did not provide a second, separately permissioned workspace for an integration ACL comparison.
