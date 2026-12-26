---
name: aek-session-handoff
description: Use when pausing or finishing a meaningful engineering milestone.
---

# Session handoff

## Trigger

Use when pausing or finishing a meaningful engineering milestone.

## Inputs

Objective, completed work, modified files, tests, decisions, issues, questions and sources.

## Procedure

Create a JSON record with aek handoff create. Include the workflow task_id, evidence links and one concrete next action. Say which yes from the owner is still open, such as the plan, the test or the merge. To pass a commit to the verifier or a builder of the same task, use `aek note send handoff` instead.

## Output

A compact local handoff that another agent can resume.

## Verification

Read the saved handoff and verify its source links and test descriptions.

## On error

Record incomplete verification and known blockers explicitly.

## Resources and permissions

Exclude secrets and sensitive data. Publishing to Notion requires write approval.

For assigned work, use delegate handoff to carry the approved scope, pinned Git base, and verification requirements.
