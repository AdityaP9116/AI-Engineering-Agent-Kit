# Phase 11.3 hard-kill qualification

**Readiness: blocked.** The pinned Codex build leaves all six synthetic Git metadata paths after abrupt termination in all four treatment fixtures. Stopping all remaining processes leaves those paths in place. The new Linux check verifies when a supervised process scope is empty. The original protected fingerprint is still required before any fresh trial approval. Historical Arm D retains its failed worktree result and separate 17/17 grader result. [Lifecycle evidence](phase11-native-lifecycle-remediation.md) · [Historical metadata review](phase11-git-metadata-review.md)

## Native root cause

In the pinned Linux sandbox, Bubblewrap creates paths on the underlying writable bind so it can mount protected metadata masks at otherwise missing destinations. Codex registers those synthetic targets before spawning the supervised child. The per-UID temporary registry hashes paths and records the owner's PID along with a synthetic or pre-existing marker. Normal cleanup follows a direct-child wait and checks the cooperating owners under a registry lock. A hard stop can skip that cleanup and leave six paths under the fixture's `.git` directory. The archived receipts record `.agents`, `.aws`, `.codex`, `.git`, `hooks` and `info` there. The trigger for the original Arm D occurrence remains unknown. [Pinned launcher, registry and cleanup](https://github.com/openai/codex/blob/ccf9be8cc458bd6b8336fe84d68d8893f2691a5e/codex-rs/linux-sandbox/src/linux_run_main.rs) · [Pinned mount construction](https://github.com/openai/codex/blob/ccf9be8cc458bd6b8336fe84d68d8893f2691a5e/codex-rs/linux-sandbox/src/bwrap.rs)

| Source checked | Commit | Finding |
| --- | --- | --- |
| Pinned `rust-v0.171.0` | `ccf9be8cc458bd6b8336fe84d68d8893f2691a5e` | Reproduced against the pinned Linux executable in prior model-free receipts. |
| Stable `rust-v0.172.0` | `3d86e43b075adeba2193ec5c22ac92f55afd82e6` | Same registration, stale-owner, cleanup, direct supervision and process-active functions. |
| Upstream `main` snapshot | `ebb1ff0e8b490749b86e79610073876606cc6e25` | Same relevant functions. |

The complete `bwrap.rs` blob matched in all three sources. The stable release and sampled main review established no official correction. Their binaries were outside this run. [Stable release](https://github.com/openai/codex/releases/tag/rust-v0.172.0) · [Stable sandbox source](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/linux-sandbox/src/linux_run_main.rs) · [Sampled main source](https://github.com/openai/codex/blob/ebb1ff0e8b490749b86e79610073876606cc6e25/codex-rs/linux-sandbox/src/linux_run_main.rs)

Later registration can prune a dead owner's marker and classify the leftover path as pre-existing. Upstream issue 31599 proposes carrying forward stale ownership. The current PID check cannot establish process lifetime across PID reuse. A path marker cannot establish that today's inode belongs to yesterday's operation. The registry lock coordinates callers sharing that registry, while different temporary roots and unrelated writers can escape this coordination. The gap between checking a target and removing it permits replacement by a genuine object. A parent's death signal and a direct child wait also leave descendant exit unproven. Two archived probes observed both Codex and its synthetic command still alive after the launcher exited. [Upstream issue and discussion](https://github.com/openai/codex/issues/31599)

## Remediation ranking

| Rank | Approach | Security, reliability and cost |
| --- | --- | --- |
| 1 | Reviewed upstream correction | Prefer private backing for mask destinations if the native design can preserve original write grants and mask semantics. Avoiding writes to the approved checkout removes the stale-object reclamation hazard. One maintained Linux implementation reduces patch drift. Requires a released candidate and real qualification. |
| 2 | Pinned native patch | Same architectural preference if upstream has no correction. Pin the source and Bubblewrap, record the build recipe and executable hashes, and measure the chosen mount strategy. Carries local review, cross-kernel compatibility, rebuild and requalification costs. |
| 3 | External lifecycle supervision | Qualifies descendant exit on Linux with the existing service manager and a read-only observer. Low measured observation overhead. Service teardown cannot remove already persistent mount targets. |
| 4 | AEK-managed filesystem recovery | AEK observes residue after the native writer and lacks native creation provenance. Avoid deleting from the trial checkout, including paths that resemble known placeholders. |

A recovery-based native candidate would need to prove creation and ownership of the exact target and parent, persist a process-lifetime identity across a crash, and coordinate active owners through the final operation. A boot ID and start time can separate persisted PID lifetimes. A directory descriptor anchors a parent across renames, and device, inode and change time improve target identity. An ordinary stat followed by unlink still permits target replacement. Symlinks, ancestor replacement, a live owner in a different registry, and a crash between creating the target and persisting ownership require explicit handling. If ownership or safe removal cannot be established, preserve the object and fail that run. A narrowly scoped patch should begin in native mask placement or native creation itself. Adopting stale path markers without that proof is unsafe.

## Qualification matrix

These are verified archived Codex observations. The new process-scope test below uses synthetic processes under the same Linux kernel and is independent of Codex, the four treatments and the approved grader.

| Model-free case | A | B | C | D |
| --- | --- | --- | --- | --- |
| Read-only thread startup, normal writable execution and graceful EOF | Pass | Pass | Pass | Pass |
| Interrupt the writable sandbox helper with SIGTERM | Pass | Pass | Pass | Pass |
| Interrupt the writable sandbox helper with SIGKILL | Fail, six paths | Fail, six paths | Fail, six paths | Fail, six paths |
| Successful command after SIGKILL | Residue persisted | Residue persisted | No equivalent replay | Residue persisted |
| Observed descendants alive after launcher exit in a hard-stop probe | Not observed in recorded case | Two | Two | Not observed in recorded case |
| Overlapping commands, interrupt one owner | Unqualified | Unqualified | Unqualified | Sibling completed. TERM cleaned up, KILL left six paths. |
| Genuine pre-existing hook and denied file/socket probes | Pass | Unqualified | Unqualified | Pass |

B and C repeated hard interruption in independent fixtures. Repeated interruptions against the same trial root and replacement/symlink races around native target deletion remain candidate qualification cases. The archived normal-case teardown interval was 4.978–5.077 s after stdin closure. Those receipts do not record comparable native startup and command execution times. Recovery time on the pinned build is unmeasured because residue persisted after a later command. [Archived scenarios, runtime hashes and receipt commitments](phase11-native-lifecycle-remediation.md)

For any future native candidate, use each treatment against a fresh disposable checkout. Run read-only startup, allowed writes and Git operations, graceful shutdown, TERM, KILL, overlapping owners with each exit order, repeated interruption, and a subsequent launch. Capture a fingerprint and process population after the forced stop, then separately after a subsequent launch. A later matching fingerprint cannot satisfy the immediate integrity gate. Include genuine empty and nonempty files and directories, symlinks, renamed or replaced ancestors and targets, interrupted registration, stale lifetime identifiers, and two cooperating and separately registered writers. Check denied file and socket paths and allowed scratch/build operations. Record independent startup, command, teardown and recovery durations per fixture with monotonic timestamps. Preserve all failed fixtures until evidence capture.

## New Linux process-scope verification

Bind the exact private, previously populated cgroup published by the trusted supervisor. The observer opens it without following symlinks, keeps a directory descriptor, and compares its identity against the current registered path on every observation. It reads the hierarchical `populated` value from `cgroup.events`. A terminated leader, missing or replaced scope, malformed event data, or unsupported runtime cannot authorize checkout inspection. The supervisor owns admission, shutdown and scope lifetime. It must stop new admission before accepting an empty snapshot and retain the scope until that observation succeeds. The observer never signals processes or deletes files. [Linux cgroup v2 events](https://docs.kernel.org/admin-guide/cgroup-v2.html#un-populated-notification)

The opt-in probe starts a disposable service in a dedicated slice and checks the launcher and worker's exact service membership with pidfds open before signaling. Each detached worker survived its launcher and kept the hierarchical scope populated. Stopping the service terminated the worker and let the previously bound scope report empty. Fresh observations could not bind the now-empty slice. Run with an existing Ubuntu cgroup v2 user service manager and the locked development environment.

The filesystem regression seeds a legitimate empty file and empty directory before observation, then adds synthetic residue. The existing gate rejects the hard stop and mutated fingerprint after the process scope empties. A symlink then makes metadata unverified. The file, directory, symlink, its destination and the residue all remain in place.

```sh
AEK_TEST_USER_CGROUP=1 uv run --locked pytest -q -s tests/test_native_process_scope.py
```

| Synthetic case | Service start to ready | Launcher stop | Service stop to verified scope empty | Mean observation, 100 reads |
| --- | ---: | ---: | ---: | ---: |
| Normal exit | 176.11 ms | 10.06 ms | 10.30 ms | 28.71 µs |
| TERM | 197.87 ms | 0.77 ms | 12.74 ms | 24.36 µs |
| KILL | 135.60 ms | 0.80 ms | 8.57 ms | 24.97 µs |
| KILL, fresh repeat | 187.51 ms | 0.77 ms | 8.47 ms | 25.68 µs |

These measurements are from single trials in a focused run on Ubuntu WSL2 kernel `6.6.87.2-microsoft-standard-WSL2`. A rerun while the full suites were active measured 8.59–65.12 ms from service stop to verified emptiness and 25.57–28.65 µs per observation. The mean observation includes path resolution and descriptor reads. The timings characterize the synthetic supervisor probe and exclude model or mount-recovery time.

The final focused run passed 38 Ubuntu checks, including all four opt-in service tests. Windows passed 22 with 16 Linux-only skips. Ruff, both evaluation commands, the source and wheel builds, and strict OpenSpec passed locally. The comprehensive level-two command verified nine fixture trials. [Checkpoint CI](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/actions/runs/45525570500) also passed its six Windows and Ubuntu jobs before the merge of [PR #16](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/pull/16).

## Evidence custody and next gate

Reverified all 106 sealed historical files against their two manifests and rechecked all five cited native lifecycle receipts against their published hashes. Authenticated trials remain blocked pending a reviewed candidate that passes the native matrix on the exact host. Existing independent grading, exact trial approval and resource requirements still apply.
