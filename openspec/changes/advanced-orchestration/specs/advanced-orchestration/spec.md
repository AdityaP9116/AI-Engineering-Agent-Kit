## ADDED Requirements

### Requirement: Joint native recommendation

AEK SHALL recommend a model and environment only within verified compatibility and project constraints.

#### Scenario: Model evidence is stale

- **WHEN** the model or environment observation is stale
- **THEN** AEK explains the missing verification and provides a safe current-session or blocked strategy

#### Scenario: Current session is sufficient

- **WHEN** the current session meets task requirements
- **THEN** AEK prefers retaining it over an unnecessary model switch

### Requirement: Justified manual delegation

AEK SHALL require a bounded independent purpose for a specialist and preserve existing approval, workspace and context gates.

#### Scenario: Specialist has an eligible assignment

- **WHEN** an explicit independent objective has eligible placement and an approved parent workflow
- **THEN** AEK produces a bounded delegation preview using the existing exact approval digest

#### Scenario: There is no eligible specialist

- **WHEN** concurrency, scope, capability or context prevents the assignment
- **THEN** AEK explains the blocker without launching execution

### Requirement: Verified outcome provenance

AEK SHALL distinguish recommendation, handoff, execution and verification.

#### Scenario: An unverified result is reported

- **WHEN** an assignment lacks verified acceptance evidence
- **THEN** AEK excludes it from historical recommendation feedback

#### Scenario: Usage is unavailable

- **WHEN** the host reports no usage
- **THEN** AEK keeps usage unknown and reports context estimates separately.
