## Context

Native CLI model settings differ from provider API entitlements. A configured host model cannot establish API access or authorization.

## Decisions

Generate an argument vector for each supported host to allow one-run settings. Use fixed official API endpoints for separately registered models. Bind approval to a fingerprint of the exact provider, model, project, request ID, output cap and prompt hash. Commit a request receipt before dispatch. Treat ambiguous requests as pending and require separate approval for a new request. Store observed usage and receipt metadata, keeping prompt and response text outside SQLite.
