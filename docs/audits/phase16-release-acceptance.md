# Phase 16 release candidate acceptance

[PR #23](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/pull/23) passed review at `2a49f86`, with all six checks, and merged with owner approval at `fc71070`. The review covered the exact artifact and project boundaries, handoff freshness, inherited approval, memory and Notion ownership, private-state recovery, regressions and installed walkthrough. [Phase 15 CI](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/actions/runs/45687563390)

## Release checklist traceability

The staged version is `1.0.0rc1`. Check the Phase 16 pull request for the exact Git commit, Windows and Ubuntu receipts, artifact hashes and CI run. The package requires Python 3.11 or newer, has zero runtime dependencies, and the supported matrix runs Python 3.11–3.13. Git is required for the recommended project workflow.

| Requirement | Qualification evidence and scope |
| --- | --- |
| Exact candidate and installation | Build wheel and sdist with `uv build` and record both SHA-256 hashes per environment. Install the inspected wheel offline with Python 3.12. Those receipts identify emitted bytes. Identical builds across OSs are outside the claim. |
| New and existing repository | Review and approve one init-and-register preview. Existing custom instructions produce a conflict before publication, preserve owner text on merge and stay intact during managed upgrades. |
| Templates and optional setup | The four recommended profiles, plus Core, Full and Custom guidance, are exercised by the installed project journey. Optional readiness stays separate from actual host or provider use. [Compatibility](../compatibility.md#release-candidate-qualification) |
| Upgrade, rollback and recovery | Use the versioned Phase 15 0.4.1 wheel and the staged RC wheel. Verify interrupted publication recovery, byte-exact rollback, preserved custom policy and local state, and same-checkout restore with stopped writers. |
| Modular engineering and workflow boundaries | Run the installed modular example for standalone research, planning, implementation and review plus representative composed recipes. Off-scope work, stale approval and invalid transitions retain their rejection paths. |
| Continuity and verification | Run the installed continuity example for research → architecture and planning → scoped implementation → separate verification → delivery. Record a failed criterion, diagnose and revise the plan, then verify again. A new process reads the handoff and linked evidence. |
| Full regression and CI | Use the existing six Windows/Ubuntu jobs, Ruff, legacy and comprehensive evaluations, package builds and native strict OpenSpec. Optional-runtime and platform-specific skips leave those capabilities unqualified. |
| Docs and troubleshooting | Follow the recommended quick start, exact digest approval, scoped task status and recovery steps. The model-free walkthrough exercises ordinary installed commands. Actual host compliance and an independent user study remain separate. |
| Owner release decision | Phase 17 requires approval, the final version and tag, rebuilt wheel and sdist, artifact checksums and installation from distributed bytes. Public release remains pending. |

## Usability and installed reproduction

Run [knowledge_continuity.py](../../examples/knowledge_continuity.py) and [modular_workflows.py](../../examples/modular_workflows.py) with the installed RC interpreter. For the previous-version check, run [installation_recovery.py](../../examples/installation_recovery.py) with Python 3.12 and the two local reviewed wheels:

```text
python examples/installation_recovery.py OLD_WHEEL RC_WHEEL --from-version 0.4.1 --to-version 1.0.0rc1 --changed-skill aek-engineering-workflow
```

All walkthroughs use disposable native checkouts and an OS-local private home. A workflow event records operator evidence. The fixture performs the small Git change and verification itself. Manual work remains in deciding scope, reviewing a preview, checking evidence, recording an outcome and approving optional actions.

The older separate init and registration sequence used four approval or apply invocations. The combined path uses two with the existing exact digest. A routine status query can now replace separate registry, task-list and integration-readiness requests. Detailed artifact retrieval and fresh approval checks remain explicit. The documented first commit matters in a new local repository because a later first commit changes an unbound registry identity.

## Native and optional status

The owner approved temporary model-free discovery. On Windows Codex `0.171.0-alpha.13` and Ubuntu Codex `0.171.0`, an empty profile generated against the `ai-kernels` template discovered 23 enabled project skills with zero parse errors. The returned workflow skill path matched the generated file and SHA-256 `6b477f6e662506d4d554fe09a7c3627582d56ba8d83cdd46fc3115c1b8cead37`. The probe used only `initialize`, `initialized` and `skills/list`, then closed stdin and verified exit 0. The Linux probe ran in a disposable network namespace. No authentication, model turn or tool execution was requested. This establishes discovery. Claude Code was unavailable on PATH in both environments, and its generated adapters were inspected through the local path.

Notion is supported through local preview and mocked tests for this candidate. Prior live results apply to the separately authorized disposable portfolio. Graphify, Serena and Superpowers keep their scoped historical evidence. Full readiness remains conditional on relevant dependencies, configuration and approved permission. Required Core workflows remain usable without those integrations.

## Historical integrity and release handoff

Verify the 94 study and 12 Arm A archived files against their sealed manifests. Keep Arm D's original failed worktree result and separate 17/17 grade. The known [upstream hard-stop issue](https://github.com/openai/codex/issues/31599) continues to block the historical authenticated trials. Product discovery and offline verification preserve the independent grader, permissions and trial authorization.

Use the exact PR receipts for the release decision. Native behavioral compliance, live optional services, concurrent or cross-checkout recovery and physical or GPU runtime qualification remain outside the release claim. Standalone and composed local product paths, staged artifacts, install guidance and a compatibility matrix provide the evidence for Phase 17 review.
