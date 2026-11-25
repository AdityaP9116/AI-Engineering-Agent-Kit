# Installation

AEK supports Python 3.11 and newer. Use uv 0.12.6 for offline builds with the bundled build backend. A compatible `uv_build` version can also be obtained by online build frontends.

## Ubuntu and WSL2

Use uv and Git inside Ubuntu for projects developed in WSL. Prefer a checkout on the Linux filesystem. Install host clients inside that environment if you want to use their CLIs there.

```sh
cd /path/to/AI-Engineering-Agent-Kit
uv python install 3.12
uv tool install --python 3.12 .
cd /path/to/project
aek doctor
aek init --id my-project --profile ml-research --dry-run
aek init --id my-project --profile ml-research
aek validate
```

## Windows PowerShell

```powershell
Set-Location 'C:/path/to/AI-Engineering-Agent-Kit'
uv tool install .
$project = 'C:/path/to/project'
aek --root $project doctor
aek --root $project init --profile ai-kernels --dry-run
aek --root $project init --profile ai-kernels
aek --root $project validate
```

For a local wheel, run `uv tool install --offline /path/to/ai_engineering_agent_kit-0.4.0-py3-none-any.whl`. Existing Python 3.11 is sufficient. If the shell does not find `aek`, use the uv tool bin location shown by `uv tool dir --bin`.

## Existing settings and reinstalling

The installer copies portable skills into `.agents/skills/aek-*/` and `.claude/skills/aek-*/`. Select a single host with `--provider codex` or `--provider claude`. Select both by omitting the option. Shared instructions live in generated `AGENTS.md`. Claude loads the project policy through `CLAUDE.md`.

`init --dry-run` reports creates, unchanged files and conflicts. `init --show-file AGENTS.md` returns the proposed content. To retain existing instructions, review and integrate the generated policy in the existing file. AEK recognizes the generated instructions inside that file. If Notion is enabled, merge the generated server entry into the existing provider configuration with `--show-file .codex/config.toml` or `--show-file .mcp.json`. AEK recognizes compatible server entries and preserves unrelated settings. Until conflicts are resolved, apply exits before writing files.

A conflicting dry run exits with status 1 and marks the path as `conflict` in the JSON file map. Applying while that conflict remains exits with status 2. The `--show-file` response is JSON. Review and merge its `content` field into the existing instructions, then preview again before applying.

The project configuration is `.aek/project.toml`. Explicit values that disagree with established settings fail. To change modes, profiles or providers, review the configuration and rerun dry-run. Remove or archive obsolete generated files after checking for user edits. Initialization adds missing files. If interrupted, preview the remaining files before rerunning. For an existing project's managed adapter updates, use `aek upgrade` and approve the exact manifest. Use `aek upgrade history` to inspect interrupted operations and `aek upgrade rollback` to preview restoration. [Central management and recovery](central-management.md). Filesystems need atomic no-replace publication support (Windows rename or POSIX hard links within the project filesystem).

The SQLite database and Notion links live under `.aek/local/`. Keep a private backup before removing or relocating this directory. To uninstall, use the inventory from `aek init --dry-run` and manually remove only reviewed AEK files and entries. Use `uv tool uninstall ai-engineering-agent-kit` to remove the CLI from uv's tool environment.

## Optional codebase intelligence

Native lookup works in a Git worktree. Graphify and Serena install separately, into the operating system where the tools will run. Run `aek intelligence status` to inspect availability. Use the [codebase intelligence guide](codebase-intelligence.md) to preview scoped index creation and explicit Serena host configuration. To add the new skill to an existing project, start with `aek init --dry-run`. Exact legacy generated copies are accepted without replacement.

## Registry

Use `aek projects` for OS-local registration and checkout lifecycle management. The explicit registry-directory mode remains available for existing portfolio workflows. [Central project registry](central-management.md#initialize-or-register).

Use a dedicated private directory and initialize the project with `--registry-directory /path/to/registry`. Refresh the mapping after research or Notion changes with `aek registry sync --directory /path/to/registry`. Inspect it using `aek registry list --directory /path/to/registry`. The registry associates project ID, name, repository, portfolio, mode, profile, status, owner metadata, phase statuses, and last verified transfer. It does not grant access to other repositories or portfolios.

## Environment coordination

Use the same AEK project ID in native clones on Windows and Ubuntu. Discover each host from its own shell and keep runtime dependencies separate. See [registration and setup](environment-coordination.md).

## Managed skill extensions

Preview an exact provider-local installation with aek skills. Obtain approval for the preview digest and verify native discovery independently after installation. [Skill installation](skill-management.md#install-update-and-roll-back).

## Optional session memory

The local adapter needs only the installed AEK CLI and Git. It is disabled by default. Initialize separate native checkouts on Windows and Ubuntu, show the project policy with `aek memory status`, and approve only the desired capture scope. A portable import uses JSON reviewed in the receiving checkout. [Setup and privacy controls](session-memory.md#enable-and-capture).

## Optional scientific research tooling

Base AEK supports local scientific evidence with Python and Git on Windows and Ubuntu. Crossref lookup uses an explicit request preview. PDF processing and any PaperQA runtime remain separately reviewed tools in isolated environments. [Setup and compatibility](scientific-research.md#external-integrations-and-setup).

## Context retrieval

AEK ships native context routing, log selection and Git-scoped packages with the base CLI. Preview the additive canonical skill with `aek init --dry-run` in an existing project. Optional Context Mode and Repomix are independent runtime installations. Context7 access requires review and a process-local credential. [Setup and disabling optional integrations](context-optimization.md).
