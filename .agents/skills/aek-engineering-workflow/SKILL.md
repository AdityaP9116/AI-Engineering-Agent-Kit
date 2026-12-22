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

Identify the requested activity and stopping point. Use `aek workflow catalog` to select one module or recipe, then `aek workflow context TASK` to find its scoped contract and relevant skill guidance. Research, planning and review requests end at their reviewed artifact. For example, research without implementation starts with `aek workflow start TASK --module research --objective OBJECTIVE --criterion CRITERION`.

Use `aek workflow step` to understand, diagnose, plan, submit or execute, verify, review and record. Submit evidence for non-implementation modules. Reuse the applicable reviewed plan or approved OpenSpec change before implementation. Continue a composed recipe explicitly with `next`.

## Software execution discipline

Before scoped implementation, inspect native skills in the actual session and run `aek integrations --project --environment ENV` for the intended host, or omit the environment for a local overview. Use the native lane when that authorized host exposes Superpowers. Invoke the relevant native skills for test-driven development, systematic debugging when needed, verification before completion and review. Keep their planning inside the approved OpenSpec or reviewed AEK plan, not in a second authority. Agent dispatch, new worktrees, network, installation and publication still require their existing approvals; leave optional network-backed visuals disabled unless separately authorized.

At the implementation `plan` step include `"execution_discipline":{"lane":"native-superpowers","provider":"codex","environment":"ENV"}` (or provider `claude`). If the host cannot provide current native discovery, use `"execution_discipline":{"lane":"degraded-offline","reason":"No authorized native plugin in this session"}`. Include provider and environment on that fallback if you are using a known host. State the limitation; do not install the plugin as a side effect.

In the bundled degraded lane, restate the approved criterion and smallest change, capture a failing test or reproducible baseline before editing where practical, isolate the first failing boundary, implement the minimal fix, rerun targeted and regression checks, review scope and record unresolved evidence. Explain when a failing test cannot be produced rather than inventing one.

At `execute`, include a short sanitized `discipline_evidence` reference naming the native procedures actually used and where their evidence can be checked, or to the bundled baseline, verification and review practices applied. Neither a catalog listing nor an operator note is independent verification of native use. Finish AEK verification, review and handoff in either lane. Questions, documentation and read-only stages do not need this implementation preflight.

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

Use the environment-coordination skill for an approved isolated assignment. The parent workflow retains its verification and review gates.
