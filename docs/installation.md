# Installation and troubleshooting

Recommended setup uses the reviewed AEK wheel and uv on Windows PowerShell or Ubuntu (including WSL2). The package supports Python 3.11–3.13. Use Python 3.12 for a new install. Git is required for the recommended repository journey. Node, OpenSpec, native clients, plugins, model subscriptions and credentials are optional for the local CLI path.

## Install an exact version

Obtain the wheel for the exact version and compare its SHA-256 to the checksum supplied with the distribution. The examples select the 0.4.1 candidate. For a verified source snapshot, build the artifacts with `uv build --offline` using a compatible build toolchain. On a machine without Python 3.12, provision it before going offline, for example with `uv python install 3.12`. The wheel has zero runtime dependencies.

### Windows PowerShell

~~~powershell
$wheel = 'C:/artifacts/ai_engineering_agent_kit-0.4.1-py3-none-any.whl'
Get-FileHash -Algorithm SHA256 -LiteralPath $wheel
uv tool install --offline --python 3.12 $wheel
$env:Path = "$(uv tool dir --bin);$env:Path"
Get-Command aek
aek --version
aek doctor --global
~~~

### Ubuntu and WSL2

Install the tools inside Ubuntu. Use a native Linux checkout and a separate Ubuntu AEK home.

~~~sh
wheel=/path/to/ai_engineering_agent_kit-0.4.1-py3-none-any.whl
sha256sum "$wheel"
uv tool install --offline --python 3.12 "$wheel"
export PATH="$(uv tool dir --bin):$PATH"
command -v aek
aek --version
aek doctor --global
~~~

PATH assignments above apply to the current shell. For persistent setup, review the shell changes proposed by `uv tool update-shell` and open a new terminal. If an older `aek` is already on PATH, check the resolved executable before retrying. Install or replace an older executable using the reviewed new wheel and `uv tool install --offline --python 3.12 --force <wheel>`. Project-managed adapter files have a separate upgrade step. [Official uv tool guidance](https://docs.astral.sh/uv/guides/tools/) · [Adapter upgrade and recovery](central-management.md#inventory-upgrade-and-rollback)

## Start a local Git project

Create the directory and initialize Git with `git init` for a new project. For an existing project, enter the checkout root. Run from that directory, or pass `aek --root PATH` before the command.

~~~sh
aek doctor
aek init --id my-project --no-notion-mcp --dry-run
aek init --id my-project --no-notion-mcp
aek validate
aek context brief --level 1
~~~

Use `--profile` to select bundled domain guidance and `--provider codex` or `--provider claude` when only one set of adapters is wanted. The built-in default generates both. Use `--no-central` to start with built-in defaults and bypass the user home during initialization. Core commands need no account, host connection or plugin. [Engineering workflow](workflows.md)

## Adopt a repository with custom instructions

Use the same preview with the intended settings. A conflicting preview exits 1 and reports `conflict` for that path in `files`. Applying with the conflict exits 2 before writing adapters or project state. Get the proposed file, for example with `aek init --id my-project --no-notion-mcp --show-file AGENTS.md`. It returns JSON with a `content` field. Merge the proposal into the existing instructions after review, retaining local policy. AEK recognizes the complete generated policy inside a custom file. Preview again and apply when it reports no conflicts. An interrupted additive initialization may already have published individual complete files. New project settings are published after the managed adapters. Local project records are created after the settings are written. Preview remaining files and rerun using the same settings.

For an approved optional Notion host entry, preview `.codex/config.toml` or `.mcp.json` with the same settings and preserve other server entries. Choose only reviewed integrations. See [Notion V2](notion-v2.md) and [compatibility](compatibility.md).

## Register and manage checkouts

Register after initialization. Multiple projects use one OS-local executable and AEK home, while every checkout keeps its own settings and records.

~~~sh
aek projects register /absolute/path/to/project --as engineering
aek projects register /absolute/path/to/project --as engineering --approve DIGEST
aek projects status engineering --inspect
~~~

On Windows use an absolute path such as `C:/code/my-project`. Replace `DIGEST` with the value printed by the reviewed preview. Use `aek projects list` from the same OS to locate registered projects. [Configuration ownership, planned upgrades and rollback](central-management.md)

## Troubleshooting

Use the [capability configuration guide](central-management.md#capability-configurations) after local setup to select optional integrations and check their readiness.

| Symptom | Check and action |
| --- | --- |
| Missing Python | Run `uv python find --offline 3.12`. Provision Python and uv in the target OS before an offline install. |
| Git missing or wrong checkout | Run `git --version` and `git rev-parse --show-toplevel`. Use Git in the same OS as the checkout and pass the correct root. |
| Shell cannot find AEK or loads an older executable | Inspect `uv tool dir --bin` and the shell resolution as above. Recheck `aek --version` after updating PATH. |
| Existing project file conflicts | Read the preview file map and merge the generated `content` from `--show-file`. A fresh preview reports the remaining conflicts. |
| Invalid configuration | Check `.aek/project.toml` for valid TOML and known schema and keys. Inspect `aek config show` for user defaults. Run `aek validate` after corrections. |
| Missing optional integration | Run `aek integrations --project` and the subsystem status or doctor command. Use native Git-aware lookup when semantic or graph tools are unavailable. Keep local planning if OpenSpec is missing. |
| Registration missing or points to another checkout | Compare `aek projects list` and `projects status KEY --inspect` in the current OS. Preview a register or move of the intended checkout and verify both path and identity. |
| Upgrade rejected or interrupted | Run `aek upgrade history`. For a pending journal, rerun its originally approved command with the same digest and executable. A file that matches neither reviewed state requires manual reconciliation. |
| Need to revert or restore | Use a fresh rollback preview for the latest completed upgrade. Restore a stopped, matching private-state backup when needed. [Recovery steps](central-management.md#backup-and-restore) |

## Optional codebase intelligence

Native lookup works in a Git worktree. Graphify and Serena install separately, into the operating system where the tools will run. Run `aek intelligence status` to inspect availability. Use the [codebase intelligence guide](codebase-intelligence.md) to preview scoped index creation and explicit Serena host configuration. To add the new skill to an existing project, start with `aek init --dry-run`. Exact legacy generated copies are accepted without replacement.




## Environment coordination

Use the same AEK project ID in native clones on Windows and Ubuntu. Discover each host from its own shell and keep runtime dependencies separate. See [registration and setup](environment-coordination.md).

## Managed skill extensions

Preview an exact provider-local installation with aek skills. Obtain approval for the preview digest and verify native discovery independently after installation. [Skill installation](skill-management.md#install-update-and-roll-back).

## Optional session memory

The local adapter needs only the installed AEK CLI and Git. It is disabled by default. Initialize separate native checkouts on Windows and Ubuntu, show the project policy with `aek memory status`, and approve only the desired capture scope. A portable import uses JSON reviewed in the receiving checkout. [Setup and privacy controls](session-memory.md#enable-and-capture).

## Optional scientific research tooling

Base AEK supports local scientific evidence with Python and Git on Windows and Ubuntu. Crossref lookup uses an explicit request preview. PDF processing and any PaperQA runtime remain separately reviewed tools in isolated environments. [Setup and compatibility](scientific-research.md#external-integrations-and-setup).

## Context retrieval

In either the generated Codex or Claude Code adapter, select a task with `aek workflow list`. Read the task contract and approved plan pointers with `aek workflow context TASK --resume`. Discover retained research and reviewed decisions through the local CLI, and use `aek handoff create` with the task ID before switching sessions or hosts. The same records work from a terminal without either host. [Task resumption and artifacts](knowledge-continuity.md)

AEK ships native context routing, log selection and Git-scoped packages with the base CLI. Preview the additive canonical skill with `aek init --dry-run` in an existing project. Optional Context Mode and Repomix are independent runtime installations. Context7 access requires review and a process-local credential. [Setup and disabling optional integrations](context-optimization.md).
