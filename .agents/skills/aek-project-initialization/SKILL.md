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

Run aek doctor and aek init --dry-run. Inspect existing instructions and repository identity. Resolve conflicts by merging reviewed content. Run aek init, then aek validate.

## Output

A generated project policy, skills and local project mapping.

## Verification

Repeat dry-run and confirm no changes. Record the Notion receipt separately if configured.

## On error

Stop the affected operation on conflicts or unresolved Notion writes.

## Resources and permissions

Use local inspection. Obtain user approval before remote creation or replacing existing files.
