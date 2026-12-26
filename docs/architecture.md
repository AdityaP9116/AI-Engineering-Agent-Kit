# Architecture and implementation plan

## Decision

Keep workflow, research, routing and retrieval deterministic and local. Use SQLite transactions for project state and TOML for versioned configuration. Git owns source and OpenSpec artifacts. Notion is an optional project knowledge store scoped to a portfolio. Use Superpowers only when the task names it, as procedures inside an existing plan, and validate approved OpenSpec artifacts against a recorded fingerprint. Avoid an agent runtime, hook-based enforcement and a proxy for subscription sessions.

A Markdown-only toolkit would be easy to install but could not enforce evidence gates or handle partial writes. A hosted orchestrator would increase authentication, cost and operational requirements. A local CLI offers enforceable transitions and reviewable artifacts. The host retains control over model selection, agent invocation and permissions.

## Ordered implementation

1. Package the CLI, validate settings, inspect environment and add CI.
2. Persist engineering states and bind approved plans to evidence.
3. Route capability tiers, record observed usage and budget selected context.
4. Generate provider files and portfolios, register projects and resume handoffs.
5. Persist research phases and typed evidence with verified state transitions.
6. Install domain profiles and opt-in specialist roles.
7. Exercise isolated five-profile installs, failure recovery, security controls and behavioral evaluations.

## Environment coordination

The environment registry records bounded host observations in the existing private project Store. Execution routing applies host constraints and shared resource accounting independently of model selection. Approved assignments refer to the existing engineering workflow and prepare task-owned native Git worktrees. Compact handoffs reuse local knowledge, and result review checks ancestry and scope before recording integration approval. See [environment coordination](environment-coordination.md).

## Codebase intelligence

The intent router chooses scoped native search, a verified Graphify artifact, a host-mediated Serena read, or existing AEK knowledge. An explicitly authorized Notion read uses the current V2 gateway. File inventory and index freshness use Git and scoped content digests. Index construction takes place in an isolated temporary directory and publishes a validated private artifact after rechecking its inputs. Serena configuration is a manual host decision. Evidence carries source location and freshness and feeds the existing engineering lifecycle. See [codebase intelligence](codebase-intelligence.md).

## Boundaries

The CLI never executes commands taken from evidence, and generated skills inherit host permissions. `aek check run` executes one command: the test approved for that task, without a shell, on a clean copy of one commit. It is not a sandbox. [Approved tests](checks.md) The Notion REST client uses explicit authorization and a fixed endpoint. Hosted Notion MCP is a separate OAuth connection for the agent. A pending remote create is a reconciliation state after any ambiguous failure. AEK never treats successful local initialization as a successful remote write.

## Skill management

The skill registry separates canonical definitions, source revisions, approval manifests, installation receipts and native verification. Portable installs use the existing private Store and provider paths. [Design and CLI](skill-management.md).

## Session memory

Host working context stays in the native agent. Project memory adds approved episodic capture and reviewed portable imports in the existing Store. The layered context builder loads validated AEK records before bounded historical references. Evidence moves to validated knowledge through an explicit promotion, and Notion V2 maintains its separate authorization. [Session memory design and CLI](session-memory.md).

## Scientific evidence

The existing research phase owns its approved plan and typed findings, hypotheses and experiments. A bounded local corpus links exact locations and hashes to source versions. Bibliographic checks, excerpt checks, operator review and numeric verification are separate records. Public Crossref requests require exact previews. The scientific handoff creates an existing AEK workflow with an approved OpenSpec change. [Scientific research](scientific-research.md).

## Context selection

The context CLI selects an intent and delegates source questions to the existing intelligence router. Local logs, documentation, scientific evidence and episodic history keep their existing scope and trust checks. A single budget applies to the returned orientation and selected evidence. Receipts retain fingerprints and bounded local expansion references. [Context optimization](context-optimization.md).

## Central management

The user home stores declarative preferences and bounded checkout references. Project schema 1 settings remain local. The installer owns canonical templates and atomic file publication. A project-local inventory and journal bind adapter changes to hashes, preserve customizations and support recovery and rollback. Existing skill and environment records remain the authority for their roles. [Central management](central-management.md).

## Advanced orchestration

The offline policy joins model capability and fresh host evidence with the existing placement ranker. The specialist assessment compares a distinct outcome against task scope, mode limits, context and resource claims. An explicit recommendation record can bind an existing delegation contract. Review evidence and reported metrics stay project-local. [Advanced orchestration](advanced-orchestration.md).

## Comprehensive evaluation

The existing evaluation CLI reads a versioned package catalog and selects a trusted disposable worker and its independent oracle. The private Store holds opt-in trial manifests and bounded hashed artifacts. Reverification and comparison bind results to the case, input, environment and grading code. Native plans use exact manual approval. [Comprehensive evaluation](comprehensive-evaluations.md).
