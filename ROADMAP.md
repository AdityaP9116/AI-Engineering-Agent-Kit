# AEK engineering orchestration roadmap

**Goal:** Make AEK useful as an engineering lead for bounded, authorized project work. It should take a request through scoping, planning, implementation, independent verification and handoff, while keeping the operator in control of consequential actions.

**Design rule:** Keep the full tool library, but pick one primary workflow per task. Add specialists only when the task needs them. For example, an RTL change might use OpenSpec for an approved scope, Superpowers for implementation, a simulator for evidence, and AEK for review and handoff. Add Graphify only when tracing the change across modules is difficult.

## Status

AEK already has local workflows, project context, verification records, and handoffs. The immediate gap is connecting those pieces to evidence from a real worker run. An offline Stage 1 prototype passed 72 selected tests, including independent verification and negative controls. That prototype is not included in this documentation change. The native supervised run has not been qualified. Unattended dispatch is not qualified either.

## Milestones and exit criteria

| Stage | Status | Deliverable and exit criteria |
| --- | --- | --- |
| 1. One supervised task | Offline prototype verified; native run pending | Qualify one disposable native profile. Run one small task against fixed acceptance criteria. Record the exact checkout, tools actually used, candidate and independent test receipt. Resume in a fresh session without rerunning completed work. Refuse stale, failed, mismatched and out-of-scope evidence. |
| 2. Context and tool selection | Planned | Define what each stage needs to know, who owns its outputs, and when to load an optional tool. Show that an approved spec and verified evidence survive handoff without replaying the whole chat. Log why each tool was selected and what happened if it was unavailable. |
| 3. One bounded autonomous worker | Planned; blocked on worker qualification | Prove the worker can operate only within its assigned checkout, tools and permissions. Verify cancellation, cleanup, retry and restart behavior. Return a patch for a separate verifier; reject duplicate dispatch and late results from superseded attempts. |
| 4. A small engineering team | Planned | Run a lead, implementer and independent verifier on one project. Only parallelize independent changes, preserve completed lanes when one fails, and require a combined integration check before handoff. |
| 5. The full engineering loop | Planned | Demonstrate the same lifecycle on an RTL change, a kernel optimization and a research experiment. Give the operator a single progress view that distinguishes work in progress, blockers, verified results and release decisions. |
| 6. Measure and expand | Planned | Compare AEK on/off with the same model, tools, tasks and independent grading. Track verified completion, elapsed time, usage, rework and human interventions. Add hosts, integrations or concurrency only when the results justify them. |

## What counts as done

- Freeze acceptance criteria before implementation. Do not rewrite tests to fit a candidate.
- Distinguish a tool being selected, actually observed in use, and independently verified to have produced useful evidence.
- Tie evidence to the exact task, attempt and artifact. A worker's self-report is not a verification receipt.
- Keep the workflow and evidence in AEK, commits and CI in GitHub, and detailed internal decision and test reports in Notion. Operator views report those records; they do not determine whether a check passed.
- Keep permissions project-scoped. A worker cannot grant itself authority to publish, deploy, spend, or change approved requirements.

**Next:** Qualify the disposable native profile, then run and independently replay one supervised task. Defer broader tool integration and parallel workers until that handoff is reliable.
