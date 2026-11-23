# Phase 11 validation audit

## Baseline and scope

Started from merged AEK main `6d8bd9671eb5f945b6639634f478b36babaa45f1` after reviewing PR #12 and the living roadmap. The Phase 11 branch uses a separate worktree. The starting Windows suite ran on Python 3.14.7 and passed 224 tests with 6 skipped. Ubuntu/WSL Python 3.12.3 passed 228 with 2 skipped. Both hosts are x86-64. There was no Arm64 or Graviton measurement.

The three reviewed tasks use the MIT licensed [ArmScan revision `183044043dea278f2c08f7f4f2ec07211738aa96`](https://github.com/AdityaP9116/Arm-Scan/tree/183044043dea278f2c08f7f4f2ec07211738aa96). Inspected the scalar recurrence, Rust parallel estimator and integration tests, the MRI posterior sampling code, and the phase-D pipeline. The source was acquired into a separate local cache. Prepared trials receive only the pinned commit and its tree and preserve upstream project instructions. No ArmScan branch was updated.

## Model-free checks

- Prepared A–D in disposable ArmScan checkouts on Windows and Ubuntu and prepared the second kernel task and MRI mask task. A and B shared only the public task scaffolding during simulation, C added OpenSpec, and D added AEK. B's Superpowers treatment requires native installation and discovery evidence at real-trial approval.
- The four-arm simulation replayed an innocuous scoped patch per arm and retained two manufactured failures and two manufactured successes. It produced an ordered comparison with four trial records and four matched contrasts. All token fields were unreported. No candidate ran and these outcomes have no effectiveness interpretation.
- Regression fixtures exercised Git replace-ref isolation, mismatched or out-of-scope patches, a wrong parent and tree, changed grader content and log, approval digest mismatch, stale and missing host evidence, OpenSpec fingerprints, provider model controls, isolated starter paths, cross-session receipts and incompatible comparisons.
- Each candidate's static replay checks its exact parent, patch scope, mode, tree, commit object and stored artifact hashes. The content-addressed private grader manifest is checked against the commitment. Grading result and isolation remain reviewer attestations, with no implied execution in AEK.
- Reviewer-only task procedures and calibration checks were prepared separately from the Git repository and the trial workspaces. The private Rust and MRI checks have not been executed or accepted as evidence.

## Native observations

| Evidence | Windows | Ubuntu/WSL |
| --- | --- | --- |
| Existing Codex CLI | `0.171.0-alpha.13`, native login reported | `0.171.0`, native login reported |
| Existing Claude Code CLI | Unavailable on the test path | Unavailable on the test path |
| Codex native `skills/list` from disposable config | A/B 0 AEK and 0 OpenSpec. C 6 OpenSpec. D 6 OpenSpec and 23 AEK skills. Zero parse errors. | Same counts and zero parse errors. |
| OpenSpec | Existing 2.1.1 created native project-local Codex and Claude skill files. All 13 repository changes and the four generated pilot specs passed strict validation. | The same generated project-local assets were visible to Ubuntu Codex. A Linux OpenSpec CLI was unavailable locally. |
| Superpowers | Reviewed official upstream docs and source pin for v7.0.2. Current trial activation pending. | Reviewed the same pin. Current trial activation pending. |

Prior [Phase 4 validation](skill-management-validation.md) observed installation and discovery of the same [Superpowers v7.0.2 commit](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7) with older disposable Codex observations. The Phase 11 discovery control used no Superpowers install. A Windows re-probe of the retained development marketplace profile found its pinned source but no discoverable Superpowers skills. The earlier Ubuntu temporary profile was unavailable for re-probe. Upstream documents native marketplace installation for [Codex and Claude Code](https://github.com/obra/superpowers/blob/22f0b463e7a5e579904dd6211a520321035526f7/README.md). The pinned Codex manifest exposes skills without a startup hook. The Claude manifest uses a session-start hook to load the introductory skill. Review native startup and permissions, disable unauthorized delegation in the experiment, and separately record discovery, loading and observed workflow behavior. This audit records no loaded or behavioral Superpowers evidence.

Native Codex login status is separate from entitlement to a specific model and reasoning setting. No credentials were copied into temporary profiles. The discovery command used app-server metadata only, with no turn or agent launch. No tracked files include credentials, sessions, grader artifacts or hidden tests.

## Final regression, build and OpenSpec validation

| Check | Windows | Ubuntu/WSL |
| --- | --- | --- |
| Full regression after Phase 11 | 231 passed, 6 skipped across six shards | 235 passed, 2 skipped |
| Focused pilot regression | 7 passed | 7 passed |
| Ruff | Passed | Passed |
| Six legacy evaluations, 19 comprehensive cases, 12 controlled faults | 6 legacy, 19 comprehensive and 12/12 detected. 44 artifact hashes verified. | 6 legacy, 19 comprehensive and 12/12 detected. 44 artifact hashes verified. |
| Offline package builds | Wheel and source distribution built | Wheel and source distribution built |
| OpenSpec 2.1.1 | All 13 changes passed strict validation | Native executable unavailable locally |

## Remaining live prerequisites

No authenticated native arms or continuity trials ran. Name and verify the exact model, effort and included billing in fresh per-host observations. Confirm project-only permissions and network policy, the reviewed Superpowers plugin in B–D, and the six pinned OpenSpec assets in C/D. Choose and review a grading isolation environment with locked Rust dependencies and a pinned CPU PyTorch environment for MRI. PyTorch was unavailable in the default Ubuntu Python. Do not execute candidate code in the AEK process or give it provider credentials, grader data, host sockets or unrestricted mounts. Approve a single exact calibration digest before manually starting any trial. Keep Claude pending until its executable, authentication and entitlement can be verified. A hardware or robotics extension requires a reviewed source and available toolchain. See [commands and evidence requirements](../real-project-pilots.md) and the [pending study results](../real-project-pilots-study.md).
