## Why

AEK can select models and retrieve repository evidence, but agents need a verified execution environment and an isolated writable checkout. Windows and WSL may draw on the same hardware.

## What Changes

- Add bounded environment observations and explicit registration in the private project state.
- Match hard requirements before ranking hosts and report shared resource pressure.
- Preview and approve isolated native Git worktrees and structured, manual agent delegation.
- Reuse the existing workflow, project context and handoff records and verify reported Git changes before integration.

## Impact

This change covers issues #2 and #3. Core operation remains offline without optional agents or services. AEK prepares handoffs without starting agents, installing tools, or integrating changes.
