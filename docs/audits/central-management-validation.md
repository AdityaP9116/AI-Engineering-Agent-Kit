# Central management validation

## Baseline and design

Phase 8 starts at `aa85210fc06c5f01c92c4edc87252d5f52e209b7`, the merge of PR #9. The unchanged baseline passed 187 Windows tests and 190 Ubuntu tests.

The central home keeps schema 1 TOML preferences and a bounded checkout registry. A native home and environment marker guard the registry. Existing project configuration and state remain schema 1 with additive framework inventory and operation records. Phase 4 skill receipts and Phase 3 environment observations remain owned by their original workflows. The executable package advances to 0.4.0 and has no runtime Python dependencies.

File ownership comes from recorded creation, exact canonical legacy bytes adopted on approval, or a recognized earlier skill hash. Other files remain user-owned, external or conflicted. The transaction journal binds exact input and output hashes and retains bounded project-local backups. Replacement is atomic per file. A subsequent edit can block resumption or rollback. Concurrent AEK upgrades serialize through the project Store.

## Reproduction

```console
uv run --locked --offline ruff check
uv run --locked --offline pytest -q -ra
uv run --locked --offline aek eval run
uv build --offline
aek openspec check central-management
openspec validate central-management --strict
```

Build the 0.3.0 wheel from the baseline commit and the 0.4.0 wheel from the feature branch. Run the installed-wheel comparison with a new scratch path on the native filesystem.

```console
python examples/central_management_demo.py <baseline-wheel> <current-wheel> <new-disposable-directory>
```

The comparison replaces the tool in one disposable uv environment per host, with offline wheel resolution and Python downloads disabled. It preserves the custom instruction and MCP files, exits immediately after one published file, resumes the recorded operation and rolls back newly created files. It exercises registration, relocation, unregistration and a separate initialization with central defaults disabled.

## Validation results

### Automated checks

The Windows suite uses Python 3.14.7 on native Windows storage. The Ubuntu suite uses Python 3.12.3 under WSL. Ubuntu hosts the Python environment and test fixtures on Linux storage. Both suites use isolated AEK homes, cached editable development environments and offline package builds. Executable-reported versions are checked separately in the wheel comparison. Strict OpenSpec uses the existing Windows installation of OpenSpec 2.1.1.

| Verification | Windows | Ubuntu/WSL |
|---|---|---|
| Regression suite | 198 passed, 6 skipped | 202 passed, 2 skipped |
| Ruff | Passed | Passed |
| Six AEK evaluations | 6 passed | 6 passed |
| Offline wheel and sdist builds | Passed | Passed |
| Strict OpenSpec | Passed | Existing Windows launcher used |

A final Windows regression caught an initialization-only directory check being applied to the read-only global doctor. The check now applies to initialization, and the regression verifies that global doctor can validate and redact an unsafe environment identifier even when invoked from an ancestor of the central home.

The unchanged baseline had five Windows skips and two Ubuntu skips. Phase 8 has four Windows link-creation skips because the process lacks Windows symbolic-link privileges. A separate Windows junction probe exercised reparse-point protection. Both suites skip the two opt-in live Graphify and Serena tests because their pinned runtimes were outside this validation.

### Installed-wheel comparison

Both hosts invoked released-format wheels directly through disposable uv tool installations. The first install used 0.3.0 from the merged Phase 7 baseline. Reinstalling from the 0.4.0 wheel left the existing project's schema 1 configuration bytes intact. The comparison used native Windows storage and a separate native Ubuntu workspace.

| Measure | Phase 7 | Phase 8 |
|---|---:|---:|
| Commands for the first AI kernel project | 1 direct initialization | 4 with user defaults, initialization preview, and registration |
| Project files created | 27 | 27 |
| Generated agent instruction bytes | 24,310 | 24,310 |
| Initial project SQLite bytes | 12,288 | 16,384 |
| Central configuration and registry bytes after the scenario | 0 | 12,356 |
| Windows initialization elapsed time | 1,871 ms | 3,236 ms |
| Ubuntu initialization elapsed time | 492 ms | 403 ms |

The elapsed samples are one initialization on each host. Phase 8 includes registration in the timed apply. The two setup commands and initialization preview are counted separately. These measurements show fixture overhead and scope. Both comparisons ran offline with zero model requests.

| Host | Baseline wheel SHA-256 | Phase 8 pilot wheel SHA-256 |
|---|---|---|
| Windows | `7ee9cd0cf23984393773da5cf5724dbbdadcf991920f6812c594ba83a75a0958` | `9df490482599a1420237a487fb470716396a8f6292f06e341a9e75ab38446505` |
| Ubuntu | `354b006782e0dd107c9ae6008ef17ff9dac9093d4a7080d6d78f20d618f209c9` | `df1ca1dcf49073d84ddd588ea62cf9c5c9ad42a34dfd97e3dc05d7583c3d0123` |

The pilot verified Codex assets in the AI kernel profile and Claude assets in a separate, isolated ML research project. Each environment registered an older checkout, refused conflicting bytes in regression fixtures, interrupted the live upgrade after one file, verified both final hashes on resume, and removed both additions on approved rollback. Custom instructions and MCP configuration stayed byte-for-byte intact in both installed-wheel runs. The registry accepted the moved checkout, then removed only its registration. The source and SQLite state remained in the moved project.

### Recovery, approval and portability

Regression fixtures cover stale approvals, the last known managed hash, partial initialization, concurrent application of one approved upgrade, interruption, modified outputs that block rollback, and unchanged user-owned and externally scoped files. Registry fixtures exercise distinct checkout paths, repository mismatches, explicit moves, unregistration and environment-bound metadata. User preferences export without scope or authorization and import through an exact preview. The final Windows junction probe refused both a redirected home and a redirected adapter path while leaving the synthetic targets empty.

Native Codex 0.169.0-alpha.11.1 on Windows and 0.171.0 on Ubuntu each discovered the generated `aek-context-optimization` skill with zero parse errors and zero model calls. Both used disposable native configurations. Native Claude Code was not exercised. Generated Claude adapter files were verified locally. The catalog's incompatible/stale environment scenario uses a deterministic fixture and launches no optional tools.

## Limits

Central preferences are intentionally narrow. They carry no secrets, remote permissions, live skill installations or project Store contents. Unavailable and stale environment observations remain distinguishable from live checks. Phase 8 uses generated provider file fixtures. Live authenticated Claude Code availability remains outside this validation. Same-host concurrent external editors are outside the guarantee of the database lock. The native Ubuntu environment has no OpenSpec/Node launcher. Strict native OpenSpec validation uses the existing Windows tool installation.
