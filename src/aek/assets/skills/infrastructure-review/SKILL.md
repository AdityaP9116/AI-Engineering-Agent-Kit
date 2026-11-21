---
name: aek-infrastructure-review
description: Use when reviewing infrastructure, deployment or container changes.
---

# Infrastructure review

## Trigger

Use when reviewing infrastructure, deployment or container changes.

## Inputs

Infrastructure scope, environment, least-privilege expectations and rollback plan.

## Procedure

Review access boundaries, validate configuration, build locally where possible, and check backups and rollback. Keep deployment gated by explicit approval.

## Output

A scoped defensive review with validation and rollout evidence.

## Verification

Check rollback assumptions and validate configurations without production changes.

## On error

Report failed validations and retain original diagnostics.

## Resources and permissions

Use approved environments. Obtain authorization for deployments, destructive actions and production access.
