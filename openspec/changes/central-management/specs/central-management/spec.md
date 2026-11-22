## ADDED Requirements

### Requirement: Isolated central management

AEK SHALL support versioned local defaults and explicitly registered checkout references without requiring central state for project workflows.

#### Scenario: An existing project has explicit settings

- **WHEN** user defaults change
- **THEN** the existing project retains its settings and the CLI explains their origin

#### Scenario: Unregister a checkout

- **WHEN** an operator approves the exact registry removal
- **THEN** AEK removes the active reference and preserves the checkout

### Requirement: Safe adapter changes

AEK SHALL preserve custom files and require exact approval before changing managed files.

#### Scenario: An upgrade is interrupted

- **WHEN** an approved upgrade has published some files
- **THEN** AEK can finish it using its recorded hashes while refusing conflicting edits

#### Scenario: A rollback target has been edited

- **WHEN** the operator previews rollback
- **THEN** AEK identifies the changed target and refuses to overwrite it
