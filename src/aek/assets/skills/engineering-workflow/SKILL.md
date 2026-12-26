---
name: aek-engineering-workflow
description: Use for substantive engineering changes from scoping through completion.
---

# Engineering workflow

## Trigger

Use for substantive engineering changes from scoping through completion.

## Inputs

Objective, acceptance criteria, risk and any approved OpenSpec change.

## Procedure

Start existing work with `aek context retrieve --level 0` without a receipt. If several tasks are eligible, select the intended ID and inspect it with `aek workflow context TASK --resume`. For substantial retrieval, supply the exact `--workflow` and add a named `--receipt` when you need bounded expansion and accounting. Use `aek config explain --compare-user-defaults` to diagnose preference overrides. Status, learning and small source questions can stay read-only without creating a task.

Identify the requested activity and stopping point. For a change to code, follow [the steps below](#a-change-to-code). For other work, use `aek workflow catalog` to select one module or recipe, then `aek workflow context TASK` to find its scoped contract and relevant skill. If that skill isn't installed, read it with `aek skills read NAME`. Research, planning and review requests end at their reviewed artifact. For example, research without implementation starts with `aek workflow start TASK --module research --objective OBJECTIVE --criterion CRITERION`.

Use `aek workflow step` to understand, diagnose, plan, submit or execute, verify, review and record. Submit evidence for non-implementation modules. They take no code, also when the module is optimization or debugging. Change code in a task without `--module`. The implementation module of a recipe takes code too, but needs its exact files and a reviewed plan first, and an `execute` step before the handoff to the verifier. Reuse the applicable reviewed plan or approved OpenSpec change before implementation. Use Superpowers only when the task names it, even if it is installed. Then follow its procedures inside that plan, with the owner's authorization. Continue a composed recipe explicitly with `next`.

For a returning task, use `aek workflow list` and `aek workflow context TASK --resume`. Retrieve an exact linked artifact with `aek workflow artifact REF --task TASK`. Record a task-bound handoff before pausing or completing a reviewed module.

## A change to code

The owner approves the test, the plan and the merge. Show each preview, then wait for the owner's yes. Never approve in the owner's place. If the owner is away, say what is waiting and go on with work that doesn't need it.

1. Start with `aek workflow start TASK --objective TEXT --criterion TEXT`, then record understand, diagnose and plan. For a small job, add `--small --step TEXT` with one criterion and one to three steps, and skip those three events. A small job needs no verifier while its change stays small. For anything else, run `aek vault check` now. If no vault is set, ask the owner for a private folder outside the repository and run `aek vault set PATH`, because notes need it.
2. Create a Git branch. Write the test for the criteria first and commit only that. Preview it with `aek check set TASK --data .aek/local/TASK-test.json`. That file names `command`, `criteria`, the `locked` test files, and in `expect` a line that is printed only when the test really passed, such as `12 passed in`. After the yes, run the same command again with `--approve DIGEST --approved-by OWNER`.
3. Preview the plan with `aek workflow approve TASK`, which shows the approved test too. After the yes, run the command under `to_approve` with the owner's name. A changed test or plan needs a new yes.
4. Build in that branch and commit the change. For a small job, record execute. AEK then measures the change. If `needs_verifier` is empty, run `aek check run TASK`, ask the owner to read the diff, record verify and review, and go on with step 7. If it lists reasons, continue with step 5.
5. For everything else, join with `aek agent join TASK --seat lead`. Hand the commit over with `aek note send handoff --to verifier --commit HEAD`, which also records execute. `aek note send --help` shows the parts of each note. The separate verifier is a new session that the owner opens in its own Git worktree. Don't play the verifier yourself, also not through a subagent.
6. The verifier runs `aek agent join TASK --seat verifier`, reads the handoff, closes it with `aek note done ID --outcome accepted` and checks out that commit. It runs the approved test with `aek --root MAIN_CHECKOUT check run TASK --commit ID` and sends `aek note send review` with `--verdict` and `--check`. The lead reads the review and closes it with `aek note done ID --outcome confirmed`.
7. Preview the merge with `aek merge TASK`, show its card, and wait for that yes too. Don't use `git merge`, `git push` to main or GitHub's merge button instead.
8. Create the final handoff with `aek handoff create ID --data -` and finish with `aek workflow step TASK record`.

Once agents have joined, pass the name that joining printed as `--as` with every step and note. When a line says that notes are waiting, use `aek note list` and `aek note read ID`.

Each `aek workflow step TASK EVENT --data -` reads JSON:

- understand: `{"scope": "TEXT"}`
- diagnose: `{"observation": "TEXT", "hypothesis": "TEXT", "experiment": "TEXT", "result": "TEXT", "evidence": "TEXT"}`
- plan: `{"steps": ["TEXT"]}`, and `revision_reason` after a failed attempt
- execute: `{"summary": "TEXT"}`
- verify: `{"results": {"CRITERION": {"passed": true, "evidence": "TEXT"}}}`
- review: `{"disposition": "accepted", "reviewer": "NAME", "evidence": "TEXT"}`, or `changes-required` with `findings`
- record: `{"handoff": "ID", "summary": "TEXT"}`. The handoff itself needs `task_id`, `objective` and `next_action`

## Output

A durable workflow with test evidence, review and a handoff.

## Repository evidence

Use aek-codebase-intelligence to identify affected paths and verify the proposed change against original source. Record verified findings using the existing workflow and knowledge records.

## Verification

Check every criterion against a relevant test or artifact. Review unresolved findings before record.

## On error

Return to diagnosis on failed verification. Record a resolution before resuming blocked work.

## Resources and permissions

Use one primary agent in Balanced mode, plus the verifier of a change to code, and keep host permission boundaries.

For an approved isolated assignment, follow `aek skills read aek-environment-coordination`. The parent workflow retains its verification and review gates.
