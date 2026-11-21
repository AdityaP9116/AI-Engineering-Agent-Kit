## Context

Graphify supports local AST extraction and graph artifacts. Serena exposes language-server navigation through an agent host. Native search is cheaper for exact strings and paths. Notion and AEK already hold decisions and evidence.

## Decision

Use an explicit intent router and bounded result envelopes. Prefer executable native search for text, a fresh Graphify artifact for relationships, and a verified Serena host operation for symbols. Keep host-mediated operations separate from CLI execution. Reuse the existing context brief and Notion query functions.

Stage only approved, nonignored code in a temporary directory before running the pinned Graphify contract. Store a validated graph and its input fingerprint privately. Record the branch, revision, relevant file digests, scope and tool version. Keep rebuilds explicit and discard graphs made from changing inputs. Imported graphs have unverified freshness.

Serena launch configuration is rendered for review. The CLI never starts an agent-facing server or applies host configuration. Normalize host result references against the same scope as native search.

## Alternatives

A unified MCP proxy would make hosts less transparent and add process, permission and protocol complexity. Automatic indexing would increase latency and data exposure during ordinary lookups. An opt-in local adapter and explicit host contract address the required workflows with fewer moving parts.

## Verification

Run offline fixtures, opt-in upstream checks, installer compatibility checks, and a benchmark against identical questions. Report measured counts and estimated context separately from provider usage.
