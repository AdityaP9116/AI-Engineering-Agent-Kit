# Environment-aware coordination

AEK recommends an execution host before proposing an agent handoff. It applies hard environment requirements before ranking candidates and uses the existing model router for provider and tier recommendations. The existing workflow remains the authority for the task objective and review. Implementation evidence stays in Git, execution metadata stays in the private project Store, and existing knowledge records supply focused context.

## Discovery and registration

Run discovery from each initialized Git checkout on its own OS. Pick a stable environment name and use the same physical group for Windows and WSL when they share hardware.

```text
aek environments discover windows --group laptop --list-wsl
aek environments discover ubuntu --group laptop
aek environments register ubuntu --observed --data .aek/local/ubuntu-observed.json
aek environments list
aek environments show ubuntu
```

Capture the discovery JSON in an ignored project path and transfer it explicitly to the primary checkout. Use UTF-8. On PowerShell, use `Set-Content -Encoding utf8` when saving output. `--observed` attests the snapshot's provenance and `--replace` refreshes an existing record. Discovery reads PATH, local Git metadata, resource snapshots and known project configuration. The optional WSL listing publishes distro names and running state without launching them. Perform a separate discovery from an already available WSL shell for real capability data. Agent detection establishes a callable CLI. Authentication and workspace-specific tools need independent checks.

The registry records OS version, architecture, environment kind, physical group, execution-host ID, observed commands, versions and paths, Git repository identity, checkout path and storage, resource availability, permissions, integration status, and credential presence booleans. No device serials or credential values are recorded. Inspect inventories locally and redact host paths when sharing them. Manual registration accepts OS, kind, group, and declarations. Hard eligibility uses fresh observations and explicit verification evidence. Use a new environment ID when an execution host or physical group changes.

```text
aek environments verify ubuntu --data .aek/local/verified-serena.json
```

Example verification input `{"capability":"serena:python","state":"live-verified","evidence":"Read-only symbol and reference lookup in an isolated native host"}`. Verification entries are operator attestations. The seven-day freshness window applies to observations and verification used by routing. List output distinguishes recorded evidence from manual declarations.

## Routing and shared resources

```text
aek environments route --data .aek/local/windows-task.json
```

An example Windows request uses `{"os":"windows","provider":"codex","tools":["gcc"],"write":true}`. A Linux semantic investigation can require `os=linux` and `integrations=["serena:python"]`. For CUDA work, require `nvcc`, a matching `gpu_compute` or `gpu_mib`, and separately verified project/toolchain evidence such as the `cuda-toolchain` capability after compiling a fixture. NVIDIA driver and GPU detection establish hardware presence only.

Other hard requirements include `cpu_count`, `memory_mib`, operator-authorized and verified `network`, and access to a matching Git repository. Only eligible hosts are scored. Routing favors explicit `prefer` IDs, the `current` environment, recent verified integrations, low startup overhead, and lower allocation pressure. Recommendations list their reasons and blocked prerequisites. All resource readings are snapshots. Within the primary Store, AEK subtracts active assignment requests and operator-declared reservations from each eligible view of a shared physical group. Start from one authoritative primary Store and reconcile copied assignment state there.

```text
aek environments reserve large-compile --data .aek/local/resource-reservation.json
aek environments release large-compile
```

For example, the local reservation file can contain `{"resource_group":"laptop","cpu_count":6,"memory_mib":4096,"note":"Existing build"}`. This is advisory resource accounting. GPU reservations use conservative shared-group pressure and high-intensity jobs can be blocked when another GPU allocation exists. Provider usage and account allowances remain the native host's responsibility.

Model placement can also consider authenticated model evidence from the selected host and a distinct specialist objective. Linked assignments recheck placement and model access before supplying the handoff. [Joint recommendation and handoff](advanced-orchestration.md).

## Isolated assignments and Git evidence

Create or reuse a parent workflow with an approved plan. Provide a task file with `task_id`, `primary`, `provider`, `objective`, exact `base`, `requirements`, `acceptance`, `verification`, `deliverables` and `review`. Add `scope` for writable work and use repository-relative paths. Optional fields include target ID, specialty, inputs, constraints, sources, blockers, dependencies, and context budget.

```text
aek delegate plan task-name --data .aek/local/task.json
aek delegate plan task-name --data .aek/local/task.json --approve PLAN_DIGEST
aek delegate export task-name
aek delegate adopt task-name --data .aek/local/approved-assignment.json --approve PLAN_DIGEST
aek workspace create task-name
aek workspace create task-name --approve WORKTREE_DIGEST
aek delegate handoff task-name
aek delegate handoff task-name --supplied "Receiving session confirmed receipt"
aek delegate step task-name confirm --data .aek/local/start.json
aek delegate step task-name return --data .aek/local/result.json
aek delegate step task-name verify --data .aek/local/review.json
aek delegate step task-name integrate --data .aek/local/approval.json
aek workspace cleanup task-name
aek workspace cleanup task-name --approve CLEANUP_DIGEST
```

Use `export` and `adopt` for a separate target checkout with its own private Store. Import only an approved packet you can identify. The receiving environment validates the repository, approved target, base and scope before using it. Carry source references or a separate curated handoff for knowledge stored only on the originating host. After target verification, use `aek delegate report TASK` to export the result. Make that exact commit available in the primary clone through an approved Git transport. Use `aek delegate receive TASK --data REPORT --approve REPORT_DIGEST` to check the commit and changed paths against the original assignment, then record independent primary verification.

AEK creates a sibling worktree at `.aek-workspaces-PROJECT/TASK` with branch `aek/TASK` from the approved revision. AEK disables checkout hooks and configured external filters. Install project runtime dependencies separately in the native worktree. For a repository using a content filter such as Git LFS, prepare the resulting pointer files separately after review. Use an independent Linux-native clone when the Windows checkout is mounted in WSL. From WSL, `aek environments map 'C:\path\to\checkout'` verifies the Windows path with a round trip through `wslpath`, checks its Git identity and reports shared-checkout status. Use `git` independently on each OS for administration. [Git worktree documentation](https://git-scm.com/docs/git-worktree) · [WSL commands](https://learn.microsoft.com/en-us/windows/wsl/basic-commands)

A handoff preview returns the launch directory, interactive argument vector and bounded evidence. Open a trusted Codex session using `codex -C WORKTREE`, or start `claude` from the approved directory with the native approval policy. Supply the packet manually. The available native interfaces include Codex `exec`, `resume`, and sandbox settings, and Claude Code print mode, resume and permission modes. AEK records acknowledgement, execution evidence, returned results, verification and approval as distinct events. Use `revise` after a returned result needs further work, or `cancel` with a reason. The review checks the clean branch HEAD, ancestry, actual changed paths and acceptance evidence. Integration approval records the reviewed commit for the owner. It does not perform Git integration. [Codex developer commands](https://developers.openai.com/codex/cli/reference) · [Claude Code CLI](https://code.claude.com/docs/en/cli-reference)

For read-only assignments, `delegate step TASK verify` records the Git repository identity, the approved commit it found, and the checkout HEAD it observed at review time. The observed HEAD can differ from the pinned commit used for the assignment. Reports label execution as operator-attested. The Git check covers the repository at review time. Evidence of what the receiving session read or did comes from the operator. Older reviews may contain only the reviewer’s evidence.

For cleanup, close any process using the worktree before approving the current preview. Git removes a clean, owned worktree and retains the branch. Uncommitted, untracked and ignored files block cleanup. After verification, cleanup may precede integration approval. AEK rechecks that the retained local branch directly names the reviewed commit and that its ancestry and changed paths still agree with the approved base and scope. On interrupted creation, retry with the original approval only if the workspace ownership and untouched pinned base can be verified. Otherwise inspect the path and Git registration manually.

## Native compatibility and optional integrations

AEK generates the same canonical environment skill for Codex and Claude Code. Claude Code's project instructions import shared `AGENTS.md` via `CLAUDE.md`. Its skill and Serena configuration adapters are tested offline. Host discovery, app server tool calls and model-driven activation are measured separately. See the [four-host validation audit](audits/environment-coordination-validation.md).

Superpowers is the default software execution discipline inside the approved AEK lifecycle. Verify native discovery for the exact provider and checkout environment, or explicitly use the bundled degraded-offline lane. AEK does not install or activate plugins. Keep one approved engineering plan and one review record for the task. [Software workflow](skill-management.md#superpowers-and-the-software-workflow)

Worktrunk offers native Git worktree conveniences, branch commands, and optional hooks and agent launch. Upstream documents Homebrew for Linux/macOS, Cargo, and Winget on Windows, where `git-wt` avoids the Windows Terminal alias. Its shell integration and command hooks deserve separate review. Its merge workflow can commit and clean up, including deleting the branch. AEK keeps its narrower Git operations independent and leaves Worktrunk optional. The repository lists MIT and Apache-2.0 licenses. [Official Worktrunk repository](https://github.com/max-sixty/worktrunk)

Install optional Graphify and Serena separately for each OS after approval. Use the pins and commands in the [codebase intelligence guide](codebase-intelligence.md). Refresh an environment observation after changing tools or moving the repository. If no environment meets the request, check the listed requirements before revising the task. If a mapped Windows checkout is reported, use a Linux-native clone for writable delegation.

Future remote entries can describe the same capabilities through the registrable environment schema. Connecting to remote hosts or provisioning them is outside this CLI. Repository and tool outputs remain untrusted evidence. AEK sends no handoff or repository content to a native agent automatically.

## Local reviewer packets

Use a read-only specialist assignment in the approved checkout at its exact base. List the intended files as `git:path/to/file` in the approved assignment's sources. The parent workflow must have an approved plan and be in EXECUTE or VERIFY when collecting evidence.

```sh
aek context retrieve "review question" --intent source --backend native --path path/to/file \
  --workflow TASK --receipt RECEIPT --review-evidence
aek delegate review-packet ASSIGNMENT --data packet-input.json
aek delegate review-packet ASSIGNMENT --data packet-input.json --approve DIGEST \
  --supplied "Reviewer acknowledged receipt"
aek delegate step ASSIGNMENT confirm --data acknowledgement.json
aek delegate step ASSIGNMENT return --data result.json
aek delegate step ASSIGNMENT verify --data verification.json
aek workflow step TASK review --data disposition.json
```

Use project-relative files or stdin. In `packet-input.json`, set `receipt` to the named receipt, `items` to the exact full retrieval objects selected for review, and `budget` to an explicit estimate ceiling within the approved assignment and project limits. Prepare while the receipt is valid. AEK checks the selected IDs, task, provenance and Git bytes without changing the receipt's budget or retention. Send the preview's `packet` manually and attest delivery using its digest.

Add that exact `packet` object to the normal assignment result. Add `packet_digest` to assignment verification. To reconcile it at the parent review gate, add `review_assignment` and `packet_digest` to the normal disposition after the parent reaches REVIEW. The verified assignment and packet must match the current plan attempt, checkout and base. Keep the packet files local and private.

This lane bounds the supplied context. The operator attests reviewer independence, delivery and execution. Filesystem isolation, native session correlation and provider usage are outside its evidence. Linked orchestration and cross-checkout report transfer use their existing interfaces.

### Require several reviewers before closing a parent task

A task can opt in to a multi-reviewer close-out gate by listing
`required_review_assignments` in its workflow plan. Use distinct local,
read-only specialist assignments for that task and use the normal approval,
packet, return, and verification steps for each one. Select an execution mode
that supports the intended concurrency. Balanced permits one active specialist;
Deep Research permits two. The gate does not change those limits.

An accepted workflow review for an opted-in task must supply exactly the
reviewer assignments in the current plan, mapped to their verified digests:

```json
{
  "disposition": "accepted",
  "reviewer": "Sandbox lead",
  "evidence": "Reviewed both returned packets against the pinned acceptance checks.",
  "review_packets": {
    "identity-specialist": "<verified packet digest for identity-specialist>",
    "checksum-specialist": "<verified packet digest for checksum-specialist>"
  }
}
```

Assignments can finish in either order. Missing, unverified, cancelled,
mismatched, and stale-plan returns cannot satisfy the gate. The record step
rechecks the accepted binding against the pinned Git revision before closing.
After a replan, verify fresh results for the current attempt. Existing tasks
that do not opt in continue to support the original single-reviewer flow.

This gate checks local assignment, review packet, and repository evidence.
It does not launch agents, authenticate a native session, or authorize Git
integration. Delivery and execution can remain operator-attested.


### Retry one failed or cancelled reviewer

If a required reviewer fails acceptance or is cancelled after its local packet
was supplied, keep the current parent plan and retry only that assignment. A
verified sibling stays verified. Preview and explicitly approve the retry with
a JSON reason (for example, `{"reason": "Recover the failed fixture review"}`):

```sh
aek delegate retry-review ASSIGNMENT --data reason.json
aek delegate retry-review ASSIGNMENT --data reason.json --approve DIGEST
aek context retrieve "review question" --intent source --backend native --path path/to/file \
  --workflow TASK --receipt NEW-RECEIPT --review-evidence --review-retry ASSIGNMENT
```

Run the normal reviewer packet preview, approval, manual delivery, confirm,
return and verify steps again. Use the new packet digest alongside the
unchanged verified sibling digests. A new CLI invocation can resume the
retry from the saved local state. An old result, duplicate approval or
another verified sibling cannot take the retry slot. Do not use `revise` for a
required review with a supplied packet; it would reuse the old attempt.
If the approved plan, base or pinned inputs changed, the old reviewer
receipts do not satisfy the gate. Replan and name fresh reviewer assignments
if necessary. A retry does not launch a worker or contact any service.
