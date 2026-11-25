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
### Requirement: Explicit modular workflow boundaries

AEK SHALL reuse project workflow records and local artifact references for standalone modules and explicit recipe composition. Advisory execution preferences SHALL preserve existing approval and verification requirements.

#### Scenario: A reviewed standalone research or planning task finishes

- **WHEN** the task provides its required artifact, verification record and reviewed handoff
- **THEN** it SHALL complete without entering implementation.

#### Scenario: A recipe moves to a subsequent module

- **WHEN** a reviewed module records its task-bound handoff and the operator explicitly requests the next selected module
- **THEN** the workflow SHALL retain the same task identity and check dependencies, artifact freshness and applicable approvals before progressing.
