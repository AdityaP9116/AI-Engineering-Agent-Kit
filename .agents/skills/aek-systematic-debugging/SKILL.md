---
name: aek-systematic-debugging
description: Use when an observed defect needs diagnosis or an implementation attempt failed.
---

# Systematic debugging

## Trigger

Use when an observed defect needs diagnosis or an implementation attempt failed.

## Inputs

Actual symptom, expected result, environment and smallest available reproduction.

## Procedure

For a software change, follow the engineering workflow's execution discipline. Use native Superpowers systematic-debugging in the authorized, currently discoverable host; otherwise record degraded-offline and use the following bundled procedure. Trace the first failing boundary, write one falsifiable hypothesis and run the smallest discriminating test. Record the observation and result in aek workflow step diagnose. Read-only diagnosis does not require a plugin.

## Output

A reproducible observation and evidence for one targeted change.

## Repository evidence

Use aek-codebase-intelligence for targeted symbol references, graph relationships and original source when a failure crosses components. Verify leads with diagnostic evidence before changing code.

## Verification

Reproduce the original failure and rerun after the fix, then check nearby behavior.

## On error

Reassess after two failed attempts under the same hypothesis. Preserve original logs.

## Resources and permissions

Use aek context summarize for local logs. Obtain permission before testing external systems or operating hardware.
