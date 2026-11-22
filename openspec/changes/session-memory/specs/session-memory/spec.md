## ADDED Requirements

### Requirement: Optional project-scoped episodic memory
The system SHALL keep episodic history separate from validated knowledge and SHALL preserve normal engineering operation when memory is disabled or unavailable.

#### Scenario: Initial configuration
- **WHEN** a project has no approved memory policy
- **THEN** automatic capture does not persist any events

#### Scenario: Approved workflow capture
- **WHEN** an active session binds a workflow and an explicitly approved capture category occurs
- **THEN** the adapter records a bounded structured event with source and Git provenance

### Requirement: Portable and bounded evidence
The system SHALL validate project and repository identity, bound input and retrieval, aggregate duplicates, and mark stale or contradicted observations.

#### Scenario: Reviewed export across hosts
- **WHEN** a matching project imports a reviewed export into a separate native checkout
- **THEN** the original provenance is preserved and retrying the import adds no duplicates

#### Scenario: Search on changed source
- **WHEN** an observation references a revision different from current Git HEAD
- **THEN** search flags historical applicability and still permits focused retrieval

### Requirement: Reviewed promotion and retention
The system SHALL require reviewed previews before promoting validated knowledge or deleting episodic material.

#### Scenario: Promotion
- **WHEN** the operator explicitly approves current, reproducible evidence
- **THEN** the adapter records the finding using existing knowledge commands and provenance without a network write

#### Scenario: Deletion
- **WHEN** the approved deletion selection still matches stored evidence
- **THEN** the selected evidence and dependent summaries are removed from active storage

### Requirement: External memory boundary
The system SHALL verify optional upstream interfaces and keep external workers and model execution outside native AEK memory operations.

#### Scenario: Missing or unapproved external service
- **WHEN** an optional backend is unavailable or cannot enforce scope
- **THEN** the native structured fallback remains available without starting external processes
