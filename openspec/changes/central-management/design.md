## Context

The installer already has canonical templates, additive file publication and schema 1 configuration. Project and environment stores record identity and observations.

## Decisions

- Store versioned TOML preferences and checkout references in one private, OS-local home. Copy eligible defaults only during initialization.
- Use exact canonical bytes and recorded file hashes to establish ownership. Preserve conflicting instructions, integrations and skills.
- Record a project-local upgrade journal before changing files. Publish per-file changes from their observed hashes and support recovery only against recorded input or output bytes. Roll back from private backups with a new approval.
- Reuse uv for the executable, the existing skill registry for skills and stored environment observations for diagnostics.

## Risks and Trade-offs

SQLite serializes AEK management operations. Per-file atomic publication and a recoverable journal cover partial progress. Concurrent edits from external programs are checked at publication, with no filesystem-wide transaction.
