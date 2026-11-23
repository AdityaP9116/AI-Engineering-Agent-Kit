# Engineering and research workflows

## Engineering

`aek workflow start task-id --objective "Fix tail indexing" --criterion "matches reference"` records explicit acceptance criteria. Use `--data` for task classification, complexity and risk. Classification and recommendations are based on declared task metadata.

Run `aek workflow step task-id EVENT --data INPUT.json`. Inputs are project-relative files or `-` for standard input. See the [executable demo](../examples/demo.py) for a complete invocation using stdin.

| Event | Stage entered | Required evidence |
|---|---|---|
| understand | DIAGNOSE_OR_RESEARCH | Scope |
| diagnose | PLAN | Observation, hypothesis, experiment, result, evidence reference |
| plan | EXECUTE | Short steps or an approved OpenSpec change, plus a revision rationale after an attempt |
| execute | VERIFY | Implementation summary and optional artifacts |
| verify | REVIEW or DIAGNOSE_OR_RESEARCH | Evidence and a pass/fail value for every criterion |
| review | RECORD or DIAGNOSE_OR_RESEARCH | Reviewer, review evidence, and disposition. Findings required when changes are needed |
| record | COMPLETE | Existing handoff tied to the workflow and a record summary |
| block / resume | BLOCKED / prior stage | Blocker reason and resolution |
| rediagnose | DIAGNOSE_OR_RESEARCH | Reason to revise a plan accepted for implementation |

Failed verification reopens diagnosis. Repeating the same hypothesis requires new evidence and a new diagnostic experiment or result. After two unsuccessful attempts under a normalized hypothesis, a different evidence-backed hypothesis is required. Evidence validity and reviewer identity depend on the people and tools recording them. The workflow does not run arbitrary user commands.

## OpenSpec and Superpowers

Significant changes require an approved OpenSpec change. Create the proposal, design, task list and spec deltas with OpenSpec's native workflow. When the 2.x CLI is installed, `aek openspec check change-id` runs `openspec validate change-id --strict`. After actual review, use `aek openspec approve change-id --approved-by reviewer`, then pass `--change change-id` to workflow start. A same-ID approved plan is picked up automatically. Task checkbox completion does not change the approved fingerprint. An edited requirement, task description or design needs reapproval.

Use OpenSpec to sync specifications and archive completed changes. Use Superpowers for brainstorming, systematic diagnosis, TDD, execution, verification and review within the approved plan. The local transition engine reflects evidence documented through the CLI. Native agent work outside it remains governed by repository instructions and host permissions. [OpenSpec workflow](https://github.com/Fission-AI/OpenSpec/blob/main/docs/workflows.md), [Superpowers](https://github.com/obra/superpowers).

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
