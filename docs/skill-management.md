# Skill management

Use `aek skills` when an engineering task needs a capability that the project may already have. AEK keeps the canonical library in the package and records external, project-authored, reusable, native, and plugin candidates in the existing private Store. Registrations, immutable inspections, deterministic evaluations, approvals, installations and native observations have separate records.

## What a project gets

`aek init` installs five skills. An agent sees the name and description of every installed skill at the start of each session, so the default holds only what most coding tasks need.

| Skill | Why it stays |
|---|---|
| `aek-project-context` | Start or resume a task from AEK's record |
| `aek-engineering-workflow` | Take a change through plan, test evidence and review |
| `aek-systematic-debugging` | Diagnose before another attempt, and record what was tried |
| `aek-codebase-intelligence` | Find and check the relevant code. Two of the others rely on it |
| `aek-session-handoff` | Leave a record the next session can continue from |

A profile adds its own: `ai-kernels` gets `benchmark-kernel` and `numerical-correctness`, `robotics` gets `robotics-validation`, `hardware-eda` gets `rtl-verification`, and `devops` gets `infrastructure-review`. `ml-research` gets `ml-experiment`, `numerical-correctness`, `research-orchestrator`, `literature-review`, `research-synthesis`, `experiment-design` and `scientific-evidence`.

The others stay in the package and work without installing. `aek workflow context` names the skill for the current step and the command that prints it.

```text
aek skills list
aek skills read aek-model-routing
```

To install more in a new project, repeat `--skill NAME` with `aek init`. In an existing project, add `skills = ["model-routing"]` under `[project]` in `.aek/project.toml` and run `aek init` again. AEK 1.0.1 and older refuse a project file with that line.

Projects set up before this change keep every skill they have. On the machine that installed them, `aek upgrade` lists the ones outside the default as `obsolete`. In a fresh clone it doesn't mention them, because that list comes from the local record. It never updates or removes them. Delete their folders yourself, or list them under `skills` to keep them current.

## Discover

```text
aek skills list
aek skills find "CUDA numerical correctness" --provider codex
aek skills find "RTL verification" --provider claude --environment ubuntu
aek skills find "observability and instrumentation" --public-query "observability instrumentation"
aek skills find "observability and instrumentation" --external-result .aek/local/skills-search.txt
```

The result groups bundled skills first, then managed revisions with a current approval or verified installation, native capabilities, and unreviewed candidates. Relevance comes from names, descriptions and activation conditions. AEK does not rank by popularity.

For each managed match, `compatibility` reports eligibility for the requested environment. The per-provider `availability` fields report actionable approval, installation, file integrity, operator-attested native discovery, and behavioral verification separately. An approval can be actionable before files are installed. An installed skill can have matching files while native discovery and behavior remain unverified. If changes invalidate the preview, AEK retains the approval for review and excludes it from current availability.

Without `--environment`, installation evidence is scoped to the current checkout and OS. With it, AEK requires a fresh observation for that checkout and OS and respects any named environment on the approval or receipt. Specify the environment to see native discovery for that scope in the availability fields. Foreign, stale, or unknown environments yield unverified installation evidence. Discovery still returns relevant candidates for review. Project profile restrictions also apply during installation.

The public-query flag returns a command for the operator to review. Run the official pinned Vercel CLI with generic public terms, save its output as UTF-8, then ingest the text with `--external-result`. Candidates from that output retain the package and skill names and require a separate Git pin and review. Private task descriptions stay local. `aek skills doctor` lists the native integration contracts. [Find Skills](https://skills.sh/vercel-labs/skills/find-skills) · [Vercel Skills CLI](https://github.com/vercel-labs/skills)

## Inspect and evaluate

Use an already obtained Git checkout for a public upstream candidate. The source declaration contains the upstream HTTPS GitHub repository and license evidence. The checkout's configured origin must match. Use the full source commit from Git, then distinguish it from the AEK revision digest returned by inspection.

```text
aek skills inspect obs --repo LOCAL_GIT_CHECKOUT --source skills/observability-and-instrumentation --commit FULL_GIT_COMMIT --data .aek/local/source.json
aek skills status obs
aek skills evaluate obs --revision REVIEW_DIGEST --data .aek/local/cases.json
```

Example source data can contain `upstream`, `license`, `license_evidence`, `providers`, `environments`, `profiles`, `tools`, `integrations`, `activation`, `dependencies` and `permissions`. If a pinned package has only a repository-root `LICENSE`, AEK copies that exact blob into the reviewed bundle. Review applicability of the license and notices before approval. For a working draft, omit `--repo` and `--commit` and give a local source directory. Its content hashes provide the pin.

Inspection reads Git blobs or bounded local UTF-8 files without running their instructions. It checks directory and skill names, frontmatter, file types and modes, cross-platform path conflicts, Markdown links, and hashes. It flags executable resources, automated hook or MCP files, tool permissions, destructive instructions, credential collection, suspicious data transfer, global changes and download-and-execute patterns. The portable installer accepts instruction-only bundles and bounded text support under `references/`, `assets/` or `examples/`. Complex YAML, provider extensions, scripts and dependencies need native review. Review the source before approving because a static scan covers only the patterns it can recognize. [Agent Skills specification](https://agentskills.io/specification)

A cases file uses the following shape.

```json
{
  "cases": [
    {"task": "Add observability instrumentation to a service", "expected_activate": true},
    {"task": "Write a cookbook", "expected_activate": false}
  ]
}
```

The offline check compares identical task text with and without the candidate. It reports deterministic metadata selection, static findings, selected instruction bytes, estimated context, elapsed selection time and tool-call count. Provider-reported usage is recorded separately when supplied as evidence. To record an approved paired native trial, use `skills record-trial` with a provider, model, approval reference, token budget and per-case `with_skill` and `without_skill` outcomes. Each run includes a pass/fail flag and evidence, with optional provider tokens, latency and tool calls. AEK records those outcomes as operator-reported. The command does not launch a model.

### Optional NVIDIA checks

In an isolated, approved Python 3.12–3.14 environment, install the reviewed `skillevaluator==1.0.1`. Run `skillevaluator quality-check REVIEWED_SKILL_DIRECTORY --report cli` and `skillevaluator harness-check REVIEWED_SKILL_DIRECTORY --harness codex,claude-code`. Keep the results with the review evidence. Quality and harness checks are offline advisory checks. NVIDIA's broader static validation may require additional scanners. Live evaluation requires a separately approved environment, reviewed cases and model access. [SkillEvaluator documentation](https://docs.nvidia.com/skills/skillevaluator/) · [Official release](https://pypi.org/project/skillevaluator/1.0.1/)

## Create

```text
aek skills create spectral-calibration --data .aek/local/draft.json
aek skills evaluate spectral-calibration
```

A draft contract takes a skill name and capability, activation and non-activation conditions, inputs, outputs, workflow steps, verification, failure handling, permission boundaries and representative cases. Optional fields select the providers, environment, engineering profiles, required capabilities, license, and supporting text files. Drafts go under ignored `.aek/local/skills/drafts/`. Open this directory in the existing native Codex Skill Creator or Anthropic Skill Creator when a host-specific improvement is needed. Reinspect the saved version and repeat the comparable checks after changes. For example, a spectral calibration skill can guide a lab review of a pinned reference table with an explicit tolerance and a missing-data failure case. [Codex build skills](https://developers.openai.com/codex/skills) · [Anthropic Skill Creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator)

## Install, update and roll back

```text
aek skills install obs --provider codex --revision REVIEW_DIGEST
aek skills approve obs --action install --provider codex --revision REVIEW_DIGEST --approve PREVIEW_DIGEST --approved-by OWNER
aek skills install obs --provider codex --approve PREVIEW_DIGEST
aek skills status obs --provider codex --environment windows
```

An approval binds the action, exact checkout, provider, operating environment, reviewed source, file hashes, evaluated revision, and prior destination state. The preview lists affected files, required tools, dependencies, permissions, recovery guidance and network behavior. Installation copies eligible reviewed project files to `.agents/skills/` or `.claude/skills/`. AEK hashes the destination before recording success.

Reopen or refresh the native host and use `aek skills verify` with the installed provider, a fresh registered environment, an observed state, and evidence. For managed copies, AEK binds the operator observation to the exact install operation, revision and current files. Updating, rolling back, disabling, or editing a skill invalidates its earlier observations. Active installations require a fresh observation after a change or after evidence expires. `skills status` preserves prior observations and indicates whether each is current. Observations recorded before this binding was available remain historical. Behavioral trials remain separate operator reports.

Use `update` with a newly inspected and evaluated revision. Use `aek skills compare ID --previous OLD_DIGEST --revision NEW_DIGEST` to review the instruction diff, changed resource hashes, and changes to requirements and findings. Review `affected` in the update preview before approving it. Use `rollback --revision PRIOR_REVIEW_DIGEST` to restore an exact previously installed revision from the validated private snapshot. Use `disable` to archive the exact managed directory outside discovery. Each action uses its own preview and approval. If the process is interrupted, repeat the same operation with its original approval. Supporting files are written before the entrypoint and the pending receipt preserves the recovery information. When unexpected files or modifications appear, reconcile them with the owner before trying again. Backups remain in `.aek/local/skills/backups/`.

`skills catalog` exports metadata for revisions with a current approval or verified installation in the local checkout. Reinspect and approve the candidate in the receiving checkout. Use a separate native approval for global, user-level, or externally managed installations. Vercel's `add --copy --agent` and native provider install mechanisms can manage their own project or user copies. Keep those paths separate from AEK-owned destinations. [Vercel installation and removal](https://github.com/vercel-labs/skills) · [Claude Code skills](https://code.claude.com/docs/en/skills)

## Superpowers and optional libraries

Use Superpowers through its official Codex plugin marketplace or Claude Code's `/plugin install superpowers@claude-plugins-official` command after owner approval. AEK records plugin provenance and native observations. The native host owns hook execution and upgrades. Keep the approved OpenSpec change, AEK workflow and resource limits authoritative, including approvals before new worktrees or specialist dispatch. Agents use its procedures only when the task names it, and then within that plan. [Official Superpowers setup](https://github.com/obra/superpowers#installation)

Addy Osmani's library includes candidate gaps in observability and accessibility. Planning, debugging, worktrees, and test-driven development overlap with existing AEK, OpenSpec and Superpowers practices. Select individual skills by need and review their entire bundle, including any optional executable support. The [validation audit](audits/skill-management-validation.md) separates real installs, native discovery, and deterministic checks. [Agent Skills upstream](https://github.com/addyosmani/agent-skills)
