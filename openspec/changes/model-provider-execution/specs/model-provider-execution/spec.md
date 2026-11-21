## ADDED Requirements

### Requirement: Native model handoff
The router SHALL render host-specific arguments for an eligible model when a session change is recommended.

#### Scenario: Codex or Claude selection
- **WHEN** a compatible model is selected for a native session
- **THEN** the result contains the model picker and one-run arguments and AEK performs no model call

### Requirement: Scoped API approval
The kit SHALL require opt-in configuration and approval of the exact bounded request before any paid provider call.

#### Scenario: Request changed after preview
- **WHEN** the prompt, model, provider, output limit or request ID changes
- **THEN** the previous approval digest is invalid and the provider is not contacted

### Requirement: Ambiguous request guard
The kit SHALL reserve each local request ID before dispatch.

#### Scenario: Provider outcome is unknown
- **WHEN** a request times out after reservation
- **THEN** the receipt remains pending and a replay with the same ID is rejected
