## ADDED Requirements

### Requirement: Minimized offline read-only report
AEK SHALL project scheduler and attested evidence from the existing Store without altering project or observation records or exposing raw payloads, host paths and account identifiers.

#### Scenario: Unknown current or historical attempts
- **WHEN** a worker claim has no current observation, an older attempt completed, or the graph becomes stale or naturally advances
- **THEN** AEK preserves held slots and current versus historical evidence without carrying historical counters into the new current attempt

### Requirement: Truthful coverage and accounting
AEK SHALL distinguish fixture and imported evidence from native terminal or billing facts. AEK SHALL choose the last valid cumulative sample per scoped stream, never fill a missing metric from an older sample, distinguish explicit zero from unavailable, and not infer tool execution from configuration.

#### Scenario: Unqualified extension invocation
- **WHEN** Superpowers is required by the scoped workflow standard or a fixture contains declared extension stages
- **THEN** the report marks policy and independently attested stages separately, and never upgrades fixture or unsigned input into verified native behavior

### Requirement: Local static reader
The monitoring page SHALL accept only an allowlisted local report shape and SHALL render strings as text without issuing requests for imported content or mutating the existing verification queue.

#### Scenario: Raw or malformed report content
- **WHEN** unexpected unstructured or HTML-like fields occur in a selected report file
- **THEN** the view rejects the file without displaying the untrusted content
