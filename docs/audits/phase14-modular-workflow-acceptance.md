# Phase 14 modular workflow acceptance

PR #21 merged as `b72af2e` after review and the six passing Phase 13 CI jobs. The Phase 14 branch builds from that checkpoint. The installed commands use the existing workflow transaction, project store, local research pipeline and OpenSpec approvals. The module catalog supplies reusable policy and recipe sequences. It does not run another agent, test runner or external integration.

## Supported paths

| Path | Local product behavior |
| --- | --- |
| Standalone research | Use the existing research source, hypothesis, finding and synthesis records. Submit a completed phase reference, verify the criterion, review and record the handoff. A standalone research task ends at its own artifact. |
| Standalone planning | Retrieve pinned input references, prepare a reviewed plan, retain its proposed file scope and stop after recording the handoff. |
| Standalone implementation | Reuse an applicable reviewed planning task or current approved OpenSpec change. Submit changes only within the required exact file scope from a clean committed starting checkout. Changes to evidence or the submitted Git snapshot require renewed review. |
| Verification and review | Submit local findings, record each criterion and an explicit disposition. A failed criterion goes back to diagnosis. Review-only submission rejects the implementation event. |
| Composed tasks | Deep research, project planning, feature development, code review and complete engineering share the same module contracts. Each handoff retains artifact pins and the task identity. `next` is an explicit transition. |
| Other modules and recipes | Selectable and use the same local evidence lifecycle. Domain work, specialist executions, tools and live integrations need independent qualification. |

The workflow CLI is a manual evidence recorder and boundary checker. Reported test outcomes and reviewer identities are operator evidence. The Git scope check is point-in-time and excludes ignored data and transient effects. Existing host permissions and independent reviews remain necessary. The initial exact file scope is fixed in the task. If it changes, start a newly reviewed contract rather than editing approval state. Capability, depth, autonomy and resource selections do not grant permission. The four preference fields use built-in defaults with explicit task overrides. Host and project settings continue to own actual tool and resource policies.

## Reproduction

Build and install the offline wheel with Python 3.12 using the existing [installation guide](../installation.md). Run [examples/modular_workflows.py](../../examples/modular_workflows.py) with the installed tool environment's Python. It uses a disposable local Git project and a separate AEK home. The fixture submits a source-linked phase, uses a completed plan for implementation, checks scope and fails a review criterion. It also exercises stale OpenSpec rejection, explicitly selected recipes, and read-only status for an unqualified optional integration. It uses the production CLI and synthetic local records. [Actual commands and artifact contract](../workflows.md#standalone-modules-and-recipes)

Focused lifecycle regressions cover stale specification changes, an out-of-scope staged change, artifact staleness, incomplete dependencies, and refusal to use implementation from read-only review. Ruff, strict OpenSpec and the existing Windows/Ubuntu CI matrix are the remaining package-level checks.

The canonical release plan preserves Phase 15 durable evidence retrieval and continuity, Phase 16 templates and consolidated usability, and Phase 17 publication. Native sandbox qualification remains an external Phase 11 dependency. [Traceability and release plan](../release-v1.md#architecture-and-requirements-traceability)
