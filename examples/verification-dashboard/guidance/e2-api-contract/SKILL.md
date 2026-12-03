---
name: e2-api-contract
description: Use for FastAPI request and response contracts, client drift checks, and local request observability.
license: MIT
---

## Inputs

The OpenAPI document, the client call sites, accepted writes, and one expected service failure.

## Review

1. Specify methods, fields, and failure statuses. Give a write its own narrow request type and reject extra fields at the boundary.
2. Export consumer types from the generated interface and make stale output fail a check. Exercise one accepted and one rejected request.
3. Record request ID, method, route template, response status, and elapsed time. Verify a service failure can be correlated without recording identity selectors, input bodies, or connection strings.
4. Return the interface location, drift command result, and one example of a correlated failure.

## Example

E2 uses a status-only PATCH, `dashboard.contract check` for type drift, and an API test that ties a 503 response header to its local log line.
