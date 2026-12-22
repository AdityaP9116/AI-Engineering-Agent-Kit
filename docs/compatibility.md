# Compatibility and upstream integrations

## Capability readiness and fallbacks

Run `aek integrations --project` from an initialized checkout. The `readiness` object reports independent facts alongside existing configuration fields and recorded observations.

| Field | Interpretation |
| --- | --- |
| `local_executable` | `available` or `missing` reflects trusted PATH resolution. `not-inspected` applies to catalog mode, a selected recorded environment, or an integration without a standalone launcher. Presence alone supplies neither a version check nor execution evidence. |
| `configuration` | `configured` reports an enabled project setting or attached REST mapping. `disabled` reports a disabled local path. `not-configured` means a REST mapping is absent. `not-observed` includes settings owned by the host or an uninspected project. |
| `authorization` | `required` flags the authorization boundary for Notion REST/MCP and Context7. It reports a requirement independently of the user's current credential or grant status. Other entries defer to native and project policies. |
| `qualification` | `not-qualified` means this inspection did not exercise the integration. Treat scoped receipts and recorded environment observations as separate evidence. |

| Integration | When unavailable |
| --- | --- |
| OpenSpec and Superpowers | Use AEK's local planning path where applicable and its bundled host instructions. Preserve the existing review and approval for substantial work. |
| Graphify and Serena | Use bounded native Git-aware context. Verify the executable, index or MCP and language server before use. |
| Notion REST and MCP | Use local decisions, research and handoffs. Remote permissions require separate evidence. |
| Memory adapters and scientific tools | Use reviewed local records, citations and artifact references. Enable portable imports or pinned external runtimes only when required. |
| Specialist coordination | Continue in the primary session until a supported specialist and an approved scope are available. |

Use subsystem guides for operational checks. [Native context](codebase-intelligence.md) · [Notion V2](notion-v2.md) · [Session memory](session-memory.md) · [Scientific research](scientific-research.md) · [Coordination](environment-coordination.md)

## v1.0 qualification

AEK supports a Windows or native Ubuntu/WSL checkout with Python 3.11–3.13 and Git. Clean wheel and recovery walkthroughs use Python 3.12. Status and configuration inspection never launch optional tools. The table distinguishes supported local paths, prior observations on exact upstream versions, and native or live qualification still needed for another environment.

The Phase 16 model-free discovery tested Codex 0.171.0-alpha.13 on Windows and 0.171.0 on Ubuntu. Both listed all 23 project skills with zero parse errors. v1.0 preserves those adapter bytes. Skill discovery supplies no evidence of model behavior, tool use or activation of integrations. [Release qualification](audits/phase17-release-acceptance.md)

| Capability | Dependency, owner and permission | Evidence and limitation |
| --- | --- | --- |
| Codex adapter | Native Codex with project trust and project-local `.agents/skills`. The owner controls the host and permission profile. | Generated and upgraded on both OSes. Native discovery and agent behavior are separate checks. [Phase 16 acceptance](audits/phase16-release-acceptance.md) |
| Claude Code adapter | Native Claude Code with `CLAUDE.md` and `.claude/skills`. Host sign-in and permissions belong to the owner. | Generated and upgraded on both OSes. Native executable unavailable in the Phase 16 PATH checks. Manual local commands remain supported. |
| Superpowers | Default execution discipline for scoped software implementation. Native plugin historically reviewed at 7.0.2; host installation remains separately approved. | Earlier pinned plugin discovery on Windows and Ubuntu. Discovery is not behavioral verification. Use the explicitly recorded degraded-offline lane when native discovery is unavailable. [Workflow](skill-management.md#superpowers-and-the-software-workflow) |
| OpenSpec | Node and OpenSpec 2.x. The operator reviews formal scope and approves exact bytes. | Strict native validation with 2.1.1 and stale-approval regressions. A reviewed matching AEK planning task can authorize a scoped modular task where applicable. |
| Graphify and Serena | Graphify 0.9.114 with a current scoped graph. Serena 2.1.0 requires an approved host MCP configuration and language server. | Earlier AST and MCP navigation checks apply to their recorded versions and setups. Windows Serena initialization later had a host-specific issue. Use native Git retrieval when these integrations fail or are disabled. [Codebase audit](audits/codebase-intelligence-validation.md) |
| Notion V2 | Project REST mapping, scoped workspace integration and process-local credential, or separately authorized official host MCP. Remote writes retain explicit approval. | Local previews and mocked regression cases are current. Prior live REST tests apply to a separate disposable portfolio. No new live approval or service check in Phase 16. [Notion audit](audits/notion-v2-live-validation.md) |
| Episodic memory | Bundled, project-local, opt-in policy and reviewed portability. | Offline capture, search and same-checkout recovery. Claude-Mem provides reviewed portable import only. Workers, native hooks and automatic sharing remain deferred. [Memory guide](session-memory.md) |
| Reviewed external skills | Exact reviewed source, provider and environment-specific installation, matching hashes and any separate host observation. | Existing offline policy checks and prior pinned observability discovery apply. Actual agent use requires separate evidence. Canonical bundled skills are the fallback. [Skill management](skill-management.md) |
| Scientific skills | Local evidence tools and bundled skills. Public providers and domain runtimes need their own authorization and dependencies. | Local research, verification and freshness regressions qualify the evidence path. GPU, scientific hardware and live research runtimes need separate evidence. [Scientific research](scientific-research.md) |
| Specialist roles and delegation | Bundled role recommendations and explicit approved assignment in a supported environment. | Manual coordination and evidence controls are covered by regressions. Independent native dispatch is outside the supported release scope. Continue in the primary session when needed. [Coordination](environment-coordination.md) |

## Initial environment report

Initial environment observed on November 20, 2026 in the Windows Codex workspace. The release verification also used Ubuntu under WSL2.

| Component | Result |
|---|---|
| Target repository | GitHub connector reported a public repository of size zero, default branch main, with administrative access. The generated working directory had no checkout |
| Git | Git for Windows 2.51.2. Direct remote lookup failed in the sandbox. The GitHub connector authenticated independently |
| Python and uv | Windows CLI and wheel checked with Python 3.11.9 and uv 0.12.6. Locked development checks also ran on Windows Python 3.14.7 and Ubuntu Python 3.12.3 |
| Node and npm | Node 24.11.0 and npm 11.8.0 |
| Codex | Bundled CLI 0.169.0 available. Desktop configuration file present. Project adapter generation tested |
| Claude Code and OpenSpec | Claude Code configuration file present and project adapters exercised with fixtures. Both change specifications passed native OpenSpec 2.1.1 validation from a workspace-local installation |
| WSL2 | Ubuntu available for running the Linux tests, including filesystem link handling |
| Plugins and MCP | Global skill locations and configuration file presence inspected without reading credentials. Live plugin enablement, Notion authorization, and model entitlements were not established. The one-shot model APIs were tested with simulated responses |
| GitHub Actions | The workflow checks Ubuntu and Windows on Python 3.11–3.13 using the checked-in dependency lock |

## Upstream decisions

| Reference | Decision | Notes |
|---|---|---|
| [Superpowers](https://github.com/obra/superpowers) | Native execution discipline (MIT); separately approved host installation | Use upstream planning, debugging, TDD, verification and review procedures in the approved workflow. Do not install or enable it as a side effect |
| [OpenSpec](https://github.com/Fission-AI/OpenSpec) | Adopt CLI and spec artifact conventions (MIT) | Use the supported upstream installer. npm installation requires Node 22.20 or newer per upstream. Run `openspec init` in the project to generate native skills and settings. AEK validates 2.x through a narrow adapter |
| [Notion MCP](https://developers.notion.com/guides/mcp/get-started-with-mcp) | Adopt official remote OAuth in the native host | Serve live agent reads through scoped workspace access. The optional CLI path uses the documented Notion REST API separately |
| [Context Mode](https://github.com/mksglu/context-mode) | Pin 2.2.1 for optional host evaluation (Elastic License 2.0) | AEK uses its native log selector and hash-checked expansion. Upstream requires Node 24.15.0 or newer and Git Bash on Windows. |
| [Context7](https://github.com/upstash/context7) | Optional exact-approved JSON API. Reviewed MCP package 4.7.3 (MIT) | The REST path requires an API key. Local MCP also uses the hosted service. |
| [Repomix](https://github.com/yamadashy/repomix) | Review 1.19.0 for isolated comparisons (MIT) | Use AEK's native Git-scoped source package by default. Repomix requires Node 22 or newer. |
| [Serena](https://github.com/oraios/serena) | Optional external MCP integration | Add using upstream setup where semantic navigation adds value. AEK never registers servers silently |
| [Open Deep Research](https://github.com/langchain-ai/open_deep_research), [PaperQA](https://github.com/Future-House/paper-qa) | Scoped adoption | Planning and synthesis patterns stay in AEK. PaperQA evidence enters through a reviewed local import. Both standalone runtimes remain optional. |
| [SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator) | Defer | Live host evaluation is a separate follow-up. AEK ships deterministic behavioral scenarios |
| [LiteLLM](https://github.com/BerriAI/litellm), [RouteLLM](https://github.com/lm-sys/RouteLLM) | Defer | Provider proxies and learned routing add operational and billing dependencies. AEK uses a local capability registry |

AEK redistributes its own adapter documentation and code. Install optional projects separately under their respective licenses.

## Phase 3 native verification

The [Phase 3 audit](audits/environment-coordination-validation.md) records separate Windows and Ubuntu results for Codex, Claude Code, optional tools, and native host skill discovery.

## Skill management verification

The [Phase 4 audit](audits/skill-management-validation.md) separates Windows and Ubuntu native discovery, provider fixtures, and optional upstream integration results.

## Session memory verification

The local memory CLI and generated skills support independent native Windows and Ubuntu checkouts. The Phase 5 audit separates native-host source review, provider fixtures, real cross-OS portable transfer, and live runtime prerequisites. [Phase 5 audit](audits/session-memory-validation.md).

## Scientific research verification

The native science CLI and generated provider skills use the existing cross-platform package. The Phase 6 audit separates live Crossref responses, public-source excerpts, CPU verification, provider adapter fixtures and upstream setup limitations. [Phase 6 audit](audits/scientific-research-validation.md).

## Context retrieval verification

Check the current environment with `aek context doctor`. The [Phase 7 audit](audits/context-optimization-validation.md) distinguishes local runs, provider fixtures, upstream contract review and blocked runtime checks.

## Advanced orchestration

Use each host's native model picker to confirm exact access before recording model evidence. Offline routing and separate host fixture checks work on Windows and Ubuntu. LiteLLM and RouteLLM remain optional research comparisons. [Phase 9 validation audit](audits/advanced-orchestration-validation.md).

## Evaluation support

Windows and Ubuntu run the packaged suites with Python and, for pinned software fixtures, Git. Hypothesis is a limited development dependency. GPU, RTL, external harness and authenticated model prerequisites are reviewed separately. [Phase 10 validation audit](audits/comprehensive-evaluations-validation.md).

## Central management

Use separate AEK homes and tool installations on native Windows and Ubuntu under WSL. A shared live registry is refused. Schema 1 projects can keep their existing settings and register only when needed. Use `aek doctor --global` to inspect stored metadata and `aek integrations --project` to inspect one checkout's recorded host observations. [Phase 8 audit](audits/central-management-validation.md).

Phase 13 qualifies the exact wheel install and 0.4.0 to 0.4.1 migration on Python 3.12. [Current install and troubleshooting](installation.md) · [Project upgrade and recovery](central-management.md)
