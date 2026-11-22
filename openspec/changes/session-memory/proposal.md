## Why

AEK can resume a reviewed handoff and retrieve validated knowledge, but it cannot selectively recover failed attempts, session events and provisional findings across hosts. Phase 5 adds bounded, local episodic memory with an explicit route to reviewed knowledge.

## What Changes

- Add a project-scoped memory interface, structured capture, portable exchange, and compact retrieval.
- Bind optional automatic capture to an explicitly selected AEK workflow and approved event categories.
- Review Claude-Mem's supported interfaces and retain a manual fallback. Evaluate Basic Memory without adding a second default store.
- Add previews for policy changes, promotion and deletion. Preserve existing AEK validation and Notion authorization.

## Impact

The existing private Store, engineering workflow, generated Codex and Claude Code skills, and project context are extended. Normal AEK operation requires no external memory service, model access or hooks. Issue #3 tracks this work.
