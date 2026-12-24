# Engineering knowledge and session continuity

## Where records belong

| Owner | What to read or record there |
| --- | --- |
| Git | Source, documentation, committed instructions, configuration and revision history. Use an exact revision and tracked path when the claim depends on those bytes. |
| OpenSpec | Requirements, reviewed change artifacts and acceptance criteria. AEK records approval against the specification fingerprint. |
| Local project store | Research phases and sources, decisions, task contracts, plans, verification, handoffs and links to evidence. A workflow can refer to another local task without copying its history. |
| Episodic memory | Scoped historical experiences, debugging observations and lessons. Review the observation and current source before relying on it. |
| Notion V2 | Optional human-readable portfolio, reviewed shared documentation and explicitly synced project records. Local IDs and service-side links retain their provenance. |
| Native source lookup, Graphify and Serena | Targeted Git source, graph or semantic navigation. Git remains the authority for source bytes. |
| Handoff | A task pointer, concise findings or blockers, and one next action. Workflow events and artifacts hold evidence for each completed step. |

## Work across sessions

1. Before researching, search reviewed local project knowledge with `aek context retrieve TERM --intent history --level 2 --budget 900`. Use `aek research list` to select a known phase. Retrieve a particular hypothesis, source or finding with `aek research show PHASE --item ITEM`. For current scientific search, use `aek context retrieve TERM --intent science --phase PHASE --level 2`.
2. Use the normal research stages to record the question, sources, limitations, assumptions and hypotheses. Use a reviewed synthesis to link the cited findings and open research gaps. `aek workflow artifact phase:PHASE` returns the synthesis and a bounded set of cited evidence. Check the finding's basis and confidence, its exact citation review where present, and any contradictory citations or declared limitations. A hypothesis stays tentative. Legacy findings can record cited interpretations without an exact excerpt or current byte check.
3. In a separate planning or architecture task, put `phase:PHASE`, `knowledge:DECISION` or `workflow:PRIOR_TASK` in `contract.inputs`. Declare `contract.dependencies` for required tasks. Record an architecture decision using `aek knowledge add DECISION --data DECISION.json`, with `kind: decision`, alternatives, reversal conditions and supporting sources. A validated decision also names its approver. To replace it, use a new validated decision with `supersedes` set to the old key. Read a linked input with `aek workflow artifact phase:PHASE --task PLAN`.
4. For implementation, use a current OpenSpec approval or a reviewed matching planning task. Read the plan and its scope with `aek workflow artifact workflow:PLAN --task BUILD`. Include the exact writable file scope and run native source lookup for focused source. Submit implementation evidence at the normal execute step. A later verification task can read `aek workflow artifact workflow:BUILD --task VERIFY` for the retained changed paths, fingerprint and verification results. A delivery task can link the completed verifier in the same way.
5. At a pause or review, run `aek handoff create HANDOFF --data HANDOFF.json` so the record has `task_id`, `objective` and `next_action`. Include relevant source pointers, findings, tests and open issues. The optional fields are lists: `sources`, `completed`, `modified_files`, `tests`, `decisions`, `issues`, `findings` and `questions`. A handoff with any other field is refused and nothing is saved, because the next agent would never see it. A task-bound handoff captures Git revision and a working-state observation along with the stage and any module. Continue to use the normal record step to finish a reviewed module.

### Resume one task

```text
aek workflow list
aek workflow context TASK --resume
aek context retrieve --workflow TASK --level 0
aek context retrieve --workflow TASK --intent handoff --level 1
aek workflow artifact workflow:PLAN --task TASK
```

Open the same initialized project. The resume view checks the newest handoff for the chosen task, current Git state, pinned input and output references, dependencies, plan applicability and recorded verification. It displays newer task activity and marks missing handoffs or older handoffs without a Git observation. If an open task or its Git state changed after the handoff, for example through a later commit, `handoff_state` is `stale-capture`. The view still shows the handoff's `next_action` and `summary`, with a `stale_note` that says they are older, and the top-level `next_action` asks you to resolve the listed checks first. Review any flagged changes and then use the ordinary workflow step. Resume is a read-only view, and the existing workflow transitions still enforce review and authorization.

Tasks started without a module or recipe resume the same way, with an empty scope and no pinned references. They have no reviewed code snapshot, so Git drift is measured from the handoff, and edits inside an untracked file are not detected. Stage or commit new files before the handoff. Create the final handoff after the accepted review, because resume flags a completed task whose recorded handoff is older. Versions through 1.0.1 cannot resume these tasks. After an upgrade, their earlier handoffs carry no Git observation, so resume lists checks to resolve. For an open task, a fresh handoff clears those checks.

Use the context budget for discovery. Level 0 prioritizes the contract. Level 1 adds project orientation and the task-bound handoff. Level 2 searches relevant records. For code or symbol evidence at level 3, prefer exact native Git paths and use an available approved optional backend if useful. Broader level 4 packages require an explicit scope and reason. Exact artifact reads are deliberate record lookups. Select an individual research item or workflow record before expanding the investigation. [Context commands](context-optimization.md) · [Workflow commands](workflows.md)

## Current and historical evidence

`workflow artifact` reads the current local row and shows recorded pins when `--task` is used. A changed digest, rejected or superseded decision, incomplete phase or invalidated research source prevents reuse as if it were the original current input. Linked workflow inputs and their recorded OpenSpec fingerprints are rechecked. Missing records retain an actionable diagnostic in resumption. Historical observations, exact citations and independently recorded dispositions remain accessible through their existing records. A history row's content hash identifies the bytes. It does not establish the truth of operator reports or grant permission.

The Git handoff observation covers revision, branch, tracked index and worktree diffs and the set of visible untracked paths. It omits ignored files and untracked file contents. The existing implementation gate separately checks scoped output bytes. A handoff comparison is a point-in-time check. A later checkout or a reset may require fresh evidence even if a familiar branch label is present.

## Optional services and portable knowledge

The same commands and JSON work manually from Windows and Ubuntu, or as operator instructions in Codex and Claude Code. Use `aek memory status` and `aek memory search TERM --task TASK --limit 5` for eligible history when memory is enabled. Native host behavior and external workers have separate qualification. [Session memory](session-memory.md)

Use `aek notion status` and `aek notion sync KIND KEY --dry-run` to inspect optional synchronization. Actual CLI writes require `--approve-write`, a configured project portfolio, a scoped integration and `AEK_NOTION_TOKEN`. The official host MCP has its own authorization. Local commands remain usable without the token or a reachable workspace. Existing Notion conflict checks protect independently edited content. The historical live audit applies to that exact setup. Phase 15 uses offline previews and mocked REST coverage. [Notion setup and limitations](notion-v2.md) · [Historical live audit](audits/notion-v2-live-validation.md)

Keep project state private by default. Existing cross-project memory search needs explicit source-owner allowlisting and a focused request. Reviewed memory exports support matching project and repository identities. To reuse a technique elsewhere, review a permitted source and create a new decision or validated knowledge record in the receiving project with explicit provenance and applicability limits. There is no general cross-project reviewed promotion or shared mutable record. [Reviewed memory promotion](session-memory.md#promote-validated-knowledge)

## Back up and restore

Stop all writers. Preserve the complete private project directory, project TOML and corresponding managed file generation. Keep the replacement and original copies until the restored checkout passes `aek validate` and known-task resumption, plan and artifact checks. Keep secrets outside the copy and use the same verified checkout identity. [Backup and restore procedure](central-management.md#backup-and-restore)
