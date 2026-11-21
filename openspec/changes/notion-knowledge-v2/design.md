## Context

Projects have stable local IDs, a registry mapping and a versioned Notion REST gateway. Existing Notion pages may contain valuable user content. The Notion API distinguishes databases, data sources and rows.

## Decisions

- Use a dedicated child page with six databases. Create an initial data source in each database and link them in dependency order using one-way relations.
- Keep local records authoritative for the fields AEK syncs. Preserve extra Notion properties, user content and existing portfolios. Validate parent IDs, project markers and schema before writes.
- Discover by stable markers and row keys. Reserve write receipts in SQLite before submitting a mutation. On an ambiguous result, verify exact remote state before permitting further work. Fail closed on missing, conflicting or duplicate candidates.
- Use a previous verified fingerprint of managed row values to detect remote edits before updating. Notion provides no atomic compare-and-swap in this API, so avoid concurrent editing of managed fields during sync.
- Resolve cross-project links only through explicitly selected local checkouts and authorized Notion reads. Use real same-project relations and verified page links for cross-project references.
- Use bounded read queries and approval-gated REST writes. Use hosted Notion MCP for authorized agent discovery and viewing.
