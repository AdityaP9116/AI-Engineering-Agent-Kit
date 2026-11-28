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

### Requirement: Durable project evidence and task resumption

AEK SHALL resolve exact project-local evidence and resume a task from its recorded contract and handoff in a fresh process. It SHALL describe Git observations, pin freshness, dependency status and applicable approval separately from historical review.

#### Scenario: A later workflow reuses a reviewed local artifact
- **WHEN** an operator selects the task and reads an explicitly linked artifact
- **THEN** AEK SHALL identify the current record and retained pin without granting execution permission, and SHALL surface stale upstream evidence and missing records.

#### Scenario: A handoff is resumed or restored
- **WHEN** an operator resumes a task in its verified project checkout after a session or a supported private-state restore
- **THEN** AEK SHALL select the task-bound handoff, compare the current repository observation with the recorded one if available, and preserve incomplete or failed verification.

### Requirement: Reviewable project setup and status

AEK SHALL present representative project templates through its existing profiles and SHALL preserve review of initialization, registration and custom instructions.

#### Scenario: A user inspects registered project work
- **WHEN** the user requests task status for a registered checkout
- **THEN** AEK SHALL verify checkout identity before returning bounded local task summaries and integration readiness without starting optional tools.

### Requirement: Scoped task orientation and documentary planning

AEK SHALL distinguish explicit workflow selection, recorded research relationships and eligible current work. Inspecting context SHALL preserve the existing workflow and authorization state.

#### Scenario: A historical research phase is selected
- **WHEN** an operator retrieves evidence for an explicitly selected phase
- **THEN** AEK SHALL avoid presenting unrelated current or future work as that phase's workflow.

#### Scenario: Complex documentary research has low declared risk
- **WHEN** a local research, planning or verification module has no linked formal change and has declared risk below three
- **THEN** AEK SHALL permit a local plan without expanding the task's execution permissions or changing the existing major implementation gate.
