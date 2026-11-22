## Why

AEK can retrieve several kinds of project evidence. A common selection policy is needed to bound the context passed to agents and to keep evidence tied to its source.

## What Changes

- Add intent-based context routing over existing AEK retrieval, a shared selection budget and optional bounded retrieval receipts.
- Support local versioned documentation, exact approval for a Context7 request, prioritized local log evidence and explicit local source bundles.
- Add a canonical skill, deterministic comparisons and a validation audit for optional integrations.

## Capabilities

### New Capabilities

- context-optimization: Bounded, provenance-aware context retrieval and expansion.

## Impact

The context command group gains additive operations. Existing source, memory, research, environment and provider commands retain their interfaces. No new runtime dependency is required.
