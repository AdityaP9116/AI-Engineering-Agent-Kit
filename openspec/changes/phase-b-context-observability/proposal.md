## Why

Named context receipts bound retrieval. Engineering teams also need to review task activity and imported usage across receipts without retaining source payloads.

## What Changes

- Add optional checkout-scoped context observations tied to explicit tasks.
- Render compact results after selection while keeping the existing receipt charges.
- Normalize explicit usage receipts with origin and accumulation semantics.
- Expose routing input provenance and reviewed assignments through current reports.

## Capabilities

### New Capabilities

- task-observability: Local context activity and scoped usage accounting.

## Impact

Existing receipts, credentials, workflows, approvals and integrations retain their contracts. The current private project store holds additive records. Local instrumentation defaults off.
