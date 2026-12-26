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

## Product configuration and workflow model

AEK has five independently chosen dimensions. Each uses the same local store, source references, verification records and approval boundaries.

| Dimension | Choices | Contract |
| --- | --- | --- |
| Capability configuration | Core, Full, Custom | Core uses local Git-backed context, knowledge, memory, workflow and bundled host adapters. Full makes explicitly selected and authorized integrations available for relevant work, including OpenSpec, Graphify, Serena, Notion V2, supported memory adapters, scientific and domain skills, and manual specialist recommendations and delegation. Custom selects a subset, and can add Superpowers, which is used only when a task names it. These are configurations of one distribution. Full does not imply installation, authorization or qualification. |
| Workflow selection | Standalone module or explicit recipe | A standalone module stops at its own reviewed artifact. A recipe composes the same modules and passes shared project evidence between them. |
| Execution depth | Lightweight, Balanced, Comprehensive | Controls rigor and breadth within the chosen workflow. Lightweight still requires evidence and review appropriate to the task. Balanced adds relevant alternatives and checks. Comprehensive broadens scope within approval and strengthens independent verification. Depth never changes capabilities, access, or the module's exit condition. Existing runtime mode and retrieval budgets remain separate settings. |
| Autonomy | Guided, Collaborative, Autonomous | Guided emphasizes interaction. Collaborative proceeds through agreed work and decision checkpoints. Autonomous proceeds within authorized scope. Mandatory review, verification, approvals and limits apply in every case. |
| Resource preferences | Economical, Balanced, Maximum | Advisory guidance for context breadth, research, tools, specialist help and verification effort. Actual limits depend on host and project controls. |

### Standalone modules

Phase 14 defines one contract per module covering input and acceptance criteria, relevant agents and skills, required and optional tools, scoped context, authorized operations, outputs, verification, exit and fallback, and handoff. The table sets the expected boundaries.

| Module | Deliverable and exit |
| --- | --- |
| `ideation` | Alternatives, constraints and next decision. Stop at the options brief. |
| `research` | Source-linked synthesis, caveats and a reusable handoff. Stop after evidence review. |
| `feasibility` | Assumptions, evidence-backed risks and a proceed or stop recommendation. |
| `architecture` | Reviewed design and decision records, with trade-offs and unresolved issues. |
| `planning` | Scoped implementation and verification plan with required approvals. Stop at the reviewed plan. |
| `implementation` | Authorized scoped changes and execution evidence against an approved or applicable plan. |
| `debugging` | Bounded hypotheses, diagnostic evidence and a confirmed cause or documented blocker. Changes require implementation scope. |
| `verification` | Findings against the stated criteria with evidence and disposition. Read-only review stays within its authorized scope. |
| `optimization` | Baseline, tested scoped change and comparable performance and correctness evidence, or a measured recommendation if write scope is absent. |
| `experimentation` | Reproducible method and observations with source and artifact identities, uncertainty and review. |
| `documentation` | Reviewed audience-appropriate material linked to verified decisions and evidence. |
| `delivery` | Reviewable delivery artifacts, limitations, follow-up and durable handoff. Publication uses existing authorization. |

Initial recipes prioritize deep research, project planning, feature development, code review and the complete engineering lifecycle. Bug fixing composes debugging, scoped implementation and verification. Kernel optimization composes feasibility, an authorized performance change and verification. Scientific research composes research, experimentation and documentation. Robotics and hackathon development reuse planning, implementation, verification and delivery with the applicable domain skills. Session resumption reads a prior handoff before entering the explicitly selected module. Complete engineering reuses these contracts from ideation or planning to delivery and retrospective.

Load only skills, agents and tools relevant to the selected work and available under current authorization. Use existing host or manual specialist handoffs. Research-only stops before implementation, planning-only stops after plan review, and review-only cannot add write scope. Autonomous routing, dispatch, escalation and background automation remain deferred. [Phase 13 configuration and readiness](central-management.md#capability-configurations)

The role catalog applies the existing specialist briefs to literature and industry review, technical feasibility, architecture and interfaces, software and domain implementation, independent correctness, measured optimization, experimental design and delivery. Choose a distinct specialist only when the task benefits from their expertise or independent review. One operator or agent can fill multiple roles where independence is unnecessary. [Specialist briefs](../.aek/SPECIALISTS.md) · [Supported coordination](environment-coordination.md)

### Architecture and requirements traceability

The seven logical responsibilities are project management, task contracts and execution policy, modular workflow, capability coordination, artifact-driven execution, verification and decision gates, and persistent engineering knowledge. They share the existing project registry, workflow rows and local evidence store. Phase 14 provides the local modular path. Phase 15 connects current and historical evidence to that path through exact artifact reads, task-bound resumption and same-checkout private-state recovery. Git and OpenSpec retain their authority over source and formal requirements. Project memory and optional Notion views preserve separate provenance and approvals. [Knowledge ownership and continuity](knowledge-continuity.md)

| Requirement | Existing interface and bounded extension | Milestone, acceptance and limit |
| --- | --- | --- |
| Architectural responsibilities | Registry, workflow, context, approvals and SQLite records. Group through the task contract and retained module evidence. | 14 local; one task identity across a composed recipe, no new service. |
| Project and task hierarchy | Registered checkouts and project-local tasks, with explicit dependencies. Use existing snapshots for mission, constraints, blockers and progress. | 14 list and dependency gates; 16 consolidated project view. Scheduling deferred. |
| Task contract | Existing objective, criteria and OpenSpec links plus exact scope, constraints, non-goals, deliverables, verification and input pins. | 14 explicit contract and refusal of changed inputs; no parallel approval schema. |
| Five execution dimensions | Phase 13 capability settings, module/recipe selection, depth, autonomy and resources. | 14 task-level choices with safe defaults. Advisory preferences confer no access, enforceable quotas or scope expansion. |
| Common contracts | Twelve catalog definitions under the existing workflow steps. | 14 research, planning, implementation and verification exercised locally. Other modules share recording and gates. Specific domain runtimes remain separate. |
| Artifact-driven work | Exact references to completed research, local knowledge and reviewed tasks. Scope-reviewed Git snapshots and retained handoffs. | 14 recipe reuse; 15 exact cross-session retrieval, freshness checks and same-checkout recovery. |
| Specialist coordination | Bundled skill library, integration readiness and suggested role; retain approved manual delegation. | 14 selective guidance and Core fallback; live activation and autonomous dispatch outside the qualified path. |
| Research knowledge | Existing sources, hypotheses, findings, scientific freshness and synthesis. | 14 completed source-linked phase can feed planning; 15 durable continuity and optional authorized Notion. |
| Progressive context | Task contract, project orientation, task-bound handoff, exact evidence and scoped Git retrieval. Expand investigation deliberately. | 14 scoped local context; 15 bounded task retrieval and resumption. Generalized persistent caching deferred. |
| Decision gates and drift | Existing review, per-criterion verification, OpenSpec pins and fresh handoffs. | 14 no automatic module transition, stale approval and out-of-scope submissions refused. Host permissions remain authoritative. |
| Recipes and templates | Common module sequences for engineering, software, research, kernel, robotics and hackathons. | 14 representative recipes; 16 exposes and checks four recommended templates through existing profiles. |
| Cross-project knowledge | Existing explicit related-project and portable-memory review paths. | 15 allowlisted searches and same-project transfer. Reuse in a different project requires an independently reviewed local record. Automatic propagation deferred. |
| Consolidated status | Project registry, task list, task context, existing readiness and handoffs. | 14 scoped task view; 16 `projects status --tasks` consolidates recorded blockers, approvals, capabilities and verification. |
| Release sequence | Installation foundation → modular work → continuity → usability → release. | 13–17 remain finite. Each transition requires its own acceptance evidence. |
| Scope discipline | Stop at reviewed module artifacts or record blockers. Preserve local alternatives. | 14 validate negative cases. Native issue #31599 only blocks the separate authenticated pilots. |
| Implementation policy | Reuse existing stores and authorization, require Windows and Ubuntu receipts and clear evidence provenance. | 14 installed model-free acceptance; 17 authorized publication and exact artifact verification. |

## Finite implementation milestones

| Phase and priority | Objective and tasks | Relevant subsystems and prerequisites | Acceptance, exit and deferrals |
| --- | --- | --- | --- |
| 13. Installation, deployment and management · P0 | Ship one new/existing install journey, dependency and permission troubleshooting, central configuration explanation and one recommended registration path. Improve actionable diagnostics with narrowly scoped fixes. Verify upgrade and restore using a populated prior version. Describe capability configurations and observable integration readiness without a new configuration format. | `installation.py`, `management_cli.py`, `project_registry.py`, `user_config.py`, `project_upgrade.py`, `pyproject.toml` and installation/management guides. Needs this audit and pinned local release tools. | Exit when Windows and Ubuntu can perform wheel install, new init, conflict-safe adoption, registration, upgrade, journal recovery and rollback with custom files and AEK records intact. Defer installers for optional runtimes and third-party app management. |
| 14. Modular engineering workflows · P0 | Implement the module contract and explicit selection for deep research, planning, implementation, verification and complete engineering. Reuse module boundaries for the other recipes and keep standalone work scoped. | `workflow.py`, `research.py`, `knowledge.py`, `context_cli.py`, `intelligence.py`, bundled skills and workflow guide. Needs stable Phase 13 install and diagnostics. | Exit when both OSs can complete standalone research, planning and review at their intended stops and a composed workflow reuses their artifacts. Test scope refusal, failed verification and stale plans. External integrations and specialist dispatch are optional. |
| 15. Persistent knowledge and session continuity · P0 | Link Git, local knowledge and memory across research, planning, implementation and review. Carry source links, architecture decisions, specs, plans, verification records, experiments and handoffs. Keep Notion in an independent optional integration lane. | `memory.py`, `memory_records.py`, `knowledge.py`, `notion_v2.py`, `notion_sync.py` and memory/Notion guides. Needs stable task IDs and approval flow from Phase 14. | Exit when a later planning session retrieves citation-backed research and implementation retrieves the current approved plan, while a later reviewer can recover verification evidence and the handoff without stale promotion. If authorized Notion remains unavailable, ship the local path and label live status explicitly. Defer hooks and Claude-Mem workers. |
| 16. Product usability and release qualification · P0 | Run independent first-time walkthroughs for representative standalone and composed workflows. Test selective capability use, handoffs, fallback, and published Core and Full claims at their supported qualification levels. Trace each checklist item to evidence. | All core guides, developer lock, CI matrix, package artifacts, installed user-journey checks. Needs Phases 13–15 and access to claimed optional integrations or an explicit reduced claim. | Exit with zero open P0 defects, supported clean-install and upgrade flows passing on both OSs, the option/fallback matrix published, and a staged release candidate reproducible from Git. Defer broad benchmark and performance work. |
| 17. AEK v1.0 release · P0 | Publish approved artifacts, checksums, versioned release notes, configuration and workflow recipes, and upgrade and rollback instructions. Verify clean install from the distributed bytes. | `pyproject.toml`, `uv.lock`, CI, release assets, README and support matrix. Needs accepted Phase 16 candidate, release review and publication authorization. | Exit when the versioned tag and artifact hashes agree, distribution smoke checks pass, release notes identify limitations, and rollback documentation has been exercised. Defer new integrations and unqualified host/platform claims. |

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

Use the [Phase 17 acceptance procedure](audits/phase17-release-acceptance.md) and the exact release approval package to reconcile this checklist. Required engineering capabilities are qualified through local and manual paths. Native skill discovery applies to the recorded Codex versions. Native model behavior and current live optional integrations require separate evidence. The [Phase 16 acceptance report](audits/phase16-release-acceptance.md) remains the historical candidate record.

- [ ] Version, artifact hashes and reproducible clean-install commands are recorded for Windows and Ubuntu. Runtime dependency claims match the built package metadata.
- [ ] New and existing Git checkout journeys demonstrate preview, generated adapter files, custom-policy preservation and clear remediation for conflicts.
- [ ] Default and annotated optional components have documented owner, prerequisites, exact evidence and failure/fallback behavior. No optional integration blocks the core path.
- [ ] A prior released checkout upgrades to the candidate with settings, decision, handoff and verification history intact. Backup, restore and rollback are exercised.
- [ ] Model-free walkthrough completes plan, scoped context, implementation, verification, review and handoff, with a failed criterion and a stale plan both exercised.
- [ ] Standalone research, planning and review stop at their intended artifacts. A composed recipe reuses those same modules, honors approval and uses only relevant capabilities.
- [ ] Later sessions retrieve linked research, an approved plan, verification evidence and a current handoff without bulk retrieval or reliance on an unverified external host.
- [ ] Windows and Ubuntu CI, full regressions, Ruff, package builds and strict OpenSpec pass. Release qualification records the exact candidate and any skips.
- [ ] User-facing guides state supported versions, separate executable and adapter upgrades, known limitations and expected output for missing dependencies.
- [ ] Release owner reviews scope and release evidence before versioned public publication.

After publication, verify the remote tag and download the actual release assets for checksum and clean-install checks. Keep future work tied to concrete engineering use and retain advanced automation in the deferred backlog.

## External dependency register

| Owner or prerequisite | Affected scope | Tracking and exit |
| --- | --- | --- |
| Codex native hard-stop issue | Authenticated Phase 11 pilots and the proposed later trial cohorts. Product release and offline evidence are independent. | Upstream reviewed fix, exact binary pin, complete model-free A–D lifecycle and isolation verification, original fingerprint immediately after teardown, and exact authorization. [Issue #31599](https://github.com/openai/codex/issues/31599) |
| Notion token/OAuth and workspace permissions | Optional live REST/MCP read and approved write claims. | Separate disposable portfolio per authorized mode, full create/attach/idempotency and retrieval confirmation, redacted evidence. [Notion live audit](audits/notion-v2-live-validation.md) |
| Node/OpenSpec and host plugins | Optional spec checks and native plugin/skill-discovery claims. | Pin confirmed versions per OS, verify in disposable profiles, record missing-tool fallbacks. [Compatibility](compatibility.md) |
| Graphify, Serena and language servers | Optional relationship indexing and semantic navigation. | Confirm exact environments and corpus capabilities, document Windows initialization limitations, keep native lexical lookup available. [Codebase intelligence audit](audits/codebase-intelligence-validation.md) |
| Scientific providers, GPU/toolchains and hardware | Optional domain runtime validation and real device use. | Use separately reviewed environments, permissions and evidence. Avoid claiming hardware validation from local CPU or deterministic fixture tests. [Scientific research audit](audits/scientific-research-validation.md) |
