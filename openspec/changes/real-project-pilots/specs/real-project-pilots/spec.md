## ADDED Requirements

### Requirement: Matched real-project preparation
AEK SHALL prepare separate workspaces for the four primary arms from one exact reviewed source and record visible requirements, enabled scaffolding, and a reproducible order.

#### Scenario: Prepare native baseline
- **WHEN** the operator prepares Arm A from the reviewed local source
- **THEN** the workspace receives the shared task and no AEK, OpenSpec or Superpowers treatment files

### Requirement: Manual native authorization
AEK SHALL require exact approval with current environment and model evidence and SHALL leave delivery to a native host under operator control.

#### Scenario: Stale or changed evidence
- **WHEN** model access expires or an input changes after preview
- **THEN** AEK SHALL withhold approval until the prerequisites and digest match

### Requirement: Isolated grading evidence
AEK SHALL reconstruct bounded patches statically against the approved revision, verify exact scope and commit identity, and bind independently submitted grading to the patch, tree and approved grader.

#### Scenario: Agent patch changes a grader or tool file
- **WHEN** an imported patch changes a file outside the approved scope
- **THEN** AEK SHALL reject static verification without running candidate code

### Requirement: Evidence-aware reporting
AEK SHALL compare only matched arms and mark synthetic, pending, failed and independently graded outcomes distinctly while retaining missing usage values.

#### Scenario: Arm has a missing resource observation
- **WHEN** a paired comparison includes an unreported token count
- **THEN** AEK SHALL leave its token delta unavailable and retain the correctness outcome.
