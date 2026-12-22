## ADDED Requirements

### Requirement: Versioned injected transcript boundary
AEK SHALL allow only an explicitly injected Codex 0.114.0 JSONL subset for the offline diagnostic, without starting any native process or changing persistent state.

#### Scenario: Accepted transcript
- **WHEN** the command receives an exact current untouched pre-ACK synthetic claim, a matching recorded request and start response, one matching started notification and one terminal, with paired supported streamed items
- **THEN** it emits a bounded payload-free observation, never native or production proof

#### Scenario: Unsupported or stale transcript
- **WHEN** an item is dangling or foreign, identities conflict, the request profile is unsupported, the ledger lease changes, or the frame/stream/deadline limit is exceeded
- **THEN** it rejects the transcript without projecting partial success or updating the Store

### Requirement: Observation and usage distinctions
AEK SHALL treat an empty terminal item array as normal protocol shape, not affirmative tool coverage, and SHALL keep the latest matching nonregressing cumulative usage distinct from per-change counters.

#### Scenario: Missing usage
- **WHEN** no matching usage snapshot is observed
- **THEN** cumulative usage remains unknown while the terminal can still be valid

#### Scenario: Repeated snapshots or missing tool proof
- **WHEN** multiple accepted snapshots or paired command items appear in an injected transcript
- **THEN** the report retains only the latest cumulative snapshot, skips unsupported cache counters, and does not infer actual native tools, provider billing or verified execution
