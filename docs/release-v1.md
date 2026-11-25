# AEK v1.0 product specification and release plan

AEK v1.0 is an installable, local-first engineering kit. An engineer can adopt it in a Git project, plan and verify work, find relevant evidence, record decisions, and resume from a compact handoff. It must support a no-credentials, no-plugin core path. Existing host permissions, scoped writes and approvals remain authoritative. [Product audit](audits/product-audit.md) · [Installed-product journey](audits/product-journey.md) · [Phase 11 closeout](audits/phase11-closeout.md)

## Scope

| Release class | Capabilities |
| --- | --- |
| Required | Versioned wheel and source distribution, offline wheel install, non-destructive checkout adoption, one documented way to inspect/manage projects, explicit per-OS diagnosis, bundled Codex/Claude adapters, local workflow with plain or OpenSpec-backed planning, Git-scoped native context, local research and decision records, reviewed verification evidence, and manual continuity across sessions. |
| Optional | OpenSpec 2.x native checks when installed, Superpowers, Notion V2 scoped read and approved write, Graphify, Serena, reviewed external skills, portable memory transfer, specialist recommendations and approved manual delegation. Claim optional compatibility only for the tested mode and version. |
| Deferred | Autonomous dispatch or deployment, managed external runtime provisioning, automatic session-capture workers, arbitrary benchmark runners, new cohorts, persistent generalized caching, dynamic workflow escalation, and automatic account or entitlement management. |
| Externally blocked | Authenticated Codex pilot qualification while the native hard-stop issue persists. Separate pending authorization and environment prerequisites apply to live third-party integration claims. |

### Supported deployment and ownership

Target Windows PowerShell and Ubuntu Linux including WSL2, with Python 3.11–3.13 and Git, matching CI. Use an OS-local checkout, tool installation and AEK home for each environment. Validate one documented Python 3.12 setup per platform using a clean wheel install. Qualify native adapter discovery separately in each host before advertising it as native-tested. Optional integrations can advertise narrower environments and their actual configuration prerequisites. macOS and untested Python releases remain outside the stated support matrix until verified.

Provide one versioned GitHub release with wheel, source distribution, checksums, release notes and a compatibility matrix. Publish an explicit version-selection and offline install example, then diagnose first-run configuration without project credentials. Release automation and public distribution decisions belong to the release milestone.

The user home owns nonsecret defaults and registration references. The checkout owns committed project TOML, source, instructions and specs. The private project store owns local records, receipts, journals and authorization links. Hosts own their plugin state and permissions. Remote credentials belong in host-approved authentication or environment setup; Git and portable backups exclude secrets. The default update workflow installs the reviewed executable, previews changes per project, applies the exact approved upgrade, verifies records, and supports journal recovery or rollback. Preserve manual edits and use explicit backup instructions for local state.

## Finite implementation milestones

| Phase and priority | Objective and tasks | Relevant subsystems and prerequisites | Acceptance, exit and deferrals |
| --- | --- | --- | --- |
| 13. Installation, deployment and management · P0 | Ship one new/existing install journey, dependency and permission troubleshooting, central configuration explanation and one recommended registration path. Improve actionable diagnostics with narrowly scoped fixes. Verify upgrade and restore using a populated prior version. | `installation.py`, `management_cli.py`, `project_registry.py`, `user_config.py`, `project_upgrade.py`, `pyproject.toml` and installation/management guides. Needs this audit and pinned local release tools. | Exit when Windows and Ubuntu can perform wheel install, new init, conflict-safe adoption, registration, upgrade, journal recovery and rollback with custom files and AEK records intact. Defer installers for optional runtimes and third-party app management. |
| 14. Integrated engineering workflows · P0 | Provide one canonical software engineering task from requirements to verified delivery. Show a local research branch, a native source retrieval, plain planning and the optional OpenSpec path. Link decisions and review evidence to the task. | `workflow.py`, `research.py`, `knowledge.py`, `context_cli.py`, `intelligence.py`, bundled skills and workflow guide. Needs stable Phase 13 install and diagnostics. | Exit when both OSs can complete the same local workflow and a meaningful failed verification returns to diagnosis. A changed spec needs reapproval. External integrations and specialist dispatch are optional. |
| 15. Persistent knowledge and session continuity · P0 | Document one resume workflow, keep validated evidence and tentative observations distinct, and prove private backup/restore with handoff. Keep Notion in an independent optional integration lane. | `memory.py`, `memory_records.py`, `knowledge.py`, `notion_v2.py`, `notion_sync.py` and memory/Notion guides. Needs stable task IDs and approval flow from Phase 14. | Exit when a fresh process or approved second checkout recovers the task, decision, relevant sources and next action without stale promotion. If authorized Notion remains unavailable, ship the local path and label live status explicitly. Defer hooks and Claude-Mem workers. |
| 16. Product usability and release qualification · P0 | Run independent first-time usability walkthroughs, validate native adapter discovery where advertised, refresh help and fix critical defects. Trace each checklist item to evidence. | All core guides, developer lock, CI matrix, package artifacts, installed user-journey checks. Needs Phases 13–15 and access to claimed optional integrations or an explicit reduced claim. | Exit with zero open P0 defects, supported clean-install and upgrade flows passing on both OSs, the option/fallback matrix published, and a staged release candidate reproducible from Git. Defer broad benchmark and performance work. |
| 17. AEK v1.0 release · P0 | Publish approved artifacts, checksums, versioned release notes and upgrade/rollback instructions, and verify clean install from the distributed bytes. | `pyproject.toml`, `uv.lock`, CI, release assets, README and support matrix. Needs accepted Phase 16 candidate, release review and publication authorization. | Exit when the versioned tag and artifact hashes agree, distribution smoke checks pass, release notes identify limitations, and rollback documentation has been exercised. Defer new integrations and unqualified host/platform claims. |

## Prioritized implementation backlog

| Order | Work item | Everyday value and implementation cost | Owner milestone |
| --- | --- | --- | --- |
| 1 · P0 | Single installation, adoption and recovery checklist | Every project uses it. Reduce setup and policy-merge errors. Mostly documentation and focused diagnostics. | 13 |
| 2 · P0 | Supported old-to-new upgrade and private-state recovery | High reliability impact across projects. Build on the existing journal and test real populated state before adding tooling. | 13 |
| 3 · P0 | One complete task and context journey | Daily use and lower manual bookkeeping. Reuse workflow, Git lookup and reviewed receipts. | 14 |
| 4 · P0 | One supported handoff/resume path | Frequent and portable. Prevent rework and stale-context promotion. Reuse the current store and links. | 15 |
| 5 · P1 | Consistent integration status and fallback guidance | Important for deployments, with lower frequency than core work. Prefer links and shared terminology over an additional registry. | 13/16 |
| 6 · P1 | Optional Notion and native host qualification | Valuable when authorized. Publish known-tested modes and fail safely on missing setup. Separate third-party access from the dependency-free product. | 15/16 |
| 7 · P2 | Measure avoidable repeat retrieval on real local workflows | Consider after the canonical context path exists. Preserve source/permission/freshness, and demonstrate a practical time or manual-step gain. | Post-core candidate |
| 8 · P2 | Profile guidance for multi-component work | Update a recipe when repeated practical omissions are observed. Hold escalation automation and additional benchmark studies. | Deferred |

## Release acceptance checklist

Phase 13 evidence covers the installation, checkout adoption, registration and previous-version recovery portions of this checklist. [Phase 13 acceptance](audits/phase13-installation-acceptance.md)

- [ ] Version, artifact hashes and reproducible clean-install commands are recorded for Windows and Ubuntu. Runtime dependency claims match the built package metadata.
- [ ] New and existing Git checkout journeys demonstrate preview, generated adapter files, custom-policy preservation and clear remediation for conflicts.
- [ ] Default and annotated optional components have documented owner, prerequisites, exact evidence and failure/fallback behavior. No optional integration blocks the core path.
- [ ] A prior released checkout upgrades to the candidate with settings, decision, handoff and verification history intact. Backup, restore and rollback are exercised.
- [ ] Model-free walkthrough completes plan, scoped context, implementation, verification, review and handoff, with a failed criterion and a stale plan both exercised.
- [ ] A later session recovers a task and relevant record without bulk retrieval or reliance on an unverified external host.
- [ ] Windows and Ubuntu CI, full regressions, Ruff, package builds and strict OpenSpec pass. Release qualification records the exact candidate and any skips.
- [ ] User-facing guides state supported versions, separate executable and adapter upgrades, known limitations and expected output for missing dependencies.
- [ ] Release owner reviews scope and release evidence before versioned public publication.

## External dependency register

| Owner or prerequisite | Affected scope | Tracking and exit |
| --- | --- | --- |
| Codex native hard-stop issue | Authenticated Phase 11 pilots and the proposed later trial cohorts. Product release and offline evidence are independent. | Upstream reviewed fix, exact binary pin, complete model-free A–D lifecycle and isolation verification, original fingerprint immediately after teardown, and exact authorization. [Issue #31599](https://github.com/openai/codex/issues/31599) |
| Notion token/OAuth and workspace permissions | Optional live REST/MCP read and approved write claims. | Separate disposable portfolio per authorized mode, full create/attach/idempotency and retrieval confirmation, redacted evidence. [Notion live audit](audits/notion-v2-live-validation.md) |
| Node/OpenSpec and host plugins | Optional spec checks and native plugin/skill-discovery claims. | Pin confirmed versions per OS, verify in disposable profiles, record missing-tool fallbacks. [Compatibility](compatibility.md) |
| Graphify, Serena and language servers | Optional relationship indexing and semantic navigation. | Confirm exact environments and corpus capabilities, document Windows initialization limitations, keep native lexical lookup available. [Codebase intelligence audit](audits/codebase-intelligence-validation.md) |
| Scientific providers, GPU/toolchains and hardware | Optional domain runtime validation and real device use. | Use separately reviewed environments, permissions and evidence. Avoid claiming hardware validation from local CPU or deterministic fixture tests. [Scientific research audit](audits/scientific-research-validation.md) |
