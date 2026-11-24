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

## Final-worktree hardening

The follow-up started from merged main `60681ef9bf86c177986a63d13343d07005d7233b`. The earlier disposable four-arm diagnostic showed that a valid in-scope commit could pass both import and static replay with a staged, unstaged, untracked or ignored change left in the original checkout. The original workspace was checked at plan approval. Import only replayed the submitted patch.

Verified import now requires an AEK-generated receipt for the stopped checkout. The inspector binds the approved starter, exact candidate and worktree identity. It independently checks the index, file bytes and modes, complete path inventory and protected scaffolding and Git metadata. It uses the original Git index as data in a separate replay repository. The verified import rechecks the stopped checkout and records the receipt by SHA-256. Failed or incomplete trials retain available evidence and appear in comparisons with their integrity status and grade reported separately. Historical records without a receipt still replay and report unavailable checkout evidence.

The regression suite covers all four original dirty-checkout cases, protected scaffold and Git changes, a missing final object, edited candidate bytes, hidden index flags, links, file modes, scratch separation, missing, stale and tampered receipts, changes between result preview and acceptance, and replay after cleanup. The D runtime state test verifies the exact SQLite path allowance and rejects extra files in its directory.

### Repeated model-free isolation probe

Four fresh Ubuntu WSL2 profiles used Codex CLI `0.171.0` (SHA-256 `b76a027d6b210f9a8da7aaf321dd235c700f0ef7a794d4a5314b9af6c134f0f0`), Git 2.43.0 and Rust/Cargo 1.99.1. Within this run the normalized permission rules matched across A–D (SHA-256 `5fcdf118b059631ce3dcc38dcbdd134de0c087fe9c129f5e99b4cbc6f6678ef3`). Network was disabled. A discovered 0 treatment skills, B 15 Superpowers, C 15 Superpowers plus 6 OpenSpec, and D those 21 plus 23 AEK. No authenticated agent turn ran.

Each profile exited 0 after approved reads, writes, Git operations and one offline Rust test. The Rust manifest, lockfile, target and temporary outputs stayed in external scratch. Read and write probes for other trial workspaces, synthetic reviewer fixtures, credentials and management state failed. Git config remained read-only, hooks and protected metadata sentinels remained denied, and the external public sentinel was read-only. Each arm could edit and restore a neighboring test file within the writable test directory. The exact-file configuration remains unqualified on this Codex build. Directory-scoped writing cannot enforce single-file writes during execution, and a final snapshot cannot detect a reverted edit.

An independent synthetic grader reconstructed each scoped commit and checked candidate bytes as data in a separate rootless jail with a private mount and network namespace, no host mounts, zero capabilities and a cleared environment. All four cases passed and the controlled wrong result was rejected. This verifies the synthetic boundary and leaves execution of untrusted Rust candidates with the private ArmScan grader pending.

### Final-worktree receipt example

An excerpt of a passing offline receipt follows. Identifiers and digests appear as placeholders. AEK stores the full JSON as `final-worktree.json` alongside patch and grader evidence on import. Set result `inspection` to the `sha256` returned by `inspect-final`.

```json
{
  "inspector_version": 1,
  "trial": "demo-a",
  "approval": "<approved plan SHA-256>",
  "starter": "183044043dea278f2c08f7f4f2ec07211738aa96",
  "candidate": {
    "final_commit": "<candidate Git commit>",
    "tree": "<candidate Git tree>",
    "changed_files": ["kernel/arm-scan-core/tests/property.rs"],
    "patch_sha256": "<patch SHA-256>",
    "commit_sha256": "<commit object SHA-256>"
  },
  "workspace": "/disposable/trial-a",
  "stop_evidence": "operator-attested",
  "stopped_at": "2026-11-23T18:00:00+00:00",
  "inspected_at": "2026-11-23T18:00:03+00:00",
  "output_exceptions": {
    "in_checkout": [],
    "external_build_scratch": "/disposable/build-a",
    "trial_local_state": null
  },
  "status": "passed",
  "reason": null,
  "observations": {
    "index": "matches-candidate",
    "staged_changes": 0,
    "unstaged_changes": 0,
    "unexpected_untracked_or_ignored": 0,
    "git_metadata_sha256": "<Git metadata SHA-256>",
    "worktree_sha256": "<worktree SHA-256>"
  },
  "sha256": "<receipt SHA-256>"
}
```

### Hardening validation

| Check | Windows x86-64, Python 3.14.7 | Ubuntu WSL2 x86-64, Python 3.12.3 |
| --- | --- | --- |
| Regression suite | 247 passed, 9 skipped across six shards | 254 passed, 2 skipped |
| Focused pilot suite | 23 passed, 3 skipped | 26 passed |
| Four-arm CLI simulation on the pinned ArmScan checkout | Four passing worktree receipts, two fabricated failed grades, two fabricated passing grades, and four matched contrasts | Same |
| Ruff | Passed | Passed |
| Offline evaluations | Six legacy, 19 comprehensive and 12/12 controlled faults detected. 44 artifacts rehashed. | Same |
| Offline builds | Wheel and source distribution | Wheel and source distribution |
| Strict OpenSpec 2.1.1 | 14 changes passed | Existing local OpenSpec CLI unavailable. The GitHub Ubuntu Python 3.12 job covers strict validation. |

The Windows pilot skips were POSIX mode changes and local hard-link and symlink creation. Ubuntu ran all three adversarial cases. The CLI simulation used committed source patches and recorded grades as fixtures. It issued zero provider requests. The local and GitHub checks exercise separate environments. The [review-branch Verify workflow](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/actions?query=branch%3Apilot-final-worktree-integrity) reports all six Windows and Ubuntu Python 3.11–3.13 jobs.

## Remaining live prerequisites

No authenticated native arms or continuity trials ran. Arm A also requires owner review and authorized merge of this fix, separate approval of the live directory-scoped protocol, current qualification of the exact trial profile and aggregate resource controls, and approval of the exact trial preview after all prerequisites pass. Verify access and included billing for the proposed `gpt-6.2-sol` at medium effort in fresh native observations. Confirm project-only permissions and network policy, the reviewed Superpowers plugin in B–D, and the six pinned OpenSpec assets in C/D. Choose and review a grading isolation environment with locked Rust dependencies and a pinned CPU PyTorch environment for MRI. PyTorch was unavailable in the default Ubuntu Python. Do not execute candidate code in the AEK process or give it provider credentials, grader data, host sockets or unrestricted mounts. Approve a single exact calibration digest before manually starting any trial. Keep Claude pending until its executable, authentication and entitlement can be verified. A hardware or robotics extension requires a reviewed source and available toolchain. See [commands and evidence requirements](../real-project-pilots.md) and the [pending study results](../real-project-pilots-study.md).
