---
name: aek-environment-coordination
description: Route a task to an eligible native environment, isolate writable work, and verify the returned evidence after a manual agent handoff.
---

Use this skill when a task needs another host, toolchain, or isolated checkout. Start with the current project context and the parent workflow's approved plan.

1. Inspect environments and freshness. Match mandatory OS, tools, storage, and shared resources before using preferences. Treat credential indicators as presence only.
2. Preview a delegation and obtain approval for its digest. Keep the primary agent responsible for review. Use one justified specialist at most in Balanced mode and respect task dependencies.
3. Prepare the approved workspace on its target OS for writable work. Keep its branch, base, and file scope explicit.
4. Preview the compact handoff and supply it to the native session. Record start and return only when observed. Retrieve additional evidence through the project-context skill as needed.
5. Inspect the returned commit, changed paths, acceptance evidence, and tests in the target environment. Record verification and integration approval separately.

For unavailable capabilities, keep the task blocked and report the prerequisite. Use the existing handoff record for session continuity and Git for implementation artifacts.
