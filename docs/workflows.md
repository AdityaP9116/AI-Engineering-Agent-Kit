# Engineering and research workflows

## Engineering

`aek workflow start task-id --objective "Fix tail indexing" --criterion "matches reference"` records explicit acceptance criteria. Use `--data` for task classification, complexity and risk. Classification and recommendations are based on declared task metadata.

Run `aek workflow step task-id EVENT --data INPUT.json`. Inputs are project-relative files or `-` for standard input. See the [executable demo](../examples/demo.py) for a complete invocation using stdin.

| Event | Stage entered | Required evidence |
|---|---|---|
| understand | DIAGNOSE_OR_RESEARCH | Scope |
| diagnose | PLAN | Observation, hypothesis, experiment, result, evidence reference |
| plan | EXECUTE | Short steps or an approved OpenSpec change, plus a revision rationale after an attempt |
| execute | VERIFY | The owner's yes to the current plan, an implementation summary and optional artifacts |
| verify | REVIEW or DIAGNOSE_OR_RESEARCH | Evidence and a pass/fail value for every criterion |
| review | RECORD or DIAGNOSE_OR_RESEARCH | Reviewer, review evidence, and disposition. Findings required when changes are needed |
| record | COMPLETE | Existing handoff tied to the workflow and a record summary |
| block / resume | BLOCKED / prior stage | Blocker reason and resolution |
| rediagnose | DIAGNOSE_OR_RESEARCH | Reason to revise a plan accepted for implementation |

The owner approves the plan with `aek workflow approve TASK`, and `aek workflow start TASK --small` starts a small job that needs no separate verifier. [Plan approval and small jobs](plan-approval.md)

When the task reaches RECORD, `aek merge TASK` tests the exact result and asks the owner for one yes to merge it. [Merging into main](merging.md)

Failed verification reopens diagnosis. Repeating the same hypothesis requires new evidence and a new diagnostic experiment or result. After two unsuccessful attempts under a normalized hypothesis, a different evidence-backed hypothesis is required. Evidence validity and reviewer identity depend on the people and tools recording them. Every verification result carries a proof level. Typed evidence is `self-reported`. If you approve a test for the task, AEK runs it on a clean copy of the commit and refuses a pass that its own run does not support. The workflow runs no other command. [Approved tests and proof levels](checks.md)

## Standalone modules and recipes

For existing work, start with `aek context retrieve --level 0` to inspect the project and candidate tasks without recording a receipt. Select the intended task if several qualify. Use `aek workflow context TASK --resume` for its contract, evidence and approval checks. For a focused scientific read, pass `--phase PHASE` and add `--workflow TASK` only when you intend to inspect both records. Add `--receipt KEY` for bounded persistence and expansion when needed.

Complexity 3 alone does not require an implementation specification for explicit research, planning or verification modules at risk 1–2 when no formal change is linked. Risk 3, explicit formal changes and the existing major-work rules for implementation, experimentation and legacy workflows keep their approval requirements. An operator must still follow project policy and the permissions for each external action.

Use `aek workflow catalog` for the twelve contracts and reusable recipe sequences. A plain `workflow start` still uses the original lifecycle, and `aek workflow context TASK --resume` reopens it as well. The scoped `workflow context TASK` view and the file-scope checks need a module or recipe. Choose one `--module` or `--recipe` to use the modular path.

~~~sh
aek workflow start research-task --module research --objective "Evaluate candidate inputs" --criterion "Source-backed synthesis reviewed"
aek workflow context research-task
aek workflow list
~~~

Use `--data task.json` or JSON on stdin for an optional `contract` object. Keep routing inputs at the top level, as before. The contract accepts `constraints`, `non_goals`, `deliverables`, `verification`, existing workflow IDs in `dependencies` and same-project references in `inputs`. Set `capability` (core, full, custom), `depth` (lightweight, balanced, comprehensive), `autonomy` (guided, collaborative, autonomous) and `resources` (economical, balanced, maximum) independently. Defaults are Core, Balanced depth, Collaborative and Balanced resources. Custom may list selected `integrations`. The advisory choices give the operator or host guidance. Native permissions and enforceable host limits still govern execution.

In Codex or Claude Code, ask for the activity and its stopping point. “Research the design alternatives and stop after reviewed findings” maps to `--module research`. “Review without changing source” maps to `--recipe code-review`. “Continue the complete engineering workflow” maps to `--recipe complete` for a new task, or `aek workflow context TASK --resume` for an existing one. The bundled engineering workflow skill directs the host to the selected contract. These are operator instructions for the supported CLI path. Native behavioral compliance needs its own evidence.

After failed verification, read the recorded criterion evidence, diagnose the cause, and provide a revised plan with a `revision_reason`. A later pass preserves the earlier failed event in `aek workflow show TASK`.

1. Start with `workflow context KEY` for the current contract, project orientation, relevant role and skill, and task-specific artifact pointers. Follow the returned reader command for an exact artifact. Use `aek context retrieve` for focused retrieval and `aek intelligence query TERM --backend native` for source. Broaden only when the result leaves a concrete gap.
2. Record understand, diagnose and plan with the normal `workflow step` commands. Use existing exact OpenSpec approval via `--change` where required. To prepare for a later standalone implementation, give the planning contract `planned_files`. An implementation contract names its exact writable `files`, starts from a clean committed Git checkout, and uses either current OpenSpec approval or a completed planning task with corresponding objective, criteria and file scope. An explicit composed recipe can reuse its own reviewed planning stage.
3. Only `implementation` and a plain `workflow start` take code. `aek workflow catalog` shows this as `takes_code`. Submit local research or other non-code work with `workflow step KEY submit --data INPUT.json`. Provide a `summary` and `outputs`, for example `["phase:my-research"]`. Research and experimentation require a completed, source-linked synthesis via the existing research commands. Other modules use reviewed `knowledge:ID` records. A completed `workflow:ID` can link prior reviewed work. Implementation uses `execute` with source scope and outputs. AEK records evidence and checks the submitted Git snapshot. The engineer or authorized native host makes edits and runs tests.
4. Verify every criterion, record the review, and create a task-bound `handoff`. Record it with the existing `record` step. An accepted standalone module then stops at `COMPLETE`. A recipe stops at `MODULE_COMPLETE` before each subsequent module. Run `workflow step KEY next --data next.json` with an empty JSON object only when the next activity is wanted. The last module ends at `COMPLETE`.
5. Changed inputs, incomplete dependencies, stale approvals, off-scope changes or a changed submitted Git snapshot prevent progression. Failed criteria return the task to diagnosis. An accepted handoff carries the pinned module output references and original task identity in the workflow record. Record unresolved gaps in the handoff. Open the same project and run `aek workflow context KEY --resume` to compare current state with the handoff. Read exact linked evidence with `aek workflow artifact REF --task KEY`. [Knowledge and session continuity](knowledge-continuity.md)

Core proposes only local fallback. Full and Custom inspect relevant catalog entries without activating them. An installed executable is still subject to configuration, authorization and qualification. Prefer local source, existing decisions and reviewed evidence for offline work. A role is a responsibility and may be performed by the primary agent. Use existing authorization for manual specialist assignments.

The Git submission guard covers changes visible in index, worktree, committed history relative to the baseline and unignored files. It is a point-in-time check. Native permissions and independent review remain responsible for reads, ignored data, and temporary filesystem effects. Non-implementation module operations record local evidence only and cannot use the modular implementation event. [Canonical module model](release-v1.md#product-configuration-and-workflow-model)

### Tasks that take no code

The other modules, such as `optimization`, `debugging` and `documentation`, hand in a record. Nobody approves a plan, runs a test or reviews code there. So AEK refuses `submit`, a passing `verify`, an accepted `review` and `record` if files changed since the task began, and names them. In a recipe with `implementation`, only that module may change files.

These don't count:

- `.md`, `.rst` and `.adoc` files, `.gitignore` and `.openspec.yaml`. Instructions for agents, such as `AGENTS.md` and everything in `.claude` or `.github`, do count.
- Commits on `origin/main`, merges that [`aek merge`](merging.md) made, and commits of a code task whose review passed. AEK knows such a commit only if that task had an [approved test](checks.md).
- Files that are as they were when the task began, including edits that nobody had committed yet.

Put logs and measurements that a run writes in `.gitignore`.

If the change belongs to this work, start a plain task for it with `aek workflow start`. If it doesn't, check out the starting commit that the message names and submit the record from there. Bring along any report that you committed after it.

**What this doesn't stop.** AEK looks at the checkout that `--root` names, from the moment the task began. It doesn't notice code that stays on another branch or in another worktree, or code committed before the task was started. A plain `git merge` can still bring that in. Ignored files, edits inside a submodule that already had some, and tasks started before this version aren't noticed either. Folders without a Git commit aren't checked.

## OpenSpec and Superpowers

Significant changes require an approved OpenSpec change. Create the proposal, design, task list and spec deltas with OpenSpec's native workflow. When the 2.x CLI is installed, `aek openspec check change-id` runs `openspec validate change-id --strict`. After actual review, use `aek openspec approve change-id --approved-by reviewer`, then pass `--change change-id` to workflow start. A same-ID approved plan is picked up automatically. Task checkbox completion does not change the approved fingerprint. An edited requirement, task description or design needs reapproval.

Use OpenSpec to sync specifications and archive completed changes. Superpowers is off by default, because its planning, debugging and review steps overlap with AEK's own. An agent uses it only when the task names it, also if the plugin is installed. Name it in the objective, or select it when you start the task:

~~~sh
echo '{"contract": {"capability": "custom", "integrations": ["superpowers"]}}' | aek workflow start my-task --module planning --objective "Plan the change" --criterion "Plan reviewed" --data -
~~~

`aek workflow catalog` lists it under `integrations_only_when_named`. The Full capability no longer includes it. `aek workflow context` shows its readiness only if you select it this way, in a planning or implementation module. With a name in the objective alone, the agent reads it there. AEK can't stop a host from loading an installed plugin. To rule it out, turn the plugin off in Claude Code or Codex. The local transition engine reflects evidence documented through the CLI. Native agent work outside it remains governed by repository instructions and host permissions. [OpenSpec workflow](https://github.com/Fission-AI/OpenSpec/blob/main/docs/workflows.md), [Superpowers](https://github.com/obra/superpowers).

## Research

`aek research new-phase PHASE --data phase.json` accepts an objective, questions, optional methods and assumptions, related references and a prior phase ID. Use `aek research add PHASE KIND ID --data FILE.json` for typed records.

| Kind | Required fields |
|---|---|
| source | title, reference, method, limitations |
| hypothesis | claim, prediction, falsifier |
| finding | claim, basis, confidence, limitations, evidence IDs |
| experiment | hypothesis ID, method, baseline, metric, configuration, stop_condition |
| result | experiment ID, observed result, limitations, artifact |
| decision | choice, rationale, reversal_condition, evidence IDs |

Advance with `aek research advance PHASE --data FILE.json`. Discovery needs a source. Analysis needs a hypothesis and a cited finding. Experimental synthesis needs observed results or an explicit disposition where results are absent or incomplete. Empirical findings require a result linked to an artifact. Completion requires a synthesis, limitations, confidence, evidence IDs and next action. Confidence is low, medium or high, and next_action is required when advancing.

Read the complete phase with `aek research show PHASE`. Follow-up phases may share references across authorized projects. Store quantitative results only when observed. For pre-experimental work, report expectations as theory or inference and identify the missing observations. A managed Notion portfolio can store approved phase snapshots with source, evidence, decision and experiment records.

## Assigned work in another environment

Use an approved parent plan, check execution eligibility and shared resources, and prepare a native Git worktree for writable assignments. Begin with a read-only recommendation for a distinct specialist question, then approve the exact delegation preview. Record returned evidence and primary review before attributing an outcome. [Advanced orchestration](advanced-orchestration.md) · [Workspace and delegation commands](environment-coordination.md).

## Extending project skills

Search the existing library before creating or importing a skill. Add evaluation evidence and an exact installation approval under the parent engineering workflow. [Skill lifecycle](skill-management.md).

## Resuming with session memory

Start with the project snapshot, workflow and validated knowledge. In projects with approved memory, use `aek memory context` to recover relevant episodes and `aek memory resume` for a prior session. Check historical failures against the current revision and preserve the existing re-diagnosis gate. Record the actual outcome at session close. [Session memory](session-memory.md).

## Scientific evidence and experiment handoff

Review the research question, source selection and stopping conditions in the phase plan. Check original provenance before using an excerpt as claim evidence. Where an experiment needs implementation, use the research handoff preview to start the existing engineering workflow with a linked manifest and approved OpenSpec change. [Scientific research workflow](scientific-research.md).

## Selecting task context

Use `aek context retrieve --level 0` to locate the active task. Select one focused route and pass a named receipt to share its budget across evidence and expansion. For an engineering failure, retrieve the original log and use its hash-checked lines in the Verify and Record stages. For a handoff, prefer exact source references or a small Git diff. [Context optimization workflow](context-optimization.md).

## Approving framework upgrades

Preview the selected checkout with `aek upgrade`. Review expected hashes and preserved customizations before approving the digest. Verify the resulting inventory and retain the receipt for rollback. A pending operation accepts its original digest after a partial interruption. [Management and recovery commands](central-management.md).
