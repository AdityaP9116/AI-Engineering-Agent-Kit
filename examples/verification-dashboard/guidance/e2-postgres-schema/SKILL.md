---
name: e2-postgres-schema
description: Use for PostgreSQL schema constraints, versioned migrations, and indexes supporting owner-scoped queries.
license: MIT
---

## Inputs

The current migration sequence, owner-scoped query shapes, expected row counts, and a disposable PostgreSQL connection.

## Review

1. Map data invariants to constraints and run the migration on an empty fixture. Re-run the migration and seed to verify replay behavior.
2. Match composite index order to equality predicates and list ordering. Record why each index exists. Use measured plans before making performance claims.
3. Check that both synthetic owners can update their own records and see the committed result on a new connection. Check that the other owner's records are unavailable.
4. Return the migration version, index rationale, and the fixture verification results.

## Example

E2's `001_runs.sql` enforces the allowed statuses on creation and indexes `(owner, id)` for an owner-scoped list ordered by ID.
