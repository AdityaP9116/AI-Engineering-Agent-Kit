# Phase B context and observability validation

Phase B branches from the accepted Phase A merge `b49ca83ce451b7444959bcd3e2110f942b501771`. Phase A repaired producer orientation and stale evidence readiness before acceptance. The v1.0.1 maintenance candidate is separate. The proposed Phase B package version is 1.1.0.

## Coverage

| Interface | Existing evidence and Phase B coverage |
| --- | --- |
| Context route | Advisory backend and scope. Route inspection has no task utilization or receipt write. |
| Context retrieve and expand | Named receipts still fence budgets, source identities, concurrency, expiry and external request approval. Opted-in explicit active tasks can add local observations independently. Expansion inherits the task attached to the item in that receipt. |
| Context package | Direct bounded source bundle. No new task observation. |
| Native, Graphify and Serena | Invocation and fallback are observable when routed through task-bound `context retrieve`. Direct intelligence commands do not create task observations. A Serena host-action preview is distinct from a returned semantic result. |
| Documentation, research and knowledge | Wrapped retrieval has context counts and route details. Direct corpus, knowledge and citation commands retain their existing records. |
| Workflow context and resumption | Read-only views of recorded scope, evidence and handoff. Native session identity remains unknown unless imported with evidence. |
| Recommendation and delegation | Recommendation can remain read-only or record a local receipt explicitly. Assignment scope, approval, acknowledgement, returned result and review remain separate. |
| Orchestration outcome | Remains bound to the exact recommendation. Task reports can show a verified manual assignment with no linked recommendation. |
| Usage | Existing record totals retain their coverage. Explicit usage observations preserve origin, accumulation and optional task or specialist scope. The Codex parser reads one pinned notification and never opens a session. |

The TRIPWIRE improvement ledger reports an R1 baseline of one 47.411 ms call, 5,838 selected bytes and 1,460 estimated tokens of a 1,600 cap. The reported 875,248 R2/R3 input tokens cover cumulative work. The original live checkout and native receipts were unavailable for independent inspection. These checkpoints do not support a provider-savings comparison.

## Equal-scope context comparison

The installed fixture exercised three full receipt-only, three full observed and three compact observed calls per route. Each full and compact comparison retained one identical evidence ID under a 1,600 estimate budget, with no omissions or external operations. These are compact UTF-8 JSON sizes. Selected bytes include orientation and evidence. The complete response includes the added report envelope and differs by a smaller amount.

| Host and route | Selected bytes full → compact | Complete response bytes full → compact | Selected estimate full → compact | Median elapsed ms receipt-only / observed full / observed compact |
| --- | ---: | ---: | ---: | ---: |
| Windows 3.12.14, native | 1,521 → 1,350 | 2,355 → 2,318 | 381 → 338 | 642.684 / 709.159 / 712.075 |
| Windows 3.12.14, knowledge | 1,452 → 1,276 | 2,244 → 2,202 | 364 → 320 | 188.081 / 210.381 / 207.423 |
| Ubuntu 3.12.3, native | 1,393 → 1,222 | 2,226 → 2,189 | 349 → 306 | 32.582 / 33.293 / 33.907 |
| Ubuntu 3.12.3, knowledge | 1,324 → 1,148 | 2,115 → 2,073 | 332 → 288 | 33.754 / 18.351 / 36.143 |

The run is small and sequential. Differences include scheduling, Git and SQLite overhead. They do not isolate telemetry cost or demonstrate a speedup. The compact view removes ranking diagnostics and repeats only when equivalent provenance is already present in the item. Required verification, scope and exact reference fields remain. The existing full representation remains the default.

## Local verification and limits

- Focused regressions cover opt-in and historical inspection, successful and failed recording, SQLite savepoint recovery, independent receipt purging, concurrent replay, bounded retention, compact evidence and stale expansion.
- Usage tests cover cumulative and final accounting, scoped assignment references, conflicting imports, parent and child overlap, unknown cache semantics and a synthetic notification matching the pinned Codex schema.
- The installed fixture verifies fresh-process reports, twelve task retrievals and one expansion, simulated operator-reported usage, and private-state backup restoration on Windows and Ubuntu. An existing read-only coordination test verifies manual contribution attribution with no recommendation or native session.
- An offline schema export from Codex 0.171.0 confirmed the notification fields. The import was exercised on synthetic data. Claude Code was unavailable in the checked environments. No live session, model, provider cost, native tool adoption or performance advantage was established. Authenticated Phase 11 pilots are still gated separately.
- The historical 94-file and 12-file manifests remain the sealed authorities. The original Arm D worktree integrity failure and separate independent 17/17 grade remain in the historical record.

## Next qualification

Prioritize a larger equal-scope evidence fixture across research and specialist contexts, privacy-preserving native correlation, and clear reviewer receipts. Evaluate duplicate delivery across independent contexts before suppressing evidence across receipts. Treat token and cost improvements as hypotheses until supported by independent usage and comparable task outcomes. [Operator guide](../task-observability.md) · [Phase C handoff](../post-release-roadmap.md)
