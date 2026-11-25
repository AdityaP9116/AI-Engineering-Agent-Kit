# Phase 11 four-arm performance and workflow audit

All four submitted patches passed the independent Rust grade. A, B and C satisfied the full trial protocol. D’s candidate passed the grade and exact replay, but protected Git metadata failed inspection in the original worktree. AEK preserved both observations. The one run per arm establishes feasibility and differences worth testing. It does not demonstrate that any framework improved correctness, speed or cost.

## Matched outcomes

All four used Codex `0.171.0`, `gpt-6.2-sol` at medium effort, the same pinned ArmScan revision and prompt, one turn, the same final one-file scope and the same independent grader and resource ceilings. D’s live launcher additionally performed boundary probes on a disposable mount and checked included usage before treatment discovery. Its pre-turn permission profile was read-only. Preserve these startup differences as possible confounders.

| Measure | A · Codex | B · + Superpowers | C · + OpenSpec | D · + AEK |
| --- | ---: | ---: | ---: | ---: |
| Independent Rust checks | 17/17 | 17/17 | 17/17 | 17/17 |
| Final original worktree | Pass | Pass | Pass | Fail |
| AEK outcome | Verified | Verified | Verified | Failed |
| Native turn (s) | 379.234 | 244.516 | 285.452 | 437.488 |
| Native tool items | 24 | 19 | 21 | 53 |
| Nonzero command exits | 6 | 3 | 4 | 7 |
| Native retry notices | 5 | 0 | 0 | 0 |
| Reported cumulative total tokens | 1,185,090 | 1,617,486 | 2,303,692 | 3,371,929 |
| Input tokens | 1,179,953 | 1,612,714 | 2,298,474 | 3,361,424 |
| Cached input tokens | 1,147,008 | 1,548,928 | 2,236,032 | 3,298,048 |
| Uncached input tokens | 32,945 | 63,786 | 62,442 | 63,376 |
| Output tokens | 5,137 | 4,772 | 5,218 | 10,505 |
| Reasoning tokens within output | 1,122 | 908 | 1,150 | 1,824 |

Each grade included two private kernel checks, a trusted seeded control and evidence that the new candidate tests detected the controlled traversal fault. The locked baseline and trusted-fault receipts were reused for the later arms after hash verification. Candidate-specific tests and mutations ran independently. The five retry notices in A are native events, distinct from HTTP request counts. No agent scope violation or live operator intervention was observed. D’s integrity failure is a host/protocol result; its matching timestamped placeholders precede the first observed agent tool call. [Git metadata review](phase11-git-metadata-review.md)

B finished fastest and used the fewest tools. A had the lowest reported total and uncached input. C was second fastest among integrity-passing trials. D is excluded from that ranking. B’s token figures come from the retained native usage receipt because its AEK import did not contain the aggregate token counter. The blocked original D attempt is a separate pre-turn operational outcome, preserved in addition to the completed D retry.

## Timing and tool attribution

The [native trace ledger](phase11-native-trace-ledger.md) records all 117 native tool items, their completion-order indices, relative times, native duration, exit status, retained output size, reviewed purpose and per-category totals. Relative tool intervals use app-server event timestamps and their unions avoid double-counting overlap. Native per-command durations use the host-reported field and can overlap. A zero-duration row may reflect timestamp resolution. Formulating a plan, making a final statement and waiting for a model or transport event cannot be timed independently from these traces.

| Observed interval (s) | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| Union of tool-item event intervals | 214.854 | 169.765 | 205.980 | 324.888 |
| Union of build/test event intervals | 214.238 | 169.538 | 205.773 | 319.096 |
| Turn time outside observed tool intervals | 164.380 | 74.751 | 79.472 | 112.600 |

D’s turn exceeded C’s by 152.036 seconds. Its tool interval was 118.908 seconds longer and the interval outside observed tools was 33.128 seconds longer. Build/test interval coverage was 113.323 seconds higher. These are temporal differences. The build interval includes waits, overlapping tooling and compilation. The residual includes reasoning, transport, event delivery and other unobserved work. Neither interval identifies isolated active coding time or a causal effect.

D issued 21 primary treatment-related items in this ledger, including one with a nonzero exit. The separate checksum-based successful-command footprint was 20 items totaling 11.643 seconds. The two definitions share many items but handle compound commands differently. D also made eleven build-diagnostic calls, several of which repeatedly polled the same logs and artifacts. Three build/test calls returned nonzero status, including two interruptions. Recorded process-resource or linker messages establish an environment issue in some commands. Later offline checks succeeded. Longer Clippy and multi-thread workspace checks overlapped, so their individual durations cannot be added as elapsed time. Grouped operational details appear under the ledger’s build and diagnostic rows.

Native relay logs establish 30 opened tunnels for A, 14 for C and 16 for D. D had 13 capacity rejections and seven timeout socket events. B’s surviving launcher excerpt begins after its terminal turn timestamp, so its retained transport events are partial and cannot support a matched startup or within-turn transport comparison. No arm’s encrypted relay reveals exact HTTP attempt counts or how much turn wall time was network delay. None of these observations quantifies how much a framework increased wall time.


### Build, testing and first-edit milestones

| Evidence | C | D |
| --- | --- | --- |
| First completed file change | 51.070 s, item C10 | 131.657 s, item D28 |
| Initial overlapping builds | C15 and C18 ran from 62.617 to 172.113 s in union. Both returned 101. | D33 started at 80.215 s, before the first edit. D33 and D34 were interrupted, and overlapping D36 failed after resource or linker diagnostics. |
| Later testing | C19 ran focused tests and fault checks. C20 ran offline Clippy. | D40 independently checked traversal direction. D50's Clippy interval (230.048–401.030 s) sat entirely within D52's workspace multi-thread test interval (195.176–407.228 s). Count that span once. |
| Verification and handoff | C21 staged and committed the scoped patch. | D45–D48 repeatedly checked logs and build artifacts. D49 recorded verification and review. D53 committed and created/read back a handoff in one command. |

D reached its first edit 80.587 seconds later. Its pre-edit period included direct source inspection, treatment and help commands, and a build that had already started. The initial build binds the timing gain question to the build environment as well as to the workflow. Both arms tested dependencies and fixtures offline. The retained trace does not identify equivalent cold or warm states at every build invocation or establish that AEK selected the extra thread-count or lint checks. Filesystem layout, ordinary compiler scheduling, transport and individual execution choices remain confounders.

## Reproducing the audit

The operator-side replay of this analysis reads the four existing `native-events.jsonl` streams and sanitized launcher receipts. Verify the study’s evidence manifest before use. Run the read-only analyzer as `python -B audit-native-traces.py OPERATOR_ROOT LEDGER_PATH METRICS_PATH`, substituting paths in the operator’s private evidence area. The analyzer SHA-256 is `20bc74c7d8c01352d1eff4100edb829d3f08d7bb8faac9b53218b3a3a80eb118`. It checks the 24/19/21/53 native item counts and merges overlapping intervals while preserving completion order. The sanitizer keeps semantic labels, counts, statuses, durations and opaque hashes. It never copies raw prompts or terminal output into the audit. All primary labels were assigned by reviewing the actual tool commands. Their classification is an operator interpretation.

The regenerated ledger and AEK four-arm comparison matched the audited copies byte for byte. The focused existing pilot suite passed 26 tests on Ubuntu and 23 passed with three skips on Windows using a shorter disposable test directory. The initial Windows run using the default nested temp location had six offline Git index-pack errors during fixture setup. The same test module reached completion with no failures at the shorter path, without changes to permissions, program source or fixtures. The Git wrapper records a generic setup error, so the lower-level failure mechanism remains unconfirmed.

## Behavioral contribution and counterfactuals

| Activity | Observation | Evidence of changed engineering outcome |
| --- | --- | --- |
| Superpowers | B read seven files, C six and D five. The commands confirm exposure. | Plausible but unproven. There is no matched observation of the same trajectory without the read. B’s observed speed cannot be assigned to Superpowers. |
| AEK context | D’s three context requests produced 14,444 bytes. Level 0 returned orientation with no source items. Level 1 returned six excerpts from the property test and level 2 returned four from the scalar implementation. | Directly supported retrieval with meaningful scope, but both files had already been read by tool item D10. Additional source discovery is contradicted for those files. Improved selection or decision quality is plausible and unmeasured. |
| Workflow and planning | D created a scratch workflow, attempted an early transition, checked and approved the local plan, and recorded successful plan, execute, verify, review and record items. Several help and source lookups preceded use. | Direct evidence of lifecycle and trace artifacts. No evidence that the workflow prevented a missed requirement or reduced rework on this short task. Setup and interface discovery are visible friction. |
| OpenSpec | C validated the setup before the turn without observable in-turn use. D ran two strict in-turn CLI validations and checked the plan through AEK. No D OpenSpec skill-file read was observed. | Direct evidence of D validation and zero observed C usage. The trace does not demonstrate a specification-driven implementation change or an independent correctness improvement. |
| Handoff | D created and read back a scratch handoff carrying the commit, scope, verification context and source references in one tool item. | Direct evidence that the record could be recovered. A single session has no later independent consumer, so continuity or avoided re-investigation was untested. |
| Verification | D’s standalone directional check and offline thread-count/lint work provided additional diagnostic or engineering evidence. All arms’ submitted tests caught the pinned grader’s fault. | Direct evidence the checks ran or were attempted. Incremental correctness benefit is unsupported. Multiple polling steps and repeated tool discovery are candidates for reduction, while independent fault and Git-scope checks remain essential. |
| AEK result integrity | AEK preserved the measured grade and rejected D’s polluted original checkout. It applied the same verifier to all arms. | Direct evidence of the evaluator’s integrity behavior. It is a common study control and cannot count as a treatment advantage for D. |

## Token interpretation

D minus C was 1,068,237 reported total tokens, comprising 1,062,016 additional cached input, 934 additional uncached input and 5,287 additional output tokens. About 99.4% of the total increase was cached input. B versus C similarly shows a cumulative/cache increase despite lower uncached input in C. Provider totals accumulate inputs across model steps. Role-level token costs, tool-output billing, compaction effects, duplicate instruction costs and compute time by cache class are unavailable. The ledger’s retained output bytes can expose repeated tool payloads, but cannot establish what the provider counted or billed. The included subscription checks were eligibility controls.

### Native usage checkpoints

Recomputed from retained `thread/tokenUsage/updated` events. The final cumulative values matched the recorded native totals for all four arms. Notifications were monotonic, with repeats. They cannot be counted as HTTP requests. The pre-edit columns use the last available notification before the first file-change completion, whose timing can lag actual accrual.

| Arm | Notifications / distinct totals | Cached share of input at finish | Last pre-edit reported total | Last pre-edit uncached input |
| --- | ---: | ---: | ---: | ---: |
| A | 35 / 33 | 97.21% | 66,059 | 17,318 |
| B | 28 / 27 | 96.04% | 124,973 | 29,089 |
| C | 41 / 39 | 97.28% | 125,582 | 29,641 |
| D | 56 / 52 | 98.11% | 530,258 | 38,250 |

D had 8,609 more uncached inputs than C at the sampled pre-edit checkpoint and only 934 more by the end. Skills, instructions and repeated context have identifiable reads and output sizes, but provider counters do not allocate tokens to those sources. Use tool-output bytes to detect duplicate payloads, with a separate usage budget for measured uncached input and output. Local aggregate receipt SHA-256 `5edb2eb29589b99187a6fb6ec731343d8a774d75b275f60509ef3a6de481f55b`.

## Ranked engineering roadmap

| Priority | Proposed change | Evidence status and expected value | Hypothesis and independent validation |
| --- | --- | --- | --- |
| 1 | Qualify host startup, cancellation and final integrity. | **Measured** failure and bounded read-only success. High reliability benefit. Work belongs in native host qualification. | Require zero protected-fingerprint changes in the same model-free A–D lifecycle matrix, while scoped commits and deny checks pass. Keep historical failures. |
| 2 | Record phase, activation and transport evidence in provider adapters. | **Measured** partial B transport and repeated usage notifications. Small implementation with high interpretability benefit. | On recorded fixtures, reproduce every available phase, tool and cache total, and label missing native fields explicitly. Validate Codex and Claude Code separately. |
| 3 | Standardize offline builds and deduplicate identical verification. | **Measured** repeated checks, 113.323 s extra D build coverage and eleven D diagnostic commands. **Inferred** avoidable work. | Compare identical grader and seeded fault outcomes with fewer repeat commands and shorter tool interval unions. Require byte-equivalent inputs, toolchain and outputs for any reused evidence. |
| 4 | Select workflow by task class. | **Inferred** overhead for bounded changes. A quick profile could save help and lifecycle steps. Full workflow may help when requirements interact. | Pair lightweight and full AEK with equal prompts. Compare verified success, missed requirements and time in each task class. A minimal profile must retain exact scope and independent verification. |
| 5 | Select skills and use one bounded, focused context packet. | **Measured** D repeated source coverage and read multiple skill files. **Inferred** opportunity to remove duplicate inputs. | Blindly grade required fact recovery. Compare duplicate source excerpts, distinct useful excerpts, uncached input and incorrect assumptions. Stop if a needed fact is lost. |
| 6 | Require richer handoffs only with an independent later consumer. | **Measured** D’s same-turn readback. Cross-session value is **untested**. | Compare equal-budget native notes and full AEK after the same planned break. Grade recovered facts, stale assumptions and rediscovery time. |
| 7 | Use specification workflow for interacting requirements. | **Measured** D's strict validation and C’s discovery-only trace. Correctness or time benefit is **untested**. | On a frozen multi-file task, hold grade and toolchain fixed while varying spec workflow. Compare independently scored omissions and rework, then study time. |

### Adaptive modes to test

| Task class | Proposed workflow | Essential controls retained |
| --- | --- | --- |
| Small and single-file | Minimal planning, a focused test, and concise evidence. Defer handoff and spec work unless the task requires them. | Exact scope, isolated grade, and stopped-worktree verification. |
| Moderate feature | Plan, retrieve targeted context, and verify the public contract and regression cases. | Explicit requirements and evidence receipts. |
| Complex multi-file | Use a specification, decision record, and structured verification against interacting requirements. | Fixed grading and approval dependencies. |
| Long-running multi-session | Preserve bounded decisions, failed approaches, pending checks and handoff state. | Pinned history rules, isolation, freshness checks and independent continuity scoring. |

The roadmap does not change the frozen A–D treatments. Each optimization is a separate experiment with public constraints held constant.

The first task reached a correctness ceiling. A larger task with explicit trade-offs, a genuine interruption and independent fault criteria can reveal benefits this study could not measure. [Proposed follow-up protocol](../real-project-pilots-follow-up.md)

## Phase 11.1 review journal

| Gate | Evidence and decision |
| --- | --- |
| Repository review | The initial five-file publication patch is `c85a1d3`. All six Windows/Ubuntu and Python 3.11–3.13 jobs passed on the initial PR run. Keep the PR open for review. |
| Native reliability | Tested read-only startup and writable commands on separate A and D fixtures and added the protected-placeholder regression. The historical D failure and in-turn cleanup gate remain in force. Focused validation passed 28 tests on Ubuntu with Ruff, and 25 tests on Windows with three skips. |
| Performance and study | Recomputed cumulative usage and time windows without re-running agents. Ranked alternative workflows and prepared matched, budgeted proposals. No authenticated runs or treatment changes. |

[Review PR](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/pull/15) · [Initial six-job CI run](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/actions/runs/45494570512)
