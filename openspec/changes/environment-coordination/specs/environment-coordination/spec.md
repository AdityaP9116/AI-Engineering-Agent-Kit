## ADDED Requirements

### Requirement: Verified execution capabilities

AEK SHALL store bounded observations separately from manual declarations and assess eligible environments before ranking them.

#### Scenario: No eligible environment

- **WHEN** all observations are stale or miss required capabilities
- **THEN** routing reports the missing evidence and returns a blocked recommendation

#### Scenario: Windows and WSL share GPU resources

- **WHEN** two observations describe the same physical group
- **THEN** routing accounts for group reservations without adding their capacities

### Requirement: Isolated writable delegation

AEK SHALL require an approved assignment and a verified native Git worktree with a dedicated branch and pinned base for mutation.

#### Scenario: Cleanup finds local files

- **WHEN** a managed worktree contains uncommitted, untracked or ignored files
- **THEN** AEK blocks cleanup and preserves the files and branch

### Requirement: Evidence before integration

AEK SHALL keep recommended assignments, approvals, human-supplied handoffs, execution evidence and result review distinct.

#### Scenario: Returned changes exceed approved scope

- **WHEN** the reported result changes files outside the approved scope
- **THEN** AEK reports the violation and blocks integration approval
