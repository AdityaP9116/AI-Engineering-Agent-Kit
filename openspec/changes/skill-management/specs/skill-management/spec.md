## ADDED Requirements

### Requirement: Skills are evidence-backed

AEK SHALL distinguish canonical, managed external, project-authored and native skills and record provenance and verification independently.

#### Scenario: Existing capabilities match a task

- **WHEN** a skill search matches existing project capabilities
- **THEN** AEK presents those matches before optional external discovery

### Requirement: Read-only inspection and isolated creation

AEK SHALL inspect candidate files without executing them and stage new skills privately before review.

#### Scenario: Candidate contains executable helpers

- **WHEN** a candidate includes executable helpers or automatic hooks
- **THEN** AEK identifies the paths and requires a manual review outside the portable installer

### Requirement: Exact installation approvals and safe recovery

AEK SHALL bind project installation to the reviewed source and exact target state.

#### Scenario: An installed file has been customized

- **WHEN** update or rollback finds user edits or unrelated files
- **THEN** AEK blocks the change and preserves those files

### Requirement: Evaluation evidence is explicit

AEK SHALL record the provenance of offline tests, native discovery, and externally reported behavioral evaluations.

#### Scenario: Offline evaluation passes

- **WHEN** the structural and relevance checks pass
- **THEN** the evaluation records deterministic evidence separately from any native or model-driven result
