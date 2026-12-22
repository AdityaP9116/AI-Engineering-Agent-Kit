## ADDED Requirements

### Requirement: Bound pre-dispatch state
AEK SHALL durably bind scheduler launch, attempt, controller, configuration and scope before launching a fixed synthetic process or admitting its output.

#### Scenario: Missing preflight or lost acknowledgement
- **WHEN** committed ownership cannot be read back, isolation does not pass, or an acknowledgement is lost
- **THEN** AEK does not send work without the guards and does not dispatch a replacement for unresolved ownership

### Requirement: Physical deadline and precise evidence
AEK SHALL correlate accepted PID/start identity, thread, and turn receipts to the exact attempt, use a boot-bound elapsed deadline, and retain only bounded projected metadata.

#### Scenario: Wrong identity, regressing usage, or late terminal
- **WHEN** a receipt is malformed, ordered wrongly, foreign, regressing or late
- **THEN** AEK rejects it without accepting a successful output

#### Scenario: Matching verified synthetic stop
- **WHEN** a terminal result, cumulative counters, and conclusive independent synthetic stop match within the deadline
- **THEN** the result becomes returned and still needs ordinary independent scheduler verification

#### Scenario: Late cleanup and insufficient scope evidence
- **WHEN** cleanup happens after the deadline or records direct child reaping without conclusive external scope evidence
- **THEN** only matching conclusive stop may settle failed ownership and no late result may succeed

### Requirement: Separate genuine metadata and qualification gates
AEK SHALL distinguish fixed synthetic stdio behavior from real App Server metadata and actual native terminal, usage, and whole-scope containment.

#### Scenario: Fresh zero-egress metadata-only profile
- **WHEN** the exact pinned binary and private namespace preflight are verified
- **THEN** the operator diagnostic may inspect metadata or regenerate protocol schema without account, thread, turn, model, or tool requests, and MUST leave native terminal/usage and unverified whole-scope gates blocked
