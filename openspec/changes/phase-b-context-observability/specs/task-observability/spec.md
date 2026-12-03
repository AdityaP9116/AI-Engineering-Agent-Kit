## ADDED Requirements

### Requirement: Bounded task utilization

AEK SHALL record narrow local utilization observations only where the project opts in and an operation can be tied to an explicit task in that checkout.

#### Scenario: Multiple receipts under one task

- **WHEN** two substantive retrieval calls use different receipts with the same explicit task
- **THEN** the task report counts both calls and keeps the original receipt budgets and operation limits independent

#### Scenario: Optional observation write fails

- **WHEN** the local observation write fails after a receipt is ready to commit
- **THEN** the optional write rolls back and the completed retrieval reports the instrumentation failure while preserving the receipt

### Requirement: Compact evidence

AEK SHALL support compact output that preserves selected evidence identity, freshness and original expansion while retaining the full selection budget charge.

#### Scenario: Verified source expands

- **WHEN** a compact result includes expandable local evidence selected under a named receipt
- **THEN** expansion checks the same source identity and bytes as the full result

### Requirement: Provenance-aware usage

AEK SHALL keep explicit usage observations separate from local estimates and legacy reported counters, and prevent cumulative snapshots from being added as independent usage.

#### Scenario: Final session receipt supersedes snapshots

- **WHEN** a compatible final usage observation arrives for a session with cumulative snapshots
- **THEN** the reported total uses the final observation and preserves unknown fields

### Requirement: Reviewed contribution attribution

AEK SHALL report verified manual work using the exact task and assignment relationship.

#### Scenario: No linked recommendation

- **WHEN** an independently reviewed assignment has no orchestration recommendation
- **THEN** a task report exposes the recorded reviewed contribution without creating a recommendation or native session reference
