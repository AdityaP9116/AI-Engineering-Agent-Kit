# Advanced orchestration

Use the existing `aek models recommend` for legacy model guidance. Use `aek orchestration recommend` to connect task capabilities, native models, environment placement and an optional independent assignment. The recommendation reads only local records. It produces a decision, reasons, limits and next steps. Native sessions and existing delegation and API approvals govern subsequent execution.

## Start with a local recommendation

Use project-relative JSON files or `--data -` to read JSON from stdin. All examples assume an initialized AEK project and a committed Git checkout.

```console
aek environments discover my-host --group machine
aek environments register my-host --observed --data .aek/local/environment.json
aek orchestration recommend --data .aek/local/routing.json
```

Save the discovery JSON to `.aek/local/environment.json` before registration. Example recommendation input:

```json
{
  "task": {
    "category": "debugging",
    "domain": "python",
    "complexity": 2,
    "risk": 2,
    "context_tokens": 700
  },
  "current": {"host": "codex", "environment": "my-host", "model": "registered-model-id"},
  "requirements": {"tools": ["python"]}
}
```

`task` uses existing category, complexity, ambiguity, novelty, risk, tools and failure fields. Optional `domain` and `verification` values capture the operator's domain and need for numerical, reproducibility or security verification. `task_id` can supply the existing parent profile and verified failure history. Explicit fields, workflow observations, defaults and unknowns have separate provenance. Difficulty guides effort. Use a top-level `effort` override to request low, medium, high or xhigh. A recommendation reports the nearest effort supported by the configured model. High ambiguity prompts clarification. Two observed failures prompt re-diagnosis.

The policy prefers retaining a sufficient current session. Set `prefer_current` to `false` to compare verified options without that preference. Eligible switches need sufficient context, model tools, suitable capability, included billing and a compatible native host. Tier labels are user-supplied capability assumptions. The default context ceiling comes from the project's focused budget. A smaller `context_budget` can narrow the transfer. Local deterministic tasks can skip model selection.

## Record model and host evidence

Model declarations stay in `.aek/project.toml`. An environment must have a fresh observation for the exact native checkout and a callable provider tool. Inspect the native picker for model availability or use evidence from a previously authorized session.

```console
aek orchestration observe registered-model-id --host codex --environment my-host --data .aek/local/model-evidence.json
```

Provide `state` and `evidence` in the JSON. States distinguish `documented`, `host-metadata`, `authenticated`, `exercised` and `blocked`. The authenticated and exercised levels carry operator-attested evidence of access or successful use. AEK records the environment, exact model declaration and native host executable metadata in the binding. Environment refresh, changed model configuration and expiry require new evidence. Use the model picker or an existing authorized session for the check. Confirm the active authentication mode and the billing classification in the host. Keep credentials and transcripts out of evidence.

For CPU, RAM, GPU, executables, verified integrations, OS, native versus WSL, and writable checkout needs, use the existing environment requirement fields. AEK considers active reservations. A blocked recommendation includes the missing capability or evidence. Without sufficient observed facts, the current-session fallback is conditional. Windows and WSL have separate local observations. Use a native Linux checkout to place WSL work.

## Preview and approve a specialist

Compare solo work, focused evidence, a model change and one proposed specialist. Provide an independent outcome that cannot be covered as cheaply by the same task. The role can also guide the primary. Economy allows zero specialists, Balanced allows one, and Deep Research allows two active specialists. AEK checks occupied slots, overlapping writes and duplicate objectives.

Add a bounded `specialist` and a parent `task_id` to the recommendation JSON. An independent review uses read-only scope. A separate writable deliverable needs exact `scope` paths and `requirements.write`. A specialized environment also needs a specified workload.

```json
{
  "purpose": "independent-review",
  "role": "Numerical Correctness Reviewer",
  "objective": "Check signed integer boundaries against the reference implementation",
  "why": "A separate derivation can expose a shared assumption in the test oracle",
  "context_tokens": 300
}
```

```console
aek orchestration recommend --data .aek/local/routing.json --record recommendation-id
aek orchestration preview-handoff check-numerics --recommendation recommendation-id --data .aek/local/handoff.json
aek delegate plan check-numerics --data .aek/local/assignment-request.json --approve EXACT_DIGEST
aek delegate handoff check-numerics
```

The handoff JSON supplies `primary`, the pinned Git `base`, approved `sources`, `acceptance`, `verification`, `deliverables` and `review`. Optional inputs, dependencies and constraints carry additional scope. Save the preview's `request` object as `assignment-request.json`. Use the exact digest from that preview. The existing proposal checks real Git identity, base commit and writable scope. The approved contract binds the recommendation, model, target, references, scope and context ceiling. AEK rechecks the native model and target before supplying a linked handoff. Changed assumptions require a fresh review. Use the existing worktree commands for writable assignments.

Phase 7 ranks explicitly approved AEK knowledge pointers. Linked packets contain references and task criteria. The packet fits the project budget and remains untrusted evidence. Supply it manually under the native host's approval policy.

## Record reviewed results and usage

Use the standard delegation steps for acknowledgement, execution attestation, result and verification. For comparative feedback, a reviewer can optionally include `contribution` and `contribution_evidence` with `delegate step verify`. The accepted states are `useful`, `not-useful` and `unknown`. An outcome can then reference the exact verified assignment or a linked reviewed primary workflow.

```console
aek orchestration outcome recommendation-id --data .aek/local/outcome.json
aek orchestration report recommendation-id
aek usage report
```

Supply actual `strategy`, `rationale` and, for the specialist strategy, the approved `assignment` ID. Optional `host`, `model`, `assessment` and `reported` fields attribute actual execution. Reported metrics can include provider token counts, tool calls, elapsed and review times, external requests, revision count and reservation duration. The report separates actual assignment state, reviewed acceptance, operator execution attestation, a handoff context estimate and any available reported usage. Unavailable metrics stay null. Subscription quotas and per-token prices are outside the estimate.

Two distinct verified reviews under the same task, host and model assumptions can discourage an equivalent specialist proposal when both reviewers observed no distinct contribution. The recommendation cites the outcome IDs. Set `ignore_history` to `true` to reconsider within the same safety and placement constraints.

## Native interfaces and optional routers

Codex supports `/model`, `/status`, a startup model flag, reasoning configuration and native subagents. Claude Code supports `/model`, `/effort`, `/status`, `/usage`, model and effort startup flags, and native subagents. Check each authenticated host separately. CLI presence, an API catalog entry, and a native model entitlement are different evidence. [Codex developer commands](https://developers.openai.com/codex/cli/reference) · [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Claude Code native CLI](https://code.claude.com/docs/en/cli-reference) · [Claude Code model configuration](https://code.claude.com/docs/en/model-config) · [Claude Code subagents](https://code.claude.com/docs/en/sub-agents)

LiteLLM and RouteLLM are optional external approaches. The Phase 9 recommendation stays local and uses project model records and native host permissions. Paid API requests continue through the existing exact one-shot request preview and approval. See the [validation audit](audits/advanced-orchestration-validation.md) for the upstream study and fixtures.
