## ADDED Requirements

### Requirement: Structured project portfolio
The kit SHALL create a dedicated knowledge page with relational databases in an explicitly approved portfolio and preserve existing portfolio content.

#### Scenario: Attach an existing portfolio
- **WHEN** the operator approves V2 setup inside a selected existing portfolio
- **THEN** AEK creates or reuses its own managed knowledge page and leaves the portfolio's existing content intact

### Requirement: Scoped record synchronization
The kit SHALL sync typed rows using the stable project ID, record kind and record key.

#### Scenario: Repeat a sync
- **WHEN** the same local record and links are synchronized again
- **THEN** AEK reports the existing matching row without making another write

#### Scenario: Remote managed fields changed
- **WHEN** current managed values differ from the last verified receipt and the requested sync
- **THEN** AEK reports a conflict before writing

### Requirement: Ambiguous write recovery
The kit SHALL reserve a receipt before every V2 remote mutation and reconcile exact matches using read evidence.

#### Scenario: The provider commits but times out
- **WHEN** a later attempt observes the exact reserved object or values
- **THEN** AEK verifies the write without recreating or replacing the object

### Requirement: Selective context
The kit SHALL support bounded typed queries and explicit cross-project references with provenance.

#### Scenario: Cross-project reference without selected scope
- **WHEN** a record cites a different project with no explicitly selected authorized checkout
- **THEN** AEK rejects the reference before publishing
