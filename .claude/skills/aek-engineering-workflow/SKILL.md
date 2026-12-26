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

Use `aek workflow step` to understand, diagnose, plan, submit or execute, verify, review and record. Submit evidence for non-implementation modules. Reuse the applicable reviewed plan or approved OpenSpec change before implementation. Use Superpowers only when the task names it, even if it is installed. Then follow its procedures inside that plan, with the owner's authorization. Continue a composed recipe explicitly with `next`.

For a returning task, use `aek workflow list` and `aek workflow context TASK --resume`. Retrieve an exact linked artifact with `aek workflow artifact REF --task TASK`. Record a task-bound handoff before pausing or completing a reviewed module.

## Output

A durable workflow with test evidence, review and a handoff.

## Repository evidence

Use aek-codebase-intelligence to identify affected paths and verify the proposed change against original source. Record verified findings using the existing workflow and knowledge records.

## Verification

Check every criterion against a relevant test or artifact. Review unresolved findings before record.

## On error

Return to diagnosis on failed verification. Record a resolution before resuming blocked work.

## Resources and permissions

Use one primary agent in Balanced mode and keep host permission boundaries.

For an approved isolated assignment, follow `aek skills read aek-environment-coordination`. The parent workflow retains its verification and review gates.
