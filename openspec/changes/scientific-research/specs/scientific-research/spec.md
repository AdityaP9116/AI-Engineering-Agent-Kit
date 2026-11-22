## ADDED Requirements

### Requirement: Bounded scientific research phases
The system SHALL extend the current phase and typed research items with optional plans, scholarly metadata and explicit resource limits.

#### Scenario: Scoped public discovery
- **WHEN** an operator supplies a public query or DOI and acknowledges the exact request preview
- **THEN** only the bounded scholarly lookup runs and records request provenance

#### Scenario: Optional runtime unavailable
- **WHEN** PaperQA, PDF extraction or a scholarly service is unavailable
- **THEN** reviewed metadata, text and evidence imports remain available offline

### Requirement: Traceable evidence and reproducibility
The system SHALL distinguish bibliographic verification, location verification and human review, and SHALL preserve the original record and synchronization contracts.

#### Scenario: Linked scientific claim
- **WHEN** an operator records a claim against an approved local artifact
- **THEN** the application checks its version, source, location and excerpt before recording the reviewed evidence

#### Scenario: Incompatible comparison
- **WHEN** research results cite different baselines or lack required conditions
- **THEN** the comparison reports the differences and withholds a direct numerical comparison

#### Scenario: Reproducible experiment plan
- **WHEN** reviewed research is ready for engineering implementation
- **THEN** the system exposes a linked manifest and engineering workflow preview without executing the experiment
