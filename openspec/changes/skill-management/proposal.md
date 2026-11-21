## Why

Project operators need a way to find, inspect, evaluate, and approve narrowly scoped capabilities for Codex and Claude Code. Unreviewed skill content can request actions beyond the engineering task.

## What Changes

- Keep skill and immutable revision records in the existing private AEK Store.
- Search canonical and approved skills before suggesting optional external discovery.
- Inspect pinned Git trees and local drafts as data, then run reproducible offline checks.
- Bind approval to exact reviewed bytes, project and provider destinations, and the current managed state.
- Record recoverable project installs, updates, rollbacks and host verification separately.

## Impact

This change addresses the Phase 4 portion of issue #3. Optional native plugins and behavioral evaluations remain explicit host operations.
