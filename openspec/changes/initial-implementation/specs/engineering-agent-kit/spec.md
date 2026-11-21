## ADDED Requirements

### Requirement: Local engineering workflows
The kit SHALL require evidence before completing a tracked engineering task and SHALL preserve artifacts from failed attempts.

#### Scenario: Verification fails
- **WHEN** a tracked attempt fails a verification criterion
- **THEN** the task returns to diagnosis with recorded evidence and cannot execute without an accepted plan

### Requirement: Safe initialization
The kit SHALL initialize repeatably and preserve existing project files.

#### Scenario: Existing agent instructions
- **WHEN** the target contains different agent instructions
- **THEN** the command reports the conflict before applying generated files

### Requirement: Paid escalation
The kit SHALL keep native selection advisory and gate approval-sensitive features.

#### Scenario: Premium model without approval
- **WHEN** the only suitable model requires an unapproved paid escalation
- **THEN** the recommendation reports a fallback or the current session
