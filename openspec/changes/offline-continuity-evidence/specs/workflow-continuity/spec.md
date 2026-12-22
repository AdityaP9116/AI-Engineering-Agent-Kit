## ADDED Requirements

### Requirement: Exact recorded handoff continuity
AEK SHALL require a fresh task-bound observation when a modular workflow newly records a reviewed module and SHALL preserve the exact accepted handoff pointer.

#### Scenario: Stale modular handoff
- **WHEN** a selected handoff was captured at another stage, module, workflow event count, accepted review event, or repository observation
- **THEN** RECORD rejects it without changing workflow state

#### Scenario: Completed module with a newer draft
- **WHEN** a completed or module-complete workflow has a later unrecorded handoff
- **THEN** resume returns the handoff chosen by the completed module

### Requirement: Reviewed current-try attribution
AEK SHALL record only a complete, current execution or submit, passing verification, and accepted review from the same workflow module.

#### Scenario: Valid pause and resume
- **WHEN** the current chain includes paired block and resume events that return to the exact prior stage
- **THEN** attribution accepts the otherwise valid evidence without hiding missing or stale evidence

#### Scenario: Invalid evidence chain
- **WHEN** the chain includes mismatched pause/resume or a different module
- **THEN** attribution refuses to record the result

#### Scenario: Equal plan bodies in different modules

- **WHEN** a recommendation was recorded for one plan event and another module plans with the same steps
- **THEN** the earlier recommendation cannot be attributed to the later review

### Requirement: Task-bound operational context retrieval
AEK SHALL select the current evidence for explicit modular workflow handoff retrieval and SHALL preserve the exact recorded handoff for completed modules.

#### Scenario: Stale task-bound handoff
- **WHEN** an active modular workflow has an older or unobserved handoff
- **THEN** operational handoff retrieval omits its text from both orientation and selected items

#### Scenario: Completed workflow with a later draft
- **WHEN** an explicit handoff retrieval targets a completed modular workflow
- **THEN** it returns the recorded handoff instead of a newer unrecorded draft

### Requirement: Patch-only origin binding
AEK SHALL bind a patch-only task and controller receipt to the originating clean checkout and pinned revision. A separate replay checkout MAY verify the patch without assuming the identity of the originating checkout.

#### Scenario: Copied task database and checkout
- **WHEN** the task database is copied to an otherwise identical clean checkout before capture
- **THEN** task resumption blocks and plan, execute and submit refuse to advance the copied task
