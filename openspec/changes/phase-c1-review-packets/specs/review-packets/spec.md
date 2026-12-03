## ADDED Requirements

### Requirement: Bounded reviewer evidence

AEK SHALL support manually supplying a read-only reviewer packet using exact selected evidence from a task-bound local receipt, approved Git sources and an explicit estimate ceiling.

#### Scenario: Exact evidence selection

- **WHEN** the operator previews a packet using selected items from an eligible receipt
- **THEN** the packet preserves the item IDs and provenance within the approved checkout and budget, and leaves receipt accounting unchanged

### Requirement: Reviewed packet reconciliation

AEK SHALL reconcile manual packet returns and parent disposition through the existing assignment and workflow transitions.

#### Scenario: Bound manual return

- **WHEN** returned evidence names the supplied packet and matches its digest, task, assignment, revision and checkout
- **THEN** the assignment can proceed through existing verification and the parent workflow can cite it in its disposition

#### Scenario: Mismatched packet

- **WHEN** the packet is altered or used outside its approved binding
- **THEN** AEK rejects the operation without advancing the assignment or workflow
