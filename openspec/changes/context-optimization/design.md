## Context

The intelligence router already handles repository backends and scoped Notion reads. Knowledge provides token estimates and evidence readers. Memory and scientific records enforce independent evidence policy.

## Goals / Non-Goals

- Reuse existing backend routing, evidence checks and mode budgets.
- Keep selected evidence and optional receipts bounded and auditable.
- Keep host installation, model selection and execution independent of retrieval.

## Decisions

- Make retrieval local by default and return reasons for each backend decision.
- Keep selection deterministic. Identify duplicate evidence by scope, revision, source location and fingerprint.
- Store only bounded receipt metadata and check source bytes and scope before expansion. Cache only local log line offsets, tied to current bytes and policy.
- Use the official Context7 JSON API for exact-approved public queries. Require canonical documentation provenance and report version limitations.
- Use native Git-scoped source bundles by default. Document the reviewed optional tools and require disposable environments for external runtime validation.

## Risks / Trade-offs

- Local estimates approximate token use. Provider-reported usage remains separate.
- Original log retention is governed by the project. Dropping a receipt or cache entry leaves the original artifact alone.
- Optional host-mediated results retain their original trust classification.

## Offline reuse experiment

Compare exact repeated source, index, skill, documentation and public verification lookups against a deterministic fixture. Bind reuse to identical content, revision, scope and request parameters. Require fresh independent verification and preserve the original evidence order and bytes. This experiment proposes future measurements without changing the existing retrieval routes or pilot treatments.
