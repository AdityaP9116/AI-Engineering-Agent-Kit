# AEK developer architecture and reading path

AEK maintains project-local workflow state and reviewed evidence. The host controls actual model execution, tool invocation, permissions and session lifetime. Optional integrations control their own credentials and availability. AEK recommendations and records can guide host actions within those boundaries.

## From objective to a recorded outcome

| Step | Source and responsibility |
| --- | --- |
| Discover project instructions | `installation.adapter_files` renders host-specific paths from canonical assets. The native host decides when to load them. [Installation](../src/aek/installation.py) · [Workflow skill](../src/aek/assets/skills/engineering-workflow/SKILL.md) |
| Resolve project and checkout | `core.settings` validates the committed TOML. `project_registry.status` checks the selected registered checkout before exposing data. A checkout's own Store holds private records. [Settings and Store](../src/aek/core.py) · [Registry](../src/aek/project_registry.py) |
| Select task or create a contract | `context_selection._select_task` resolves explicit IDs, recorded phase links and eligible candidates. `workflow.create` and `workflow_modules.create_contract` persist approved scope references and task choices through the existing CLI. [Context selection](../src/aek/context_selection.py) · [Modules](../src/aek/workflow_modules.py) |
| Explain settings and optional capability | `user_config.effective` resolves runtime settings. `management_cli.configure` can explain masked user defaults. `workflow_modules.task_context` reports relevant integrations and advisory task preferences. [Configuration](../src/aek/user_config.py) · [CLI](../src/aek/management_cli.py) |
| Retrieve narrowly | `context_cli.retrieve` chooses a route, passes remaining budget to candidate selection and optionally writes a named receipt. Local evidence is preferred where the selected route supports it. An external read has its own authorization. [Context CLI](../src/aek/context_cli.py) |
| Execute within host permission | The agent or operator runs work. `workflow.advance` records what happened. Modular code submission compares tracked/index and visible untracked changes to declared file scope. [Transitions](../src/aek/workflow.py) |
| Verify and close | Affected artifacts and applicable plan hashes are checked before transitions. Failed criteria return to diagnosis. A recorded handoff keeps project identity, evidence and next steps. `workflow_continuity.resume` checks current state from a new process. [Continuity](../src/aek/workflow_continuity.py) |

## Lessons

Work from L0 to L9. The trace and exercise in each row give a concrete way to check understanding in a disposable project.

| Lesson | Read and trace | Exercise and concept |
| --- | --- | --- |
| L0 Package and CLI | [Package metadata](../pyproject.toml) → [entry point](../src/aek/cli.py) `main`, `parser`, `run`. Trace `aek profile list`. | Find why this command works before project initialization. The installed entry point and project state have separate lifecycles. |
| L1 Configuration | [Settings](../src/aek/core.py) → [user defaults](../src/aek/user_config.py) → [registry](../src/aek/project_registry.py). Trace `config explain --compare-user-defaults`. | Compare a saved preference with an explicit project mode. Runtime Deep Research and Comprehensive task depth are separate. |
| L2 Storage | [Store](../src/aek/core.py) `transaction`, `put`, `required` → [workflow](../src/aek/workflow.py). | Trace a failed transition and find why state stays unchanged. A task belongs to the local database in one checkout. |
| L3 Context | [Context CLI](../src/aek/context_cli.py) → [selection](../src/aek/context_selection.py) → [knowledge](../src/aek/knowledge.py). | Compare phase-only and explicitly linked task reads. Locate the receipt write and measure selected bytes separately from provider tokens. |
| L4 Workflow | [Modules](../src/aek/workflow_modules.py) → [engine](../src/aek/workflow.py) → [resume](../src/aek/workflow_continuity.py). | Trace a research module and a scoped implementation. Explain why approval to use a plan does not change host permissions. |
| L5 Science | [Research phase](../src/aek/research.py) → [plan](../src/aek/scientific.py) → [evidence review](../src/aek/scientific_evidence.py). | Inspect a discovered source, a supported finding and a reproduced result. Decide which field says what the evidence actually establishes. |
| L6 Knowledge and memory | [Knowledge](../src/aek/knowledge.py) → [memory](../src/aek/memory.py) → [Notion sync](../src/aek/notion_sync.py). | Locate the source of truth for a decision and its synchronized copy. Episodic memory does not replace approval. |
| L7 Coordination | [Routing](../src/aek/routing.py) → [orchestration](../src/aek/orchestration_cli.py) → [environment](../src/aek/environment_registry.py). | Trace a model recommendation and a manual assignment. Find the point where native execution evidence is required for an outcome. |
| L8 Native adapters | [Rendering](../src/aek/installation.py) → [skill registry](../src/aek/skill_registry.py) → [workflow guidance](../src/aek/assets/skills/engineering-workflow/SKILL.md). | Compare the generated Codex and Claude entry points. Explain the separate meanings of installation, discovery and behavioral use. |
| L9 Upgrade and release | [Managed upgrade](../src/aek/project_upgrade.py) → [recovery example](../examples/installation_recovery.py) → [CI](../.github/workflows/ci.yml). | Find how an exact digest commits reviewed changes and how a pending journal continues after interruption. Central executable replacement and project file upgrades are separate. |

Phase A uses existing selectors, plans, receipts and managed skill generation. The [Phase A audit](audits/phase-a-reliability.md) records the original behavior and reasons for each correction.

## Observe a context operation

Trace an explicit task from [the context CLI](../src/aek/context_cli.py) to [selection and expansion](../src/aek/context_selection.py), then [task utilization](../src/aek/task_utilization.py). A named receipt checks its state before selection and compares the snapshot again inside the write transaction. The optional observation uses a savepoint in that transaction. The full selection is charged before compact rendering changes what the caller sees. An unnamed call can still record utilization after the local project opts in.

Trace a reviewed cumulative receipt from [usage observations](../src/aek/usage_observations.py) to [the orchestration task report](../src/aek/orchestration_outcomes.py). The task ID identifies local work. The assignment ID anchors reviewer evidence. Only imported metadata can support a native session association. Try the [installed fixture](../examples/phase_b_observability.py) in a disposable environment, then compare a snapshot, final total and duplicate event. [Operator commands and retention](task-observability.md)

## Build a reading path for one module

Use `aek intelligence understand src/aek/intelligence.py --change codebase-intelligence` to connect the command dispatch, retrieval design and local history. Follow from [the CLI dispatcher](../src/aek/cli.py) into [the reading path](../src/aek/codebase_understanding.py) and [native source scope](../src/aek/intelligence_source.py). Try the same command on a disposable, uninitialized Git repository. An eligible file yields excerpts and a reading path. An ignored or excluded path fails before it can be used as a source. Follow the [operator guide](codebase-intelligence.md#codebase-understanding) for the exercise and optional navigation.
