## ADDED Requirements

### Requirement: Task context selection

AEK SHALL select a bounded set of relevant items with source, revision, freshness, trust and provenance.

#### Scenario: Optional retrieval unavailable

- **WHEN** a scoped source query selects an unavailable optional backend
- **THEN** AEK returns a native fallback and the reason for that fallback

#### Scenario: Overlapping evidence

- **WHEN** two backends return the same bytes at the same canonical location and revision
- **THEN** AEK retains both provenance references in one item while preserving differing evidence

### Requirement: Context budgeting and expansion

AEK SHALL enforce shared result and context limits and revalidate selected local evidence before expansion.

#### Scenario: Stale or already returned evidence

- **WHEN** an expansion reference has changed, expired or already been returned
- **THEN** AEK refuses or omits that expansion and reports why

### Requirement: External documentation and local artifacts

AEK SHALL bind external documentation approval to the exact public request and keep source packages local and constrained to explicit eligible paths.

#### Scenario: Missing approval or ineligible source

- **WHEN** the exact request lacks approval or the proposed package includes an ignored, sensitive or linked path
- **THEN** AEK rejects the operation before disclosure

#### Scenario: Failure evidence in long output

- **WHEN** a bounded local log contains prominent warnings and critical failure or numerical evidence
- **THEN** AEK prioritizes critical lines and keeps a fingerprinted reference to the original
