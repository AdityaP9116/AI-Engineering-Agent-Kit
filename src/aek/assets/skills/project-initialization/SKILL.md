---
name: aek-project-initialization
description: Use when adding AEK to a new or existing project.
---

# Project initialization

## Trigger

Use when adding AEK to a new or existing project.

## Inputs

Target root, project ID, engineering profile and approved provider scope.

## Procedure

Run `aek doctor`, then preview with `aek init --dry-run --no-notion-mcp` for a local setup. Inspect existing instructions and repository identity. If a file conflicts, use `aek init --show-file PATH` with the same settings and merge the proposed content into the existing policy. Preview again before applying. Run `aek init --no-notion-mcp`, then `aek validate`.

Register an initialized checkout separately with `aek projects register ABSOLUTE_PATH --as KEY`. Review the returned digest before running the same command with `--approve DIGEST`. Use `aek projects status KEY --inspect` to check the result.

## Output

A generated project policy, skills and local project mapping.

## Verification

Repeat dry-run and confirm no changes. Record the Notion receipt separately if configured.

## On error

Stop the affected operation on conflicts or unresolved Notion writes.

## Resources and permissions

Use local inspection. Obtain user approval before remote creation or replacing existing files.
