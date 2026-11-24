# Phase 11 protected Git metadata review

The observed files and directories are consistent with native Codex 0.171.0 preparing Bubblewrap mount targets under the writable Git root. Source and trace evidence identify the creation mechanism. The precise native subprocess that failed to remove the entries during the completed Arm D turn was never recorded. Keep the failed Arm D receipt and the original checkout in evidence custody.

## What the retained records establish

| Observation | Evidence |
| --- | --- |
| Arm A’s original preparation was clean. The six entries appeared after native `thread/start` was sent and before its acknowledgment. | The saved Arm A startup report, inotify phase trace and Bubblewrap process-role trace show the affected paths. |
| The Arm A disposable-startup correction protected the actual checkout during rehearsal. A legitimate scoped commit on the disposable copy preserved its protected fingerprint. | The fresh-startup receipt and scoped Git canary passed. A, B and C later passed final inspection. |
| The completed Arm D retry passed the protected fingerprint gate immediately before turn submission. | The permission-profile and pre-turn approval receipts bind the exact checkout. |
| Arm D retained two zero-byte mode-0444 files, `.git/hooks` and `.git/info`, and four empty directories, `.git/.git`, `.git/.agents`, `.git/.aws`, and `.git/.codex`. | The stopped checkout is compared against its exact hash-matching prepared copy in `git-metadata-delta.json`. No pinned files were removed or modified. |
| The new entries’ recorded mtimes were 11.180–11.188 seconds after turn submission. The first observed agent tool started at 17.989 seconds. | The native event clock and the filesystem wall timestamps were aligned to the recorded attempt. This ordering locates the change before the first observed agent tool and does not identify a PID or prove a particular cancellation. |
| The Arm D patch changed only the allowed test file. Independent replay and 17 Rust checks passed. The original checkout failed final inspection and AEK preserved the result as failed. | The failed inspection, import and independent grade bind the exact patch and original checkout as distinct evidence. |

The original Arm D attempt was blocked before turn submission for a different reason. Its logs show fifteen relay capacity rejections during the unsuccessful included-usage lookup. The retained JSON-RPC error did not expose a provider HTTP status. The account allowance at that earlier point is unknown.

## Native mechanism and hypothesis ranking

Codex adds protected-name masks below writable roots. Missing standard metadata names use read-only empty directory mounts, and other missing protected subpaths use empty bind-data files. Bubblewrap needs a target below the underlying writable bind. A private mount namespace isolates the mounts, while creating a path on a shared backing filesystem still changes that filesystem. Codex registers synthetic targets and runs cleanup from a supervising process after waiting for the child. A supervisor interrupted before cleanup can leave a target behind. Subsequent registration checks whether an existing target still has an active synthetic owner. Once the ownership record is gone or stale, the target can be preserved as pre-existing. [Pinned mask implementation](https://github.com/openai/codex/blob/rust-v0.171.0/codex-rs/linux-sandbox/src/bwrap.rs#L1091) · [Pinned supervisor and cleanup implementation](https://github.com/openai/codex/blob/rust-v0.171.0/codex-rs/linux-sandbox/src/linux_run_main.rs#L649) · [Upstream orphaned-target report](https://github.com/openai/codex/issues/31599)

| Rank | Explanation | Evidence and remaining uncertainty |
| --- | --- | --- |
| 1 | Bubblewrap creates the six mount targets. | Strong. Exact path/type pairings, original inotify events, sampled arguments and pinned code agree. The completed Arm D turn has no syscall trace. |
| 2 | The owner exits, is cancelled or fails to reclaim targets. | Strong as a mechanism. Original sequential controls often cleaned successfully. The pinned supervisor makes cleanup conditional on reaching its post-wait path, and upstream records persistence after a hard kill. Historical Arm D had an orderly app-server exit, which leaves an earlier helper interruption or ownership transition open. |
| 3 | Overlapping or nested startup uses different lifetimes or target ownership. | Plausible. Mount targets exist during native instruction loading and during command execution. One earlier parallel reproduction returned a missing-mount-source error. A single overlapping control alone cannot attribute the Arm D failure. |
| 4 | Directory-scoped writes and backing filesystem identity make the problem observable. | Supported as a condition. Temporary mounts are namespaced, but the underlying workspace was writable at mount setup. The read-only startup profile is a useful control. |
| 5 | Full AEK is necessary, or an unrelated outside process created the paths. | Weak. The same signature occurred in plain Codex before AEK treatment. Arm D shows the failure before its first observed tool. Exact exit and cleanup ownership remain unresolved, so the available timing cannot categorically exclude an earlier launcher or native helper interaction. |

The earlier exact-file `ENOTDIR` issue explains why the trial used directory roots. It is a separate failure from spilled mount targets under a valid writable directory. [Exact-file issue](https://github.com/openai/codex/issues/52985)

### Supplemental synthetic observations

A bounded model-free diagnostic was already started under the preceding directive. Its fixtures, captured evidence and probe were retained separately from this documentation branch. It made zero account or turn RPCs. Plain startup on an empty fixture and a plain Git fixture retained no protected changes in their recorded final snapshots. All four treatment-shaped fixtures reached writable `thread/start` and still had all six targets at their recorded exit snapshots. D’s read-only startup returned clean. In controlled cancellation, SIGTERM returned 143 and restored the protected fingerprint. SIGKILL of the registered supervisor returned 137 in A and D, left all six entries and a later plain command did not remove them. The overlapping D/SIGTERM control restored its fingerprint. One partial app-server initialization sample raced the fingerprint read, so its cleanup outcome remains unclassified. These are single fixtures per cell. A read of the preserved fixture directories after the service exited found six directories with all six targets still present, the same count implied by the recorded startup and kill snapshots. The exact historical Arm D cleanup operation and signal remain unobserved. Treatment discovery from this exploratory harness is excluded because one filename-based counter also matched OpenSpec paths.

The retained supplemental trace SHA-256 is `f5336e9bb1ab19cf4dd88ed7b2a86bd74a42a7463541a2f495b6f0c50b9ea07b`. Its disposable probe SHA-256 is `d77956778881256e16738e69e6fafe8e31b8b7398d09d33076e9185278be74e3`. Neither is part of the proposed trial launcher.

## Decision and recommendations

1. Keep the existing disposable-checkout rehearsal and read-only instruction-loading profile. Reproduce the baseline before a future trial, then verify the original stopped checkout through AEK. This prevents rehearsal contamination and still leaves native in-turn cleanup as an open qualification requirement.
2. Test an orderly drain using existing lifecycle controls on synthetic fixtures. Prefer normal completion of startup and native helpers within the existing deadline, then verify teardown and the exact protected fingerprint. If the deadline or a hard kill interrupts ownership, retain the original failed checkout and receipt. A trial with remaining entries fails the same gate.
3. Qualify an upstream lifecycle correction only after reviewing its source and exact executable. Prefer a correction that keeps first creation on disposable backing storage or safely tracks ownership through failure, without allowing protected metadata access. Apply the same version and rules to all arms in a new cohort. A later version number alone is insufficient.
4. Do not use post-run deletion, exclusion lists or treatment-specific exceptions as a release gate. Pre-creating mount targets changes the approved baseline and can mask future regressions, so it is not recommended for this protocol. Retain the current independent replay path for code-quality grading when the original integrity check fails.

**Decision record.** Keep the accepted Git model and permission boundaries fixed. Recommend regression qualification of the smallest upstream or lifecycle correction before proposing a new trial. Reversal is to retain the current read-only startup preflight, stop before authenticated execution and continue recording failures under the existing checks. This review adds no launcher, permission, authentication, network or grader change.

## Proposed regression matrix

| Test | Evidence required |
| --- | --- |
| Fresh empty directory, Git repository and synthetic ArmScan-shaped tree across A–D | Profile and binary hashes, retained inotify events, strict AEK fingerprint before and after, exact treatment discovery and zero authenticated RPCs. |
| Normal exit, partial startup, graceful cancellation, hard cancellation and two overlapping helpers | Target create/delete timeline, sanitized process PID/parent and mount namespace, target owner and exit status. Read fingerprint only after bounded teardown. Any leftover triggers a failed fixture. |
| Existing legitimate Git metadata and separately isolated test targets | Existing inodes and contents preserved, no broadened reads or writes, and no cleanup of fixtures that were not registered as synthetic. |
| Permitted edit and scoped commit in a fresh sandbox | Validate one-file diff, parent, objects and unmodified protected metadata. Keep the independent reviewer outside the tool boundary. |
| Unexpected empty metadata, uncommitted change or unexpected untracked file | Confirm ordinary AEK rejects the original checkout and distinguishes failed integrity from the grade of an independently replayed patch. |
| Boundary checks on the same candidate host | Deny synthetic credential, reviewer, management and other-trial files and sockets. Confirm unchanged allowlist, resource ceilings, protected Git permissions and zero model calls. |

## Provenance

Reviewed AEK `611798b55bfe65bae6a2e1c2a86eeefbaffb5dc8` and ArmScan `183044043dea278f2c08f7f4f2ec07211738aa96`. The GitHub main references matched these commits when checked. The reviewed Codex release tag resolves to `ccf9be8cc458bd6b8336fe84d68d8893f2691a5e`. The supplemental model-free tests ran on Ubuntu under WSL2 kernel `6.6.87.2-microsoft-standard-WSL2`. The installed trial binary SHA-256 was `b76a027d6b210f9a8da7aaf321dd235c700f0ef7a794d4a5314b9af6c134f0f0`. The distinct local ArmScan source cache held the pinned Git objects with a staged-deletion worktree. It was left in its existing state and read through Git objects where source verification was needed. The 12 previously sealed Arm A files and the 94 study evidence files verified byte for byte. The raw native, qualification and supplemental artifacts remain in local operator custody. [AEK baseline](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/commit/611798b55bfe65bae6a2e1c2a86eeefbaffb5dc8) · [ArmScan starter](https://github.com/AdityaP9116/Arm-Scan/commit/183044043dea278f2c08f7f4f2ec07211738aa96)
