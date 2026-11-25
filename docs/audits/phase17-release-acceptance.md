# v1.0.0 release acceptance

[PR #24](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/pull/24) passed review and the six Windows and Ubuntu jobs at `a2e1b7e850333c7fcbb3f94be1b27322d2830a36`. Both staged checksum manifests matched. The owner approved that exact head for merge and it merged at `704ac98b7840fd249fa948baf97b363e2743d655`. The final-version branch builds on that merge. The Phase 16 audit preserves its original release-candidate evidence.

## Checklist evidence and reproduction

The release approval package records the exact source commit, proposed tag `v1.0.0`, final artifact bytes and current test results. The source branch uses one product specification and keeps all sixteen architecture requirements traceable. [Canonical architecture and release checklist](../release-v1.md)

| Checklist scope | Required evidence |
| --- | --- |
| Version and package | Clean tracked-source build using uv 0.12.6 and Python 3.12. Inspect wheel and source metadata, verify packaged code and resources against source and record sizes and fresh SHA-256 checksums. |
| New and adopted projects | Use the selected wheel in clean OS-local tool directories and homes on both platforms. Verify preview, registration, four templates and custom-policy preservation. |
| Integrations and permissions | Exercise Core, Full and Custom readiness and native fallback locally. Preserve the exact earlier native Codex discovery evidence. [Compatibility matrix](../compatibility.md#v10-qualification) |
| Upgrade and rollback | Start with a populated 0.4.1 installation and repeat its reviewed managed adapter upgrade, interrupted journal recovery, rollback and same-checkout backup restoration. Populate a separate RC checkout with reviewed research, decisions, plans, verification, memory and handoffs. Swap to 1.0.0, preview managed changes and compare records, project identity and policy. |
| Workflow, scope and continuity | Rerun the installed local continuity and modular workflows. Confirm research, planning, implementation, verification and delivery, explicit recipe transitions, rejection of stale approvals and off-scope changes, and preserved verification failure and recovery. |
| Full validation | Use the full six-job Windows/Ubuntu Python 3.11–3.13 CI, Ruff, offline evaluation suites, package builds, strict OpenSpec and documentation checks. Record skips as limits of the tested environment. |
| Historical integrity | Check the 94 study files and 12 Arm A files against their sealed manifests. Preserve Arm D's failed worktree outcome and separate 17/17 grade. The upstream native lifecycle blocker applies to authenticated pilots. |
| Owner approval and distribution | Review the exact commit and artifact hashes before granting publication. After approval, confirm the tag and install from the downloaded release wheel on both supported environments. |

Build and install using the [installation procedure](../installation.md). Use the Python interpreter for the installed environment to run `examples/knowledge_continuity.py` and `examples/modular_workflows.py`. For RC migration, run the continuity example with the installed RC interpreter and append `--upgrade-to FINAL_WHEEL`. The 0.4.1 recovery journey takes the old and final wheels.

```console
python examples/installation_recovery.py OLD_WHEEL FINAL_WHEEL --from-version 0.4.1 --to-version 1.0.0 --changed-skill aek-engineering-workflow
```

Keep the exact qualified wheel and source distribution together with the manifest. The build procedure is reproducible from reviewed source with the pinned tools. Cross-platform byte identity is outside the claim. Rebuilding after approval would require reviewing the new exact artifacts.

## Qualification limits

The supported release path is manual, credential-free local work with optional integrations. Native model compliance, current live optional services, automated specialist dispatch, hardware runtimes and concurrent or cross-checkout restore require distinct evidence. None is required for the supported local path. Use [the setup guide](../owner-setup.md) for first project steps and [release notes](../release-notes-v1.0.0.md) for the product scope.
