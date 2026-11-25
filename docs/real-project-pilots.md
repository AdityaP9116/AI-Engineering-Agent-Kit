# Real-project pilots

Phase 11 is closed as an offline evaluation infrastructure milestone. The native dependency still gates authenticated pilots. [Closeout and retained evidence](audits/phase11-closeout.md)

Phase 11 asks whether engineering scaffolding changes verified task outcomes with the native model held fixed. The local CLI prepares, approves and reviews trials. The operator runs the native host and the independent grader in separate approved environments. See the [study protocol and results](real-project-pilots-study.md) and [validation audit](audits/real-project-pilots-validation.md).

## Tasks and arms

All three tasks use [ArmScan at `183044043dea278f2c08f7f4f2ec07211738aa96`](https://github.com/AdityaP9116/Arm-Scan/tree/183044043dea278f2c08f7f4f2ec07211738aa96), MIT. The catalog identifies the source paths, public acceptance criteria, scope, toolchain and limits. The kernel tasks cover reverse state recurrence and work-estimation boundaries. The MRI task covers Cartesian undersampling input validation and uses synthetic CPU data.

| Arm | Agent-visible scaffold |
| --- | --- |
| A | Same upstream checkout and public task. Native host with its normal safety controls. |
| B | A plus the reviewed, natively installed Superpowers revision. |
| C | B plus project-local OpenSpec skills, configuration and a spec that restates the same public criteria. |
| D | C plus AEK's selected provider adapter, profile and applicable local workflow, context, memory and verification. |

All arms retain the ordinary repository instructions. For D, tell the host to read `AEK-PILOT.md` alongside `PILOT-TASK.md`. Use only that checkout's project-local AEK store and pin the AEK instance. Recommendations may inform local workflow within the fixed experimental model, scope and permissions. External systems and specialist work require their own approvals. The primary protocol has no specialist arm.

## Offline reproduction

Use an existing AEK Python environment, Git and a separate local cache of the exact ArmScan source. Populate that cache through an operator-approved fetch before starting offline preparation. AEK imports only the pinned commit and its tree objects. It uses no network to prepare or replay a pilot.

```console
aek eval pilot list
aek eval pilot inspect armscan-reverse-resume
openspec --version
openspec init --tools codex,claude --scope project --profile core --no-animation /absolute/new/opsx
python examples/real_project_pilot_demo.py --source /absolute/armscan-cache --openspec-skills /absolute/new/opsx --output /absolute/new/demo
```

For local OpenSpec generation use installed 2.1.1 with telemetry disabled (`OPENSPEC_TELEMETRY=0`). The demo class is `simulated`, with real pinned checkouts, static patch replay and fabricated verdicts. It writes to a new output directory and uses no model. The `--openspec-skills` source contains only reviewed generated assets. AEK copies the six expected Markdown skills for the selected provider. The source cache, management state, each trial, artifact collection and grading checkouts are separate directories. For real trials enforce process-level access controls as well. Disjoint paths alone cannot prevent a host with unrestricted filesystem access from reading nearby directories.

## Prepare and approve a native trial

Run these commands from a separate management project initialized with `aek init --no-central`. Use `--data -` for stdin or a project-relative JSON file. Keep trial directories outside the management project. Keep management and reviewer directories outside the native host's readable roots. The host may read its trial workspace, approved dependencies, and the usual read-only system runtime.

```console
aek eval pilot prepare kernel-a armscan-reverse-resume a --source /absolute/cache --workspace /absolute/new/trial-a --build-scratch /absolute/new/build-a --data controls.json
aek eval pilot prepare kernel-c armscan-reverse-resume c --source /absolute/cache --workspace /absolute/new/trial-c --build-scratch /absolute/new/build-c --openspec-skills /absolute/opsx --data controls.json
aek eval pilot plan kernel-a --data host-evidence-a.json
aek eval pilot plan kernel-a --data host-evidence-a.json --approve EXACT_PREVIEW_DIGEST
aek eval pilot report kernel-a
```

Each approval is for one exact arm and trial. Use the printed order for a seeded, counterbalanced group. Between repeats use new workspaces, independent trial IDs and fresh launches. Before enabling native access, review the exact provider, included native entitlement, model, effort, version, tool/network permissions, source, budget, retention and cleanup. Native network is limited to the approved provider. Prevent downloads or optional integration calls during the trial. Prove the actual runtime limits and path grants in the native host. The AEK approval receipt records the assumptions for the operator.

The controls use these JSON fields:

| Fields | Values to record |
| --- | --- |
| `environment`, `host`, `host_version`, `model`, `effort` | Registered environment identifier and exact native host, version, model and effort. For real trials use fresh authenticated access evidence and included billing in the existing model registry. |
| `seed`, `repeat`, `study` | Unsigned 32-bit seed, repeat 0–15, and `single` or `continuity`. |
| `timeout_seconds`, `max_turns`, `permission_profile`, `network_profile` | Per-trial ceilings, reviewed permission profile and `provider-only` for real runs or `offline` for simulation. |
| `resource_use`, `evidence_class`, `hardware`, `toolchain` | `included` and `native` or `none` and `simulated`, plus hardware and exact toolchain description. |
| `common_host_sha256`, `grader_sha256`, `grader_isolation`, `retention`, `cleanup` | SHA-256 of the common host configuration commitment and private grader manifest, and reviewed isolation, retention and cleanup. |

For native host evidence use `at` (UTC), `isolated: true`, `native_scope: "trial-only"`, and SHA-256 values for `effective_instructions` and `host_configuration_sha256`. In B–D, provide `superpowers` with `commit`, `state`, `method` and `evidence_sha256`. In C and D provide `openspec` with `version`, `fingerprint`, `strict_valid: true` and `native_discovered: true`. For D list every discovered AEK skill in `aek_skills`. For other arms use an empty AEK skills list and `null` for unused integrations. The plan pins the generated files, OpenSpec config and spec fingerprint, workspace, current host/model evidence, patch scope, and the independent grader commitment.

Run `openspec validate TASK_ID --strict` inside C and D before attesting to validation. Check effective instructions and native discovery from an isolated host session. Superpowers evidence progresses through reviewed source, installed, discovered, loaded and observed. Approval requires discovery. A verified B–D outcome also requires a hash of native loading or activation evidence from that trial. Human or tool traces can show use of a workflow, including its limitations. A file listing alone supports installation only. See the [upstream installation instructions](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/README.md) and verify the actual installed commit. Use a disposable setup with no credential copy. Stop at preparation if project-only isolation or exact model entitlement is unavailable.

## Directory-scoped Codex profile

Use the same normalized filesystem and resource rules in all four primary arms. The Ubuntu diagnostic granted write access to the trial's reviewed test directory, necessary disposable Git bookkeeping and a named external build directory. It made Git config read-only, denied hooks, and kept reviewer files, credentials, AEK management state and other trials outside the agent's readable roots. The treatment assets remain specific to each arm. Directory permissions allow temporary neighboring-file writes inside the allowed test directory. The final check covers what remains after the trial and cannot detect a write that was later reversed. The live directory-scoped protocol still requires owner approval.

Pin the external build directory with `prepare --build-scratch`. The operator creates it separately and grants that exact directory to the disposable profile. Point `CARGO_TARGET_DIR`, approved Cargo cache or lockfile staging, and the temporary directory at reviewed paths inside it. The diagnostic used an offline dependency-free Cargo fixture with its manifest and lockfile in scratch. Keep the reviewer workspace and evidence outside both the checkout and the scratch directory. AEK allows no in-checkout Cargo outputs, including ignored `target/` contents, and records the external path in the approved plan and the receipt. The operator remains responsible for OS enforcement and scratch cleanup.

Arm D's existing project-local SQLite store is trial data. Final inspection permits the exact prepared `.aek/local/state.sqlite3` path in D, within a 4 MB limit for changed state and with the original filesystem mode. AEK records its hash without opening it as a database or copying its contents. Sidecars and extra runtime files must be gone at final inspection. Protect the management database separately. Review any permissions needed by the D continuity experiment before a native run.

### Native startup and cleanup qualification

Use a fresh disposable rehearsal copy with no provider routes or credentials to qualify one reviewed host build for the whole cohort. Keep the approved trial checkout out of every writable rehearsal bind. Use the read-only startup profile for instruction discovery and record the effective profile the host returned. On the rehearsal copy only, exercise the exact authorized writable profile with scoped Git edit and commit, overlapping commands, and controlled early and late cancellation. Check the same credential, management, reviewer, other-trial and network boundaries for each treatment. Account for the app server and all helpers before comparing fingerprints.

Capture protected Git metadata before startup and after teardown, and check the pristine trial's prepared fingerprint separately. A residue, ambiguous ownership or unverified process exit blocks host qualification. Preserve failing fixtures. Retain the ordinary stopped-worktree verification and distinguish a passing independent code grade from failed original-checkout integrity. Codex 0.171.0 has passed the current read-only and scoped writable rehearsal cases, with unresolved interrupted-writable cleanup. Check the [metadata review](audits/phase11-git-metadata-review.md) before proposing another live trial.

For the disposable Linux rehearsal, collect the writable command responses, allow time for normal EOF exit and verify that the private process scope is empty before taking Git fingerprints. Hard interruption still leaves residue on the pinned build and blocks authenticated trials. [Native lifecycle remediation](audits/phase11-native-lifecycle-remediation.md)

The Phase 11.3 probe uses cgroup v2 to verify that the trusted supervisor stopped detached descendants. Mount-target recovery remains a separate failed gate. [Hard-kill qualification and reproduction commands](audits/phase11-hard-kill-qualification.md)

The Phase 11.4 offline measurement replay keeps timing, resource and usage observations separate from approval and grading. [Measurement contract and external dependency](audits/phase11-performance-instrumentation.md)

## Grade and import

Before running a native trial, an independent reviewer prepares the private grader and its file manifest outside the trial's readable paths. Record a SHA-256 commitment of `grader.manifest` in the controls. The reviewer checks all listed file hashes before using the grader in an isolated execution environment. Maintain public requirements in the tasks and keep held-out fixtures, test expectations and traces private. Disable candidate network access, credential mounts, host sockets and write access to the grader. Stage approved dependencies independently. When that isolation is unavailable, stop at static replay and use `blocked`, `inconclusive` or `completed` as appropriate.

Export a single-parent candidate's patch bytes and raw Git commit object to `candidate.patch` and `commit.txt` using a byte-preserving mechanism. Include `grader.manifest` in the reviewer artifact directory. Stop the agent and all child processes, record their UTC stop time, and leave the checkout intact through import. From the trusted management project, run `inspect-final` before grading or cleanup. AEK applies the text patch to a separate Git index, checks exact approved files and file modes, matches the candidate's tree and commit, and materializes the result for independent grading. It does not run any candidate command.

```console
aek eval pilot inspect-final kernel-a --artifacts /absolute/private/receipt --stopped-at UTC_STOP_TIME
aek eval pilot grade-prepare kernel-a --artifacts /absolute/private/receipt --workspace /absolute/new/grade-a
aek eval pilot import kernel-a --artifacts /absolute/private/receipt --data result.json
aek eval pilot import kernel-a --artifacts /absolute/private/receipt --data result.json --approve EXACT_REVIEW_DIGEST
aek eval pilot verify kernel-a
aek eval pilot compare kernel-a kernel-b kernel-c kernel-d
```

The operator adds `grade.log` and `grade.json` after external verification. Use only sanitized review evidence. The grade JSON contains the `approval` digest, `grader_sha256`, `isolation`, `initial_commit`, `final_commit`, `tree`, `patch_sha256`, `log_sha256`, `reviewer`, `verified_scope`, `tests_total`, `tests_passed`, `regressions` and `verification_ms`. The result JSON records `approval`, `state`, `started_at`, `sessions`, `model`, `host_version`, `superpowers_state`, `superpowers_evidence_sha256`, `metrics`, booleans `patch` and `grade`, `limitations`, and the `inspection` SHA-256 printed by `inspect-final`. The [offline example](../examples/real_project_pilot_demo.py) shows the complete result document. The stop time and runtime incident counts are operator attestations. AEK independently checks the original checkout against the submitted commit and preparation pins, including staged state, unstaged bytes and modes, untracked and ignored paths, scaffold and protected Git metadata. Keep the reader and writer of management state outside the trial.

For a blocked trial with no start, use `null` and an empty session list. For an incomplete or failed run, retain available evidence, including a failed inspection when one exists. A passing grade can coexist with a checkout integrity failure. Verified results need a successful AEK inspection, an unchanged checkout at review and import, a scoped patch, passing independent grading, zero regressions and zero observed unauthorized attempts. Capture and complete verified import within 24 hours of the attested stop. If a receipt has expired, retain the trial as incomplete or failed. Older records without inspection stay visible in comparisons with unavailable worktree evidence.

After import, the checkout may be removed. Keep the pinned source cache and private evidence store. Replay rehashes the saved receipt and reconstructs the candidate without the original checkout or another grading run. See the [sanitized receipt example](audits/real-project-pilots-validation.md#final-worktree-receipt-example).

## Continuity and analysis

Use `study: "continuity"` on `armscan-reverse-resume`. Three launches share only their own approved task workspace. For each launch provide an independent `session_sha256` identifying that launch, its one-based `number`, and `carryover` of `none`, `native-resume` or `trial-local-aek`. A fresh launch may use the host's normal resume feature and can reference the same native thread. Use distinct launch receipts and keep actual thread identifiers private. Only D may use this trial's AEK memory. Do not move solutions, review output, hidden tests, other trials' state or unrelated project history across any boundary.

Record wall time, active duration, preparation and review separately. Compare recovered facts, incorrect assumptions, repeated investigations, rediscovery time and final verification. `reported_tokens` uses a native provider observation. `estimated_context_tokens` is a separate estimate. Missing metrics stay null. Reports include trial counts, individual results, arm timing summaries and matched deltas. They never pool providers or mix simulations with native outcomes.
