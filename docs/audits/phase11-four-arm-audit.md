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

## Ranked engineering roadmap

| Priority | Problem and evidence | Proposed improvement and expected value | Risk and validation |
| --- | --- | --- | --- |
| 1 | Native mount lifecycle failure invalidated one otherwise correct run. | Preserve the read-only preflight and qualify reliable startup/cancellation and final fingerprint checks. This unlocks interpretable runs. | Host-specific evidence, with no cross-provider extrapolation. Validate all arms model-free and keep historical failures unchanged. |
| 2 | One result per arm and incomplete transport on B limit attribution. | Collect comparable phase boundaries, interrupted tool items, cache counters and complete sanitized transport receipts. Distinguish grade from protocol outcome. | Low implementation risk. Validate receipt coverage against fixed native fixtures and keep provider adapters separate. |
| 3 | D repeatedly investigated build logistics and polled logs. | Standardize equivalent offline build instructions and provenance-bound result summaries across all arms. Avoid duplicate checks only when inputs and outputs still match. | Hiding a real check failure would be costly. Compare the same fault coverage with fewer repeated build/status commands. |
| 4 | D activated a full workflow for a small one-turn patch. | Compare lightweight versus full AEK on a separately approved task class. Use a short workflow profile for bounded single-session work if results support it. | May omit needed controls. Keep each treatment frozen, then measure quality and effort in a paired ablation on Codex and later separately on Claude Code. |
| 5 | D’s context requests returned useful, largely known source. | Test one bounded, source-scoped packet and avoid refetching an unchanged excerpt unless a follow-up needs it. | May hide context relevant to a later decision. Test precise fact recovery, freshness and measured tool payload before adopting. |
| 6 | Handoff was observable but had no independent consumer. | Activate richer handoffs when a later session must use them. Compare structured records against equal-size native notes. | Extra tokens and reliance on stale evidence. Test resumed fact recovery, contradiction handling and rework after preplanned session breaks. |
| 7 | Provider-specific setup adds friction and skill reads do not imply adherence. | Keep native discovery/probe adapters separate while standardizing activity receipts. Evaluate narrower skill exposure before changing defaults. | Provider differences and missing metrics can bias comparisons. Test per provider without changing the model inside a cohort. |

The first task reached a correctness ceiling. A larger task with explicit trade-offs, a genuine interruption and independent fault criteria can reveal benefits this study could not measure. [Proposed follow-up protocol](../real-project-pilots-follow-up.md)
