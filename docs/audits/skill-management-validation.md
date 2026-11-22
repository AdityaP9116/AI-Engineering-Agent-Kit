# Skill management validation

Phase 4 starts from the merged Phase 3 commit `7c910658d4e5379e221d9915e01add1079a6df3a`. The tested Phase 4 implementation is `fe4d0704d2e6459621537a021362bd50c7dd412d`. The Windows baseline passed 93 tests with the established three skips. The authorized live tests used disposable project and host directories and public sources. The roadmap is tracked in [issue #3](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/issues/3).

## Upstream contracts

| Integration | Verified contract and scope |
|---|---|
| Find Skills and Vercel Skills CLI | MIT, CLI `1.9.0` from npm, source revision `50894c1d98bc45ca1ab127213e59d6525065b5e7`, Node ≥22.20. Ran `find` with public terms on Windows using Node 24.11.0. The installed help covered `add --agent --copy`, `update` and `remove`; AEK's portable installer manages its own copies. AEK imports captured results and emits reviewed manual commands. |
| OpenAI Skill Creator and Skill Installer | The built-in skills appeared in native Codex on both tested OS releases. Both installed skill assets include Apache-2.0 licenses. The installed Skill Installer documents curated listing and pinned GitHub import through its native helpers, with network access and optional existing GitHub authentication for private sources. Treat installed host tooling and upstream repository content as separate contracts. The public OpenAI skills repository resolved to `49f948faa9258a0c61caceaf225e179651397431`. |
| Anthropic Skill Creator | The official source resolved to `e4bb5d960d87126ff3b3a8af1a104b7db67560ba`. Its own license is Apache-2.0. The upstream author/iterate workflows use fixture prompts, model runs and optional review scripts. AEK stages a portable draft and hands it to the native skill when available. |
| Agent Skills specification | The reference repository resolved to `83021e2be457a9b6679148719c1f6074f0ad975e`. The portable parser covers required name and description, documented optional text fields, flat metadata and simple folded or literal blocks. Native-only extensions require manual review. |
| NVIDIA SkillEvaluator | Apache-2.0, PyPI release `1.0.1`, Python 3.12–3.14. Ran local static quality and harness checks on Windows. Broader security scans may need upstream scanner executables. Live tiers require a reviewed dataset, isolated harness and approved model access. |
| Superpowers | MIT, native plugin manifest `7.0.2`, official Git commit `22f0b463e7a5e579904dd6211a520321035526f7`. Installed from its pinned native development marketplace in disposable Codex profiles on Windows and Ubuntu. |
| Addy Osmani Agent Skills | MIT at repo root, pinned commit `8c99fa36d90068c82d547f7c12a9d67a3e95f4ee`. Inspected six individual candidate bundles without running their contents. |

Primary references include the [Skills CLI package metadata](https://registry.npmjs.org/skills/1.9.0), [OpenAI skill documentation](https://developers.openai.com/codex/skills), [Anthropic creator source](https://github.com/anthropics/skills/tree/main/skills/skill-creator), [Agent Skills format](https://agentskills.io/specification) and [NVIDIA documentation](https://docs.nvidia.com/skills/skillevaluator/).

## Install, compare and recover

- **Discovery.** AEK found its canonical literature review skill first in the deterministic search. The pinned Vercel CLI returned public accessibility and observability search results. AEK ingested 15 results from the observability search as unreviewed leads. Package installation scripts were disabled for the Vercel CLI setup. The query carried no project source or private task descriptions.
- **Inspection.** The pinned observability skill has one instruction file and the Git repository's MIT license. AEK blocked portable installation for the accessibility candidate because it includes an executable shell helper. The deprecation and migration skill triggered a download-and-execute finding. Frontend UI, doubt-driven development and spec-driven development were text candidates. AEK already has overlapping planning, debugging, research, and workflow capabilities. Observability supplied distinct logging, metrics, tracing and cardinality guidance.
- **Real installation.** With explicit approval, each disposable Codex project installed the exact observability commit and reviewed its file hashes. `SKILL.md` SHA-256 was `e7fcb0820306d46268de9594d676ad98e35040858926c412b7000faa52a61f87` on both OSes. The complete bundle digest was `399610d55f5a1460d3de98ba09998b9cf0986e0d1a673bad9478218fcbd389b8`. Both hosts discovered it enabled with zero parse errors. A temporary local edit produced a drift diagnostic before the fixture restored the approved bytes.
- **Recovery and rollback.** Real temporary-filesystem regression fixtures compared versions and exercised provider-scoped install, update, rollback and archival disable. They verified exact restoration from the private snapshot, preservation of a user-edited file, rejection of an unrelated target, blocking of a competing approval while publication was pending, and recovery after an interrupted entrypoint write. No native plugin was managed through these project-file operations.

## Native host results

| Native environment | Evidence |
|---|---|
| Windows Codex `0.169.0-alpha.11.1` | Found the managed observability skill enabled. A separate profile installed Superpowers, discovered 15 `superpowers:` skills alongside 17 default AEK skills, and opened an ephemeral native thread. AEK recorded the plugin and its separate native discovery attestation. |
| Ubuntu/WSL2 Codex `0.171.0` | Found the identical managed bundle enabled. A separate profile installed Superpowers, discovered the same 15 plugin skills alongside 17 AEK skills, and opened an ephemeral thread. |
| Windows Claude Code | Generated `.claude/skills` adapter, project install and updates covered by fixtures. The native executable was absent from PATH. |
| Ubuntu/WSL2 Claude Code | Same fixture coverage. A Linux-native Claude Code executable and sign-in are required for discovery and activation. |

The initial Windows Superpowers install hit Git's checkout path-length limit in a deeply nested profile. The same pinned source installed through `codex plugin marketplace add REVIEWED_LOCAL_CHECKOUT` and `codex plugin add superpowers@superpowers-dev` in a shorter disposable location. The Codex manifest identifies its skill directory. The separately shipped Claude startup hook and its cross-platform launcher were reviewed as source. Native discovery included brainstorming, planning, systematic debugging, verification, code review, Git worktrees and subagent guidance. Runtime model selection of a plugin skill, model behavior, and approval-policy coexistence during dispatch remain unverified. The native checks opened threads without model turns or subagents. Any later behavioral trial needs approved model access and a resource budget. [Official Superpowers setup](https://github.com/obra/superpowers#installation) · [Claude Code setup](https://code.claude.com/docs/en/setup)

## Evaluation and regression evidence

The approved observability bundle passed two deterministic cases on each OS, one matching instrumentation and one unrelated. These results cover the metadata selector and static review. SkillEvaluator's Windows `quality-check` scored the guide **85.2/100 (B)**, with advisory findings about metadata and a long description. Its harness check recognized the Codex layout and flagged that the same `.agents/skills` path is outside Claude Code's scan paths. The AEK adapter tests use `.claude/skills` for Claude Code. No provider usage or model-driven effectiveness was measured.

| Check | Windows, CPython 3.14.7 | Ubuntu/WSL, CPython 3.12.3 |
|---|---|---|
| Locked pytest | 110 passed, 4 skipped | 112 passed, 2 skipped |
| Ruff | Passed | Passed |
| AEK evaluation suite | 6 passed | 6 passed |
| Wheel and source distribution | Built offline | Built offline |
| OpenSpec strict | `skill-management` passed, CLI 2.1.1 | Shared change verified through the Windows CLI |

The standard suites skip the two upstream codebase-intelligence opt-in tests. Windows also skipped two symlink cases under restricted process permissions. Ubuntu exercised both link tests. The existing Ubuntu uv build warning remained advisory.

## Reproduce and remaining prerequisites

Run `uv run --locked ruff check`, `uv run --locked pytest -q -ra`, `uv run --locked aek eval run`, `uv build`, and `openspec validate skill-management --strict`. The focused `tests/test_skills.py` suite captures hostile metadata and paths, source pinning, publisher identity, installation approvals, scope, recovery and verification. The [skill guide](../skill-management.md) contains the supported staging, discovery, comparison, approval and verification commands.

For native Claude checks, install the supported host in the relevant OS and sign in there. User-level or plugin installation remains subject to native approval. Run the pinned portable sample first and verify native discovery and any approved comparative model runs in a fresh disposable project. For broader SkillEvaluator checks, follow upstream's scanner and live-tier prerequisites. The Vercel search and NVIDIA advisory checks were run in the Windows test environment. Ubuntu native verification used the same reviewed Git bytes and its own Codex executable.

## Final hardening for PR #6

The hardening pass began at `937854a778909ddaef87d1d2ee46f93cfd2f3887` on `skill-management`. Regression fixtures exercised the actual AEK CLI with private stores and real files in disposable projects. They supplied controlled environment and native observations so the same cases could run offline on Windows and Ubuntu.

- Discovery keeps compatibility, actionable approval, installation, file integrity, native discovery and behavioral verification distinct. Windows receipts do not satisfy Ubuntu queries. A Codex receipt does not satisfy Claude Code queries. A receipt bound to a named environment cannot verify an install for another label. Unknown or stale environment observations, unreadable files, and missing receipt evidence return without promoting the managed candidate.
- Approval evidence is evaluated against the current preview. The fixtures cover source edits and an unused approval superseded by another completed operation. Completed approvals stay in history. Catalog exports require an actionable approval or verified local installation.
- The native discovery tests cover local edits, restoring approved bytes after an edit, updating, rolling back to a previously observed revision, disabling, and expiry. Prior and legacy observations remain visible with `current: false` when they cannot verify the active installation. An initial Ubuntu run caught a clock-ordering failure. The regression now records observations with identical and backward timestamps and checks that recording order determines the latest observation.
- Native observations in these regressions are operator-attested fixtures. The native host results above remain the earlier live checks. This pass made no model API calls.

| Hardening check | Windows, CPython 3.14.7 | Ubuntu/WSL, CPython 3.12.3 |
|---|---|---|
| `uv run --locked --offline --no-sync pytest -q -ra --tb=short` | 116 passed, 4 skipped | 118 passed, 2 skipped |
| `uv run --locked --offline --no-sync ruff check` | Passed | Passed |
| `uv run --locked --offline --no-sync aek eval run` | 6 passed | 6 passed |
| `uv build --offline` | Wheel and source distribution built | Wheel and source distribution built |
| `aek openspec check skill-management` and `openspec validate skill-management --strict` | Passed with OpenSpec 2.1.1 | Shared specification validated through Windows |

Both suites skipped the opt-in Graphify and Serena cases. Windows also skipped two tests because the process lacked symlink creation permissions. Ubuntu covered both symlink cases. The Ubuntu build reported the existing advisory warning about the invoking uv version and produced both artifacts. Ubuntu has no native Node.js or OpenSpec executable.
