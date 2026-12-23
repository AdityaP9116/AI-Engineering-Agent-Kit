# Installation and troubleshooting

Recommended setup uses the reviewed AEK wheel and uv on Windows PowerShell or Ubuntu (including WSL2). The package supports Python 3.11–3.13. Use Python 3.12 for a new install. Git is required for the recommended repository journey. Node, OpenSpec, native clients, plugins, model subscriptions and credentials are optional for the local CLI path.

## Install an exact version

Download the 1.0.1 wheel and `SHA256SUMS` from the [v1.0.1 release](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/releases/tag/v1.0.1), the latest published version, and compare the wheel's SHA-256 with its line in that file. To build from source instead, check out the `v1.0.1` tag, use uv 0.12.6 and run `uv build --offline --python 3.12` to build a wheel and source distribution. `SHA256SUMS` covers the published files, and a local build can have a different hash. The main branch builds the unpublished [1.1.0 candidate](release-notes-v1.1.0.md). Provision Python 3.12 before going offline if needed. The wheel has zero runtime dependencies. [Release notes](release-notes-v1.0.1.md)

### Windows PowerShell

~~~powershell
$wheel = 'C:/artifacts/ai_engineering_agent_kit-1.0.1-py3-none-any.whl'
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
wheel=/path/to/ai_engineering_agent_kit-1.0.1-py3-none-any.whl
sha256sum "$wheel"
uv tool install --offline --python 3.12 "$wheel"
export PATH="$(uv tool dir --bin):$PATH"
command -v aek
aek --version
aek doctor --global
~~~

PATH assignments above apply to the current shell. For persistent setup, review the shell changes proposed by `uv tool update-shell` and open a new terminal. If an older `aek` is already on PATH, check the resolved executable before retrying. Install or replace an older executable using the reviewed new wheel and `uv tool install --offline --python 3.12 --force <wheel>`. Project-managed adapter files have a separate upgrade step. [Official uv tool guidance](https://docs.astral.sh/uv/guides/tools/) · [Adapter upgrade and recovery](central-management.md#inventory-upgrade-and-rollback)

### Test a release file

`examples/release_install.py` installs one wheel with a separate home and tool folder, then completes a task with it. AEK has to refuse a broken change that comes with "tests passed", a weakened test, a test that quits early, an uncommitted change and a made-up approval, and accept the fix after running the approved test itself. It needs uv, Git and Python 3.11 or newer, and leaves your own installation alone.

~~~sh
python examples/release_install.py PATH_TO_WHEEL --sums SHA256SUMS
python examples/release_install.py PATH_TO_WHEEL --previous PATH_TO_EARLIER_WHEEL
~~~

`--previous` sets the project up with an earlier release first, so it also tests the upgrade and the older records. `--source src/aek` checks that the wheel holds exactly that folder's files, and `--tag v1.1.0` that it has that version. The `Install test` workflow runs both on Windows and Ubuntu for version tags, published releases and packaging changes, or when started by hand. A release starts it only once it is public, so run it by hand or push the tag first. A commit message with `[skip ci]` stops it for pushes, tags and pull requests. The wheel needs `aek check`, so 1.0.1 and older can only be the earlier file.

## Start a local Git project

For a new project, create the directory, run `git init` and make a starting commit using your normal Git identity. A starting commit gives a local repository a stable registry identity. For an existing project, enter the checkout root. Run from there, or pass `aek --root PATH` before the command.

~~~sh
aek doctor
aek profile list
aek init --id my-project --profile general --no-notion-mcp --register --dry-run
aek init --id my-project --profile general --no-notion-mcp --register --approve-init DIGEST
aek validate
aek projects status my-project --tasks
aek workflow catalog
~~~

The approval digest covers initialization and the registry update. Choose `--provider codex` or `--provider claude` to generate only that host's files. The built-in default generates both. For a project without central registration, omit `--register` and optionally use `--no-central`. Core commands need no account, host connection or plugin. [Engineering workflow](workflows.md)

| Recommended template | Profile | Practices and suggested entry point |
| --- | --- | --- |
| AI/ML and kernel engineering | `ai-kernels` | Correctness reference, numerical tolerances, hardware constraints, baseline and profiling. Start with research or `kernel-optimization`. |
| Scientific research | `ml-research` | Questions, provenance, hypotheses, reproducibility, uncertainty and limitations. Start with `deep-research` or `scientific-research`. |
| Robotics and embedded | `robotics` | Interfaces, hardware and safety constraints, simulations and integration checks. Start with feasibility, architecture or `robotics-development`. |
| Hackathon and general software | `general` | MVP scope, focused verification, demo and delivery. Start with ideation or `feature-development`. |

Profiles give project-level guidance. A module selects one activity and a recipe combines modules. Templates retain project and host authorization settings. Review real toolchain and hardware prerequisites separately. Existing `hardware-eda` and `devops` profiles remain available as domain guidance.

## Adopt a repository with custom instructions

Use the same preview with the intended settings. A conflicting preview exits 1 and reports `conflict` for that path in `files`. Applying with the conflict exits 2 before writing adapters or project state. Get the proposed file, for example with `aek init --id my-project --no-notion-mcp --show-file AGENTS.md`. It returns JSON with a `content` field. Merge the proposal into the existing instructions after review, retaining local policy. AEK recognizes the complete generated policy inside a custom file. Preview again and apply when it reports no conflicts. An interrupted additive initialization may already have published individual complete files. New project settings are published after the managed adapters. Local project records are created after the settings are written. Preview remaining files and rerun using the same settings.

For an approved optional Notion host entry, preview `.codex/config.toml` or `.mcp.json` with the same settings and preserve other server entries. Choose only reviewed integrations. See [Notion V2](notion-v2.md) and [compatibility](compatibility.md).

## Register and manage checkouts

For a checkout already initialized without registration, run the standalone registration command. Multiple projects share one OS-local executable and AEK home while keeping their own settings and records.

~~~sh
aek projects register /absolute/path/to/project --as engineering
aek projects register /absolute/path/to/project --as engineering --approve DIGEST
aek projects status engineering --tasks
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
