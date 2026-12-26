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

Identify the requested activity and stopping point. Use `aek workflow catalog` to select one module or recipe, then `aek workflow context TASK` to find its scoped contract and relevant skill. If that skill isn't installed, read it with `aek skills read NAME`. Research, planning and review requests end at their reviewed artifact. For example, research without implementation starts with `aek workflow start TASK --module research --objective OBJECTIVE --criterion CRITERION`.

Use `aek workflow step` to understand, diagnose, plan, submit or execute, verify, review and record. Submit evidence for non-implementation modules. They take no code, also when the module is optimization or debugging. Change code in a task without `--module`, or in the implementation module of a recipe. Reuse the applicable reviewed plan or approved OpenSpec change before implementation. Use Superpowers only when the task names it, even if it is installed. Then follow its procedures inside that plan, with the owner's authorization. Continue a composed recipe explicitly with `next`.

For a returning task, use `aek workflow list` and `aek workflow context TASK --resume`. Retrieve an exact linked artifact with `aek workflow artifact REF --task TASK`. Record a task-bound handoff before pausing or completing a reviewed module.

## A change to code

The owner approves the test, the plan and the merge. Show each preview, then wait for the owner's yes. Never approve in the owner's place. If the owner is away, say what is waiting and go on with work that doesn't need it.

1. Start with `aek workflow start TASK --objective TEXT --criterion TEXT`, then record understand, diagnose and plan. For a small job, add `--small --step TEXT` with one criterion and one to three steps, and skip those three events.
2. Preview the test with `aek check set TASK --data test.json`. It names `command`, `criteria`, the `locked` test files, and in `expect` a line that is printed only when the test really passed, such as `12 passed in`.
3. Preview the plan with `aek workflow approve TASK`. It shows the approved test too, so get that yes first. After each yes, run the command that the preview prints, with the owner's name. A changed test or plan needs a new yes.
4. Build in a Git branch and commit everything. For a small job, record `execute`. AEK then measures the change and shows `needs_verifier`. If that is false, run the test as in step 6, record verify and review yourself, and go on with step 7.
5. For everything else, join with `aek agent join TASK --seat lead`. Hand the commit over with `aek note send handoff --to verifier --commit HEAD`, which also records `execute`. The separate verifier is a new session that the owner opens in its own Git worktree. It runs `aek agent join TASK --seat verifier` and accepts the handoff. Don't play the verifier yourself, also not through a subagent.
6. Run `aek check run TASK`. AEK runs the approved test on a clean copy of that commit. The verifier then sends `aek note send review` with `--verdict` and `--check`.
7. Preview the merge with `aek merge TASK`, show its card, and wait for that yes too. Don't use `git merge`, `git push` to main or GitHub's merge button instead.
8. Create the final handoff and finish with `aek workflow step TASK record`.

Once agents have joined, pass the name that joining printed as `--as` with every step and note. When a line says that notes are waiting, read them with `aek note list` and `aek note read ID`.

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
