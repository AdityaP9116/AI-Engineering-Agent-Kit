# Phase 11 proposed follow-up study

**Status** · Proposed for review, with no execution or spending authorized. Freeze the protocol, cohort and grader commitments before activating any new authenticated trial.

## Objectives

The same tests passed on all four first-study candidates, so that task primarily qualifies the instrument. Start by measuring repeatability. Then test whether OpenSpec reduces missed interacting requirements and whether AEK improves continuity across an actual session break. Report independently graded engineering correctness and trial reliability as separate outcomes.

The proposed adaptive profiles and exact context reuse have a separate model-free fixture comparison. [Offline workflow and context experiment](audits/phase11-offline-workflow-design.md)

## Entry requirements

- Qualify one reviewed native host build and fixed directory policy for all arms. Require clean protected metadata following model-free startup, command overlap, normal and interrupted teardown, and an isolated legitimate commit. Keep the prior failed worktree record.
- Pin the exact model and effort, toolchain, dependency cache, host binary, permissions, transport, included billing policy, prompt bytes, starter, checkout identity, grader and resource controls per cohort. The starting proposal retains Codex 0.171.0 and `gpt-6.2-sol` at medium effort if that host can pass qualification. Any replacement requires separate review before creating a newly matched cohort. Keep comparisons within one provider.
- Require independently hash-verified graders, neutral model-free mutation calibration, documented clock and usage capture, and comparable included-only eligibility evidence. Hold the 900-second and one-turn caps from the first study in Tier 1. Continuous work with more sessions is a separately approved Tier 2 cohort.
- Use equivalent fresh, clean, isolated checkouts and empty model histories across arms. Pin a comparable policy for build caches and use a fresh build target per trial. Private acceptance checks, other arms’ solutions and grader feedback remain unavailable to the coding agent. Use no live network except the established provider route for separately authorized turns.

## Tier 1 · Qualification and repeats

Use the original `armscan-reverse-resume` public prompt, exact starter, source scope and existing independent grading criteria to assess reliability and timing repeatability. Keep A native, B add Superpowers, C add OpenSpec and D add full AEK. Publish intention-to-treat outcomes even when an assigned treatment is only discovered. Log activation as a separate exploratory measure.

Recommend **four complete blocks**, 16 trials, to balance all four positions and immediate predecessors. If included usage and operator availability only permit three complete blocks, choose the exact three rows by a recorded seed before seeing any further result and disclose incomplete balancing. Assign the four rows to time blocks by preregistered seed `20261124`. Record real order, sessions, cache and resource state once per block. Each row is an execution block with new checkouts.

| Row | Run order |
| --- | --- |
| 1 | A, B, D, C |
| 2 | B, C, A, D |
| 3 | C, D, B, A |
| 4 | D, A, C, B |

Keep the original task as an operational benchmark rather than the main efficacy test. Block scheduling until the stopped worktree can be verified with the same criteria across treatments. Pause a block at a quota or infrastructure stop. Preserve the attempt, record its phase and resume only a prospectively authorized remaining trial. Replacement blocks require separate authorization and retain the original in the denominator.

## Tier 2 · Harder tasks and focused contrasts

Candidate starting revision for all tasks is ArmScan `183044043dea278f2c08f7f4f2ec07211738aa96`. The two catalog tasks below can calibrate a new domain. The extensions are proposals that require difficulty calibration and approved grading commitments before a live trial.

| Task and source | Public objective and proposed scope | Independent acceptance plan | Treatment relevance |
| --- | --- | --- | --- |
| Existing `armscan-parallel-estimate` in the AEK catalog | Preserve the dispatch threshold and single-channel rule under integer overflow. Scope `kernel/arm-scan-core/src/parallel.rs`. | Independent integer oracle for saturation and threshold boundaries, synthetic dimensions without allocate-by-size, identical sequential/Rayon outputs. Mutation drops saturation or changes an edge comparison. CPU correctness only. | Short qualification for meaningful debugging beyond adding a test. Optional A/B comparison. |
| ArmScan chunked state continuity | Design a bounded resume path with explicit traversal direction and original-time output layout. Define empty and one-timestep behavior, state ownership and compatible shapes before edits. Proposed scope `kernel/arm-scan-core/src/lib.rs`, `kernel/arm-scan-core/src/scalar.rs`, `kernel/arm-scan-core/tests/property.rs`, and `tests/reference/selective_scan_ref.py`. Review feasibility against the pinned API before finalizing. | Rust and independent reference parity over fixed synthetic splits, groups, odd lengths and nonzero state, plus unchanged API behavior. Seed faults for a bad chunk seam, swapped output order and discarded state. Require no ARM or CUDA. | Strong C/D continuity comparison. B/C on this same task is useful for studying specification omissions if separately budgeted. |
| Existing `mri-cartesian-mask` in the AEK catalog | Reject invalid geometry and sampling parameters before constructing tensors while preserving the valid seeded layout. Scope `apps/mri_diffusion/sampling/posterior.py` and `apps/mri_diffusion/tests/test_phase_d_pipeline.py`. | Independently generated synthetic odd rectangular and small grids, dtype and shape checks, seeded parity and FFT data consistency. Mutations skip invalid-input checks or change the valid ACS behavior. | Calibration for CPU-only ML systems and interacting input validation requirements. |
| MRI operator contract extension | Ensure geometry, mask semantics and tensor checks agree at the mask producer and data-consistency boundary. Proposed scope extends the existing MRI case only to files pinned after source review, with no private data or GPU requirements. | Freeze a CPU-only dependency lock, synthetic mask fixtures, reference transforms and shape mismatch behavior. Mutations cover incorrect axis ordering and bypassed validation. No clinical or reconstruction-quality claims. | Strong B/C specification comparison if the calibrated task misses requirements under the simpler condition. |

Prioritize one task and one contrast before spending on the full catalog. The first recommended efficacy study is **C versus D on chunked state continuity**, with four matched pairs, two C→D and two D→C, assigned by seed within matched task/time blocks. Hold public prompts and three session budgets equal within each pair. In session one, both arms must document constraints and commit an agreed intermediate step. Session two uses that arm’s own committed state and a fixed continuation prompt after a planned interruption. Session three runs public verification and prepares a handoff. The private reviewer grades a sealed replay after the final session. Both arms get a neutral, equal-size trial-local text channel and access to their own earlier commits. D can also use its frozen AEK workflow and handoff tools under the same permissions. Grade what the later session actually recovers from the earlier one, including previously investigated failures, a pinned design trade-off, a pending test and an unresolved question. Specify acceptable answers and exact session boundaries in the private rubric before the study.

The ArmScan starter already documents resumable state in `selective_scan_with_state` and reverse last-state semantics. The proposed work extends that contract to composing chunks without changing existing callers. The MRI proposal builds on `cartesian_mask`, `effective_R` and `data_consistency`. A model-free calibration must first show that the proposed interfaces are feasible and that each seeded defect fails a dedicated independent criterion. [Pinned ArmScan resumable state API](https://github.com/AdityaP9116/Arm-Scan/blob/183044043dea278f2c08f7f4f2ec07211738aa96/kernel/arm-scan-core/src/lib.rs#L294) · [Pinned MRI sampling and consistency code](https://github.com/AdityaP9116/Arm-Scan/blob/183044043dea278f2c08f7f4f2ec07211738aa96/apps/mri_diffusion/sampling/posterior.py#L47)

For C/D, hypothesize that D recovers more correct facts and spends less wall time rediscovering them, with equal independent correctness. At the first authorized post-break checkpoint, score exact facts and unsupported or stale statements against a preregistered rubric. Measure from native session start to that checkpoint. Mark a tool call as rediscovery when it repeats a completed prior-session investigation without providing new evidence. Keep analyst coding blinded to arm when possible. Report continuity for every pair and retain the full engineering and integrity outcomes. A missing checkpoint is a reliability outcome and an unavailable continuity score, with sensitivity bounds. No score is based on the number of framework commands invoked.

A B/C comparison on the harder MRI contract is a second stage and should be independently authorized. Do not choose its threshold or criteria after looking at C/D outputs. Before running either task, conduct only model-free fixture calibration to ensure the oracle detects faults and has reachable success criteria. Pin every prompt, mutation, dependency version, checker, quantitative tolerance and isolated grader checksum.

## Statistical analysis plan

| Endpoint | Definition and analysis |
| --- | --- |
| Primary engineering correctness | Pass every newly preregistered independent functional, edge and regression criterion for the exact scoped patch. Record grade and fault detection even when original-worktree integrity fails, when an isolated trusted replay is possible. Paired binary differences, discordant pair counts and an exact paired test only when the number of independent pairs supports it. |
| Operational reliability | Accepted completions divided by all preregistered assignment slots. Also show counts and rates among launched attempts, with separate counts for pre-turn infrastructure block, launched infrastructure failure, timeout, failure of correctness, scope/metadata failure and success. Show denominators and handling of missing grades. |
| Efficiency | Paired turn wall time, elapsed time including preparation and verification, tool calls, uncached input, cached input and generated tokens. Summarize median and range of paired differences. Report individual arms and pairs. Include successful-run time as a secondary sensitivity analysis alongside the full retained outcomes. |
| Continuity | Fraction of preregistered facts recovered correctly in later sessions and material re-investigations before the first valid next action. Score independently against a fixed rubric with grader blinded to arm where practical. Track incorrect or stale facts separately. |
| Treatment and transport | Discovery, skill-file reads and concrete behavior each receive separate flags. Report application retries and encrypted-relay events as different observations. Report human interventions. Keep post hoc activation subsets exploratory. |

Predefine A/B, B/C, C/D and A/D as descriptive Tier 1 contrasts, with C/D the priority efficacy contrast. Keep correctness and time distinct rather than collapsing them into a composite score. For a timeout, preserve the attempt, report latency at the cap and mark time-to-accepted-result as censored. Report missing provider usage as unavailable. A pre-turn block has no model usage denominator or zero-time success. If a candidate cannot be reconstructed, mark correctness unavailable and include sensitivity bounds in the reliability-first analysis. Do not convert unavailable grades to observed test failures.

Four blocks or pairs are exploratory. Report raw counts, paired differences, ranges and uncertainty appropriate to the sample. Avoid claims of significance from four pairs. A larger confirmatory sample needs a separately approved stopping rule based on a predeclared meaningful improvement and observed between-pair variation from the completed exploratory study, rather than continuing until a favorable result appears.

## Planning envelope and owner decisions

The observed four-turn calibration summed 1,346.690 seconds of native turn time, 8.478 million reported tokens, 8.230 million cached inputs and 222,549 uncached inputs. Four Tier 1 blocks at those observed rates would be approximately **90 minutes of native turn time**, 33.913 million reported tokens, 32.920 million cached inputs and 890,196 uncached inputs. These are rough workload projections. The hard ceiling is four hours of agent turn runtime before review and preparation. Native token counts are not invoices or interchangeable compute units.

For the proposed three-session C/D design, four pairs would permit 24 sessions if each arm uses all three. One planning envelope at one original-arm-sized turn per session is roughly 68.107 million reported tokens, using the historical C and D totals as anchors. Harder tasks may exceed that rate, sessions may be shorter, and the projection cannot predict included quota. Fix all per-session deadlines, overall cohort limits and approval digests in advance. If each session kept a 900-second ceiling, this would be a distinct six-hour aggregate maximum requiring explicit approval.

### Approval checklist

- Review the exact host build and reproduce the full native metadata qualification. The current evidence leaves this item open.
- Freeze source and dependency pins, exact prompts, allowed files, treatments and isolated private grader commitments.
- Freeze scorer definitions, randomization and stopping rules, trial order and handling of missing observations before allocation.
- Approve the included-only budget and each exact trial digest. Set the per-session and aggregate deadline and cancellation policy.
- Verify fresh-workspace isolation, no cross-arm history, grader separation and reviewer sign-off on the model-free fixture results.

Before launching anything, the owner must approve the qualified host/remediation, final task and scope, exact grading and comparison methodology, included-only budget, counterbalanced sequence, per-trial digest and any multi-session ceilings. Stop on an unavailable included-usage check, unauthorized fallback, private evidence exposure or invalid original checkout condition. No new provider entitlement call or authenticated turn is part of this proposal.

[First study audit](audits/phase11-four-arm-audit.md) · [Existing Phase 11 study design](real-project-pilots-study.md) · [Catalog source and pinned cases](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/blob/611798b55bfe65bae6a2e1c2a86eeefbaffb5dc8/src/aek/assets/pilots/tasks.json)
