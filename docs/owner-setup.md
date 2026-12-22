# First project with AEK 1.0

Install the verified wheel from the [v1.0.1 release](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/releases/tag/v1.0.1) once in Windows PowerShell and once inside Ubuntu if you use both. Use Python 3.12 for setup, an OS-local tool installation and AEK home, and a native Linux checkout when using WSL. Compare the wheel's SHA-256 with `SHA256SUMS` before installing. [Commands for Windows and Ubuntu](installation.md#install-an-exact-version)

## Set up one checkout

For a new project, run `git init` and make a first commit. For adoption, open the current Git checkout and preserve its existing instructions.

```console
aek --version
aek doctor --global
aek profile list
aek init --id mesh-tools --profile general --no-notion-mcp --register --dry-run
aek init --id mesh-tools --profile general --no-notion-mcp --register --approve-init DIGEST
aek validate
aek projects status mesh-tools --tasks
```

Use the exact digest from the reviewed preview. If the preview reports an existing policy conflict, read the proposed file with `aek init --show-file AGENTS.md`, merge it with the owner's instructions and repeat the preview. Choose `ai-kernels`, `ml-research`, `robotics` or `general` to match the work. [Templates and adoption](installation.md#start-a-local-git-project)

Start in Core without credentials. If optional capabilities are useful, configure only those you want in project or host settings. For a task, Full makes relevant configured capabilities eligible and Custom limits eligibility to the names in `contract.integrations`. Check `aek integrations --project` for readiness. Missing tools can fall back to native Git, local research and local records. Host sign-in and service permissions are separate from AEK configuration. [Capability setup](central-management.md#capability-configurations) · [Integration support](compatibility.md#v10-qualification)

## Pick work and keep its evidence

Open the same checkout in Codex or Claude Code if installed. Use the bundled engineering workflow guidance, or run the same commands directly. Review the output of `aek workflow catalog` and choose the stopping point with one of these selections.

| Request | Workflow selection and boundary |
| --- | --- |
| Research thoroughly | `--recipe deep-research`. Stop at a source-linked synthesis and record caveats. |
| Plan only | `--module planning` for a scoped and reviewed plan. Use `--recipe project-planning` for architecture followed by planning. |
| Implement an approved change | `--module implementation`. Supply `contract.files` in the task JSON. Use `--change` with an approved OpenSpec change, or link an applicable reviewed planning task. |
| Verify | `--recipe code-review`. Record evidence for each criterion and stop after review. |
| Carry work through delivery | `--recipe complete`. Supply the implementation scope and advance to each next module explicitly. |

For a planning-only task, start with `aek workflow start mesh-plan --module planning --objective "Plan mesh validation" --criterion "Reviewed scope and test plan"`. Inspect it with `aek workflow context mesh-plan`. Follow the workflow steps to record diagnosis, plan, reviewed output and verification. Keep research sources, approved plans and decisions linked to the task instead of copying their contents into the handoff. [Step inputs and exit rules](workflows.md#standalone-modules-and-recipes) · [Knowledge and artifact ownership](knowledge-continuity.md)

At a stopping point, create a handoff with `aek handoff create HANDOFF --data handoff.json`. Include `task_id`, `objective` and `next_action`. Use the `record` step to close a reviewed module. In a later session, list work with `aek projects status mesh-tools --tasks` and resume with `aek workflow context mesh-plan --resume`. Read one linked artifact using `aek workflow artifact REF --task mesh-plan`, using a reference shown in the task. Resolve any stale evidence or approval before continuing.

## Upgrade later

Stop project writers and back up private project state before replacing the executable. Install the next verified wheel and inspect `aek upgrade --dry-run` in each checkout. If it proposes managed changes, review them before `aek upgrade --approve DIGEST`. Keep an untouched copy of the original state. [Upgrade, rollback and same-checkout restore](central-management.md#inventory-upgrade-and-rollback)
