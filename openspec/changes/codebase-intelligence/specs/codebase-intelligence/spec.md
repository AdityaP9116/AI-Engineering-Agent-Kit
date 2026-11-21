## ADDED Requirements

### Requirement: Scopable retrieval

The CLI SHALL choose a backend by intent and availability and return bounded untrusted evidence with provenance.

#### Scenario: Optional service unavailable

- **WHEN** graph or semantic retrieval is requested without an available usable backend
- **THEN** the router explains its fallback and returns scoped native evidence when available

### Requirement: Private graph lifecycle

The CLI SHALL execute only the documented local Graphify contract on approved source files and validate the index against project state.

#### Scenario: Dirty checkout changes

- **WHEN** an indexed source changes without a commit
- **THEN** the currentness check reports stale and routing avoids relying on the graph

### Requirement: Explicit host operations

The CLI SHALL identify Serena recommendations as host-mediated and validate reported source paths before presenting them as evidence.

#### Scenario: Host reports a path outside scope

- **WHEN** a semantic result contains a path outside the allowed file set
- **THEN** the CLI excludes the result from the retrieval envelope
