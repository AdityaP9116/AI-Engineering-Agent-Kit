# Environment coordination validation

Phase 3 starts from `780384d740d4551b6b6dd3ea7716ddca20823cfb`, the merged Phase 2 baseline. The tested Phase 3 implementation is `4cf381bb4d02a5fd55d4fc2a44bff2a523f49f48`. The Windows baseline run had 77 test passes and three skips. The issue and roadmap used for this change are [issue #2](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/issues/2) and [issue #3](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/issues/3).

## Four-environment compatibility

| Host | Native executable | Generated AEK instructions and skills | Native tool execution |
|---|---|---|---|
| Codex on Windows 11 | Callable, `0.169.0-alpha.11.1` | Temporary app-server inventory discovered 16 enabled AEK skills with zero parse errors | Local stdio Serena registration, read-only discovery, definition and reference through the app server |
| Codex in Ubuntu 24.04.4 LTS under WSL2 | Callable, `0.171.0` | Temporary app-server inventory discovered 16 enabled AEK skills with zero parse errors | Local stdio Serena registration and all four permitted symbolic reads advertised. Definition and reference calls recovered `kernel.py` and `wrapper.py` in AEK. |
| Claude Code on Windows 11 | CLI absent from PATH | `CLAUDE.md` import and canonical project skill generation verified by fixtures | Requires a supported Claude Code installation and native authentication |
| Claude Code in Ubuntu 24.04.4 LTS under WSL2 | CLI absent from PATH | Same generated adapter and Serena MCP configuration tested by fixtures | Requires a Linux-native Claude Code installation and native authentication |

Both worktree handoffs were followed by deterministic fixture edits. The working native Codex app-server paths exercised skill discovery and MCP execution in separate temporary repositories. Model-driven activation and model-generated implementation were outside the tests. No provider inference, cross-host automated dispatch, or global host configuration change occurred.

## Host inventory

Final observations were recorded at 21:10:25 UTC on Windows and 21:10:27 UTC on Ubuntu on November 21, 2026. `aek environments discover` emits the precise UTC time and executable paths in the local observation. The path entries below use conventional home-directory descriptions for private checkout and tool directories.

| Component | Windows | Ubuntu / WSL2 |
|---|---|---|
| OS and architecture | Windows 11 build `10.0.26200`, x86-64 | Ubuntu 24.04.4 LTS, kernel `6.6.87.2-microsoft-standard-WSL2`, x86-64 |
| WSL inventory | Ubuntu running. Docker Desktop distribution stopped during inspection. | Native Linux observations collected independently inside Ubuntu. |
| Git | 2.51.2.windows.1, `Program Files/Git/cmd/git.exe` | 2.43.0, `/usr/bin/git` |
| Python / uv | 3.14.7 in the locked AEK environment, uv 0.12.6 under the user-local bin | 3.12.3, `/usr/bin/python3`, uv 0.13.6 under the user-local bin |
| Node / npm | Node 24.11.0 and npm 11.8.0 under Program Files. npm's shell wrapper was excluded by automatic probing and checked explicitly. | Linux-native Node absent from PATH. The Windows-mounted npm wrapper was excluded. |
| C/C++ and Rust | GCC 15.2.0 from MSYS2 UCRT64. Rust 1.97.0 from the user Cargo bin. MSVC, clang and nvcc absent from PATH. | GCC 13.3.0 and clang 21.1.8 from `/usr/bin`. Rust 1.99.1 from the user Cargo bin. nvcc absent from PATH. |
| Docker | Docker client 29.9.2 present. Engine readiness outside this check. | Windows-mounted Docker client excluded. Linux daemon readiness unverified. |
| Language servers | Serena Python tool ran. Rust analyzer launcher present, working Rust language server unverified. | Serena Python tool ran. Rust analyzer shim probe was blocked. clangd and standalone Pyright absent from PATH. |
| GPU and CPU/RAM | NVIDIA RTX 5070 Laptop, compute 12.0, 8,151 MiB GPU memory, driver 592.15. 32 logical CPUs and 32,491 MiB visible RAM. | Same GPU characteristics and driver. 32 logical CPUs and 15,850 MiB visible RAM under WSL. |

The fixture registered both OS observations in one operator-declared physical resource group. Matching GPU observations were evidence of a shared device in this setup. Routing does not sum the two snapshots or treat a driver probe as a working CUDA compiler. Windows NVIDIA discovery initially failed under the stripped subprocess environment. Forwarding only the required Windows platform-folder variables allowed its hardware query. A diagnostic run with incomplete platform variables left a Windows cache in the checkout. The cache was moved outside the repository. Discovery now runs tool probes in isolated temporary directories and the final rerun left the checkout clean. Credential names are checked for presence only.

## Integration inventory

- **Graphify 0.9.114, Serena 2.1.0.** Reused the pinned Windows installations. With approval, installed the same releases into a temporary Ubuntu tool directory. Ubuntu's two live tests passed. They exercised graph creation, reuse, direct dependency and impact lookup, dirty source invalidation, and Serena's Python symbol evidence. Both native Codex app servers used the generated restricted Serena context and returned definition and reference results.
- **OpenSpec 2.1.1.** The workspace-local Windows CLI validated `environment-coordination` with `--strict`. AEK's wrapper verified the approved fingerprint. The Windows npm command wrapper was invoked for this explicit validation. An Ubuntu OpenSpec executable was absent from PATH.
- **Notion REST and MCP.** Existing project registration, private Store, authorization and live Phase 1 evidence were preserved. Phase 3 regression tests exercised fixtures. Authenticated Notion calls and native MCP activation were outside this run. [Phase 1 audit](notion-v2-live-validation.md)
- **Superpowers.** The repository treats it as an optional companion. Neither host had a named Superpowers cache or manual skill marker in the inspected Codex paths. The official Codex catalog and Claude marketplace paths were reviewed. Native discovery, activation and instruction coexistence were unverified. The temporary host runs used the AEK skill set. Superpowers requires host-specific approval and installation before a live coexistence trial. [Official setup](https://github.com/obra/superpowers#installation)
- **Worktrunk.** Upstream documents Linux and Windows setup, optional shell integration and hooks, explicit agent commands and worktree/branch cleanup. Windows Terminal owns the unqualified `wt` alias here. The AEK probe recognizes Windows Worktrunk through `git-wt`. No Worktrunk executable was available for live tests. Native Git supplied all workspace functionality in the demonstration. [Upstream Worktrunk](https://github.com/max-sixty/worktrunk)
- **AEK skills.** The canonical library now has 22 skills across the shared and profile-specific sets. The default generated project has 16. Both provider adapters preserve the readonly and manual approval boundaries. Previously generated unchanged skill files are accepted for an additive install.

## Live Windows and Ubuntu rehearsal

1. Created a disposable Windows repository and an independent Linux-native Ubuntu repository. Both had the same synthetic identity and exact base `90b7d8bb6497321d702fd5c1e329ed500673742b`. Registered both real observations in the Windows primary Store.
2. Routed the Windows/GCC request to Windows and the Linux/Clang request to Ubuntu. Approved one primary and one independent specialist through the exact plan digests. Exported the Ubuntu assignment and adopted it on its target OS.
3. Verified `wslpath` translation of the separate Windows checkout with a round trip and Git identity check. AEK classified the translated path as a shared Windows mount and declined writable delegation there.
4. Prepared `aek/windows` and `aek/ubuntu` from the approved base in separate worktrees. Previewed and acknowledged each structured handoff. Deterministic fixture actions produced commits `7318c947c0a355fd47205b7994e32755424a9bc4` and `7204770c7715aa240f57f51e07a03315828b891b`, changing only their approved files.
5. Both source checkouts retained their base revision and original file contents. Cleanup blocked while each task worktree held a deliberately added untracked file. After that fixture file was removed and the cleanup digest approved, Git removed each clean worktree and retained its task branch.
6. Transferred the verified Ubuntu report and its Git commit through a local bundle. The Windows primary imported the report, recalculated the diff and ancestry against the original approval and recorded independent verification. No branch was merged.

Use [the demonstration script](../../examples/environment_coordination_demo.py) from installed AEK source with `seed CHECKOUT windows` and `seed CHECKOUT ubuntu` in the respective shells. Save the two outputs as UTF-8 JSON and run `route WINDOWS_CHECKOUT WINDOWS_OBSERVATION UBUNTU_OBSERVATION`. Apply the Windows packet with `apply WINDOWS_CHECKOUT windows` and the exported Ubuntu packet with `apply UBUNTU_CHECKOUT ubuntu PACKETS_FILE`. To reproduce result transfer, export `delegate report ubuntu` in Ubuntu, bundle the retained branch, make the commit available in the Windows fixture, and use the documented `delegate receive` digest and verification step. These commands create disposable local repositories with a reserved synthetic remote URL and require no network calls.

## Automated checks

| Check | Windows | Ubuntu under WSL |
|---|---|---|
| Ruff | Passed | Passed |
| Locked pytest | 86 passed, 3 skipped | 87 passed, 2 skipped |
| AEK evaluation suite | 6 passed | 6 passed |
| Offline wheel and source build | Passed | Passed |
| Strict OpenSpec 2.1.1 | Passed | Verified through the Windows CLI |
| Pinned opt-in tool tests | 2 passed | 2 passed |

The standard suites skipped the two opt-in integration tests. The Windows restricted runner also skipped the existing symlink test. Ubuntu's uv emitted the established build-backend version warning and produced both artifacts. The optional tests were enabled separately with `AEK_LIVE_GRAPHIFY=1` and `AEK_LIVE_SERENA=1`. Deterministic cases exercise scope and competing branch protection, dirty cleanup, host freshness, missing and incompatible tools, credential presence, WSL listing and path rejection, resource pressure, and decision gates. The existing Phase 2 benchmark evidence remains in its own audit. [Phase 2 measurements](codebase-intelligence-validation.md)

## Final hardening for PR #5

The regression fixtures reproduced both issues at `50ce44cc415952a196dd1eec1fa1cb77935cb8c4`. Integration approval stopped with `Managed worktree path is missing` after approved cleanup. Read-only review accepted a changed repository identity and contained only the reviewer's narrative.

- **Approval after cleanup.** Tests create and verify a real Git worktree, approve its removal, and then approve the reviewed commit from the retained branch. The approval verifies the matching cleanup receipt, exact direct branch ref, ancestry from the pinned base, and changed paths against both the approved scope and the reviewed file list. Missing, moved, and symbolic refs are rejected. A tag with the branch's short name cannot replace the branch. Older cleanup receipts remain valid when the Git checks pass. The regression also checks that Git replacement objects cannot change the reviewed file evidence.
- **Read-only review.** The result records execution as operator-attested and reports a separate Git observation with repository identity, the pinned commit found locally, and the observed checkout HEAD. Review rejects an identity change. The fixture also verifies that HEAD may advance while the originally approved commit remains available. A point-in-time Git check provides evidence about the repository at review time. Execution evidence still comes from the operator.

| Check | Windows, CPython 3.14.7 | Ubuntu under WSL, CPython 3.12.3 |
|---|---|---|
| Locked pytest | 93 passed, 3 skipped | 94 passed, 2 skipped |
| Ruff | Passed | Passed |
| AEK evaluations | 6 passed | 6 passed |
| Offline package build | Wheel and source distribution built | Wheel and source distribution built |
| Strict OpenSpec | Phase 3 validated with OpenSpec 2.1.1. AEK checked the approved fingerprint. | Validated through the existing Windows CLI |

Both suites used disposable repositories and skipped the two opt-in upstream tests. Windows also skipped the existing symlink test under its process permissions. The earlier native host results above apply to the Phase 3 live rehearsal.
