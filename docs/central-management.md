# Central management

Install the AEK executable once per native environment. Manage preferences and checkout references separately from project files, private databases and host authorization.

## Install or replace the executable

Download the wheel from the [v1.0.1 release](https://github.com/AdityaP9116/AI-Engineering-Agent-Kit/releases/tag/v1.0.1) and install it offline.

```console
uv tool install --offline --python 3.12 --force /path/to/ai_engineering_agent_kit-1.0.1-py3-none-any.whl
aek --version
```

The command replaces the OS-local executable using the exact supplied wheel. Verify the wheel hash and executable version first. Then run the project upgrade preview separately in each initialized checkout. [Install and confirm PATH](installation.md)

## Configuration ownership

| Owner | Data |
| --- | --- |
| OS-local AEK home | Nonsecret defaults, project registry and recorded host observations. |
| Git checkout | `.aek/project.toml` and user policy. Managed skills and adapter ownership are reviewed through `aek upgrade inventory`. |
| Private project state | `.aek/local/` contains project records, journals and integration references. Keep private backups. |
| Native host or approved environment | Runtime permissions, plugin configuration, authentication, tokens and remote access. Manage credentials separately from Git and preferences. |

Installing or replacing the executable leaves existing adapters until you approve a project upgrade. Provider runtimes, third-party skills and remote authorizations continue through their respective workflows.

## Set user defaults

From a project, `aek config explain --compare-user-defaults` shows effective runtime settings and central defaults masked by an explicit project setting or CLI override. Review actual task preferences separately using `aek workflow context TASK`. User defaults apply when initializing new projects, so changing them does not rewrite saved project settings.

Windows uses `%LOCALAPPDATA%\AEK`. Linux and WSL use `$XDG_STATE_HOME/aek`, with `~/.local/state/aek` as the fallback. The directory contains `config.toml` and, after the first approved write, `registry.sqlite3`. `AEK_HOME` can select an absolute local directory outside Git checkouts and AEK projects. Linked and reparse-point components are refused. WSL requires native Linux storage for the management home and its registered projects.

```console
aek config show
aek config set --profile ai-kernels --provider codex --mode balanced --focused 1200
aek config set --profile ai-kernels --provider codex --mode balanced --focused 1200 --approve DIGEST
aek config export
aek config set --from reviewed-defaults.json
```

Use the digest printed by the preview with the same command. `--clear` removes a preference on approval. Portable JSON and TOML contain only schema 1 preferences. Portable files exclude permissions, paths and credentials. Use separate homes on native Windows and WSL. A copied registry is refused when its home or environment identity differs.

Explicit flags win during initialization. Existing schema 1 projects keep their stored settings. New projects can copy user preferences where flags are absent. Unset values come from the built-in defaults, including the selected mode's context budgets. Profiles select existing canonical skills. `aek config explain` reports the value and origin. Security settings and provider credentials remain separately scoped.

## Initialize or register

Run these commands in the intended checkout.

```console
aek init --dry-run --profile ml-research --provider claude
aek init --profile ml-research --provider claude --approve-init DIGEST
aek init --no-central
aek init --register --dry-run
aek init --register --approve-init COMBINED_DIGEST
aek projects register /absolute/path/to/project --as engineering
aek projects register /absolute/path/to/project --as engineering --approve DIGEST
aek projects status engineering --inspect
```

Existing flags and the project-only `aek init` workflow remain supported. Initialization only adds missing outputs and stops for conflicting files. The one file it adds to is `.claude/settings.json`, for the [approval rule](checks.md#ask-before-an-agent-approves-a-test). A combined init and registration previews both operations. If central registration cannot complete after files were created, preview `projects register` independently. `--no-central` selects built-in defaults and skips the user home.

Registration records a project ID, checkout path and Git repository identity when available. Multiple verified checkouts of the same project can use distinct registry keys. Repository and project identity conflicts are rejected. `projects list` and `projects status` show stored observations. Use `--inspect` for one checkout's current state. `projects refresh`, `projects unavailable`, `projects move` and `projects unregister` use the same preview and approval flow. Move requires a matching repository identity and an unavailable previous path. Unregistration removes the registry reference while retaining the checkout and its local state.

Use the combined preview for a new project. Register separately if the checkout is already initialized. `aek registry --help` describes the compatibility commands for an explicitly named portfolio-transfer directory.

## Capability configurations

Use `aek projects status PROJECT --tasks` to see up to 12 recent task summaries from a verified registered checkout, with unfinished tasks first. The view shows checkout identity, recorded capabilities, dependencies, approval pointers, verification disposition, artifact references, and handoff IDs. This replaces separate registry, task list and integration-readiness calls for routine orientation. Use `aek workflow context TASK --resume` for exact scope, freshness and plan applicability. If the path is missing or its identity differs, review the checkout and use the existing approved move or refresh.

Core, Full and Custom describe how a checkout is configured. They use the existing project TOML, approved local records and native host settings. No new preset key or activation command is needed.

- **Core** starts with the [credential-free install](installation.md#start-a-local-git-project). Leave optional intelligence providers disabled and use native Git retrieval, local knowledge and memory, local workflows and the bundled adapters. Use `--no-notion-mcp` on initialization.
- **Full** opts into relevant integrations individually after reviewing prerequisites and authorization. Configure native plugins in the host. Use the existing intelligence, Notion and memory settings. Selecting Full never installs or launches everything.
- **Custom** chooses a subset with the same controls. For example, add or edit the existing `[intelligence]` section in `.aek/project.toml` to select Graphify while retaining native fallback.

~~~toml
[intelligence]
graphify = true
serena = false
notion = false
~~~

Use Node and OpenSpec 2.x for native spec validation and a separately installed host plugin for Superpowers, which is not part of Full and is used only when a task names it. Graphify needs a reviewed executable and scoped current index. Serena needs the native host configuration and language server. For Notion, `[project].notion_mcp` describes the desired native adapter. Host OAuth differs from a verified REST portfolio and explicit read or write approval. `[intelligence].notion` allows the repository retrieval path to consider Notion under its separate scoped-read approval. The local memory CLI works offline and Claude-Mem uses a separately reviewed import path. Specialist recommendations and delegation keep their existing manual approval flow. [Integration readiness and fallbacks](compatibility.md#capability-readiness-and-fallbacks)

The engineering profile selects bundled domain guidance. The runtime mode controls routing and context budget. Both differ from capability configuration, workflow choice and execution depth. [Canonical release specification](release-v1.md#product-configuration-and-workflow-model)

## Inventory, upgrade and rollback

```console
aek upgrade inventory
aek upgrade --dry-run
aek upgrade --approve UPGRADE_DIGEST
aek upgrade history
aek upgrade rollback UPGRADE_ID
aek upgrade rollback UPGRADE_ID --approve ROLLBACK_DIGEST
```

The inventory shows recorded and observed hashes, expected template hashes, provider, ownership and the last managed operation. New installations record only files AEK created. Legacy files are eligible for adoption on approval when their content exactly matches canonical bytes after line-ending normalization. Bounded replacement of a known older canonical skill also requires an approved preview. Uncertain ownership, modified adapters, external skill receipts, and obsolete files are preserved. Missing safe files can still be added. This applies to custom instructions, research profile edits, third-party skills and unrelated MCP entries.

The 0.4.1-to-1.0.0 upgrade can update the bundled engineering workflow skill for Codex and Claude. From 1.0.0rc1, a project with current adapters can replace only the executable. Inspect the preview in each checkout and stop if there are no changes.

An approved upgrade stores scoped before and after hashes and bounded backup bytes in the project-local journal. Publication is atomic per file. A partial operation remains pending. Repeat the same approved command to resume, after inspecting `upgrade history` if needed. A path that matches neither reviewed state requires manual review before retry. For an interrupted first initialization, obtain a fresh init preview for the remaining missing files.

Rollback applies to the latest completed upgrade and verifies its recorded outputs. A changed output blocks rollback. A removed output must belong to the approved operation. AEK retains the twelve latest completed framework operations and their backups. It leaves unrelated project records intact. AEK serializes its own framework commands with SQLite. An external editor can still race between the final hash check and a filesystem operation.

## Backup and restore

Before replacing the executable or applying an adapter upgrade, stop processes that use the checkout's AEK store. Make a private copy of the complete `.aek/local/` directory, project TOML and the managed file generation named in your inventory. Archive the OS-local user home separately if registration and user defaults also need recovery. Keep credentials and live host state outside these copies.

Prefer resuming a pending operation with the original approval. To undo a completed operation, first use the reviewed project rollback. For a private-state restore, use the same checkout identity and the configuration and managed files that match the backup. Stop every writer, move the current private directory aside, and copy the complete saved directory into place. Keep both copies while verifying `aek validate`, `aek projects status KEY --inspect` and a known workflow or handoff. Restoring an older store also restores its older journal and discards later records from the active copy. Do not mix individual database and journal files from different backup times.

## Compatibility and diagnostics

```console
aek doctor --global
aek doctor --global --inspect
aek integrations
aek integrations --project --environment HOST_ID
```

The global summary reads stored registration observations. The inspection option also reads the selected checkout. The integration catalog shows reviewed contracts separately from recorded tool availability and its freshness. Use the existing environment verification and skill lifecycle commands to establish current host availability, exact installed bytes and native discovery. A catalog entry or generated adapter does not grant access or launch a tool.

Orchestration uses each project's providers, model declarations, observed environments and context budget. Recommendations and outcome data remain in the project Store. [Advanced orchestration](advanced-orchestration.md).

Project configuration remains schema 1. The management home and per-project inventory each have their own schema 1. New management records are additive. Unknown versions require a compatible executable. Earlier executables ignore these additive records. Complete a pending framework operation before using an earlier executable for project management.

Use `uv tool uninstall ai-engineering-agent-kit` to remove the executable. Review the managed inventory before removing project files. Manage user-home data separately, and preserve private project-state backups before any manual cleanup.
