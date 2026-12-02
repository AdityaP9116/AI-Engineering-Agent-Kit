# AI Engineering Agent Kit 1.0.1

This maintenance release improves local task orientation and research guidance for existing AEK projects.

- Phase-scoped context recognizes reviewed producers and labels consumers and experiment handoffs. Task orientation identifies missing prerequisites, stale pinned evidence and missing approvals.
- Research read views derive guidance from the current plan approval and phase state. Existing recorded actions remain available for historical review.
- Focused knowledge search considers recorded topics and reports local misses. External lookup remains subject to authorization.
- Lower-risk research, planning and verification modules can use a local plan when no formal change is linked. Explicit OpenSpec bindings, higher-risk work and implementation retain their applicable gates.
- Configuration inspection can show where saved user defaults differ from effective project settings. The managed workflow skill has clearer context, resumption and configuration guidance.

See the [installation guide](installation.md) for managed update, rollback and private-state recovery. Inspect the upgrade preview and back up local project state before applying changes. The [Phase A audit](audits/phase-a-reliability.md) documents the original evidence and its limits. Native behavioral adoption and blocked authenticated Phase 11 pilots remain outside this qualification.
