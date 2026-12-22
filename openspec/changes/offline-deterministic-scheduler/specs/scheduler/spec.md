## ADDED Requirements

### Requirement: Reviewed bounded offline graph
AEK SHALL persist only a reviewed bounded read-only DAG tied to the exact plan event, current approval where linked, and originating clean checkout.

#### Scenario: Invalid graph or drift
- **WHEN** the graph is cyclic, changes after review, requests extra permissions, or references an outdated approval, plan event or source
- **THEN** AEK refuses to create or advance that graph without altering its evidence

### Requirement: Durable fake launch ownership
AEK SHALL persist deterministic idempotency identifiers, attempts and logical deadlines in the existing project store. AEK SHALL run no process or provider as a consequence of an offline launch.

#### Scenario: Crash before receipt
- **WHEN** a fresh scheduler process opens existing launch intent or unresolved prior work
- **THEN** that work reserves capacity and does not get a second launch ID

#### Scenario: Known failure and retry
- **WHEN** an attempt has a definitive failure and remaining retry budget
- **THEN** only that node may receive a new attempt, without altering verified siblings, while stale and foreign evidence is refused

### Requirement: Independent fan-in
AEK SHALL require passing independently actor-attributed evidence matching the pinned artifact for all required nodes and SHALL retain optional failures in the ledger.

#### Scenario: Required evidence unresolved
- **WHEN** a required return is missing or unverified, or another owned return has not settled
- **THEN** fake fan-in and the opted-in module's normal submission remain blocked

#### Scenario: Verified closure with optional failure
- **WHEN** all required results pass independent checks and optional work is settled
- **THEN** AEK records the deterministic fan-in evidence without directly advancing the parent workflow

### Requirement: Preserve terminal recovery budget
AEK SHALL keep sufficient bounded ledger headroom for all admissible terminal acknowledgments, verification, and retries independently of synthetic clock ticks.

#### Scenario: Many idle or replayed ticks
- **WHEN** the fake clock advances many times without crossing an owned deadline
- **THEN** future attempts can still cross deadlines, stale or conflicting advances cannot overwrite the watermark, and no idle tick consumes terminal ledger space
