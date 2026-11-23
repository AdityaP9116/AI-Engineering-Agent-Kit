## ADDED Requirements

### Requirement: Isolated evaluation evidence

AEK SHALL run approved built-in evaluation cases with bounded inputs, independent oracles and versioned results.

#### Scenario: A candidate produces incorrect output

- **WHEN** a known faulty fixture executes
- **THEN** the verifier reports the failed criterion and the result remains visible

#### Scenario: Artifact integrity changes

- **WHEN** recorded artifact bytes are missing or have changed
- **THEN** AEK refuses to use them as verified evidence

### Requirement: Matched evaluation arms

AEK SHALL account for scope, fixtures, execution environment and evidence level when comparing trials.

#### Scenario: Trial assumptions differ

- **WHEN** a paired comparison has incompatible conditions
- **THEN** AEK explains the mismatch and withholds the paired measurement

### Requirement: Native trial authorization

AEK SHALL require approval of the exact native trial configuration and leave execution under existing host permissions.

#### Scenario: Native approval is missing

- **WHEN** an operator previews an eligible trial
- **THEN** AEK supplies a plan without executing or recording it as completed
