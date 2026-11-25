# AI Engineering Agent Kit

AEK gives Codex and Claude Code a shared engineering workflow, evidence-backed research records, capability-based model recommendations, and selective project memory. It runs locally with zero runtime dependencies. Notion and third-party plugins are opt-in.

## Quick start

Install from an unpacked source checkout with uv and Python 3.11 or newer. Python 3.12 is preferred for new setups.

```sh
cd AI-Engineering-Agent-Kit
uv tool install .
aek --root /path/to/project doctor
aek --root /path/to/project init --profile ai-kernels --dry-run
aek --root /path/to/project init --profile ai-kernels
aek --root /path/to/project validate
aek --root /path/to/project context brief --level 1
```

Supply an existing directory. `aek init`, `aek install`, and `aek new-project` use the same installer. It checks the checkout, generates project-local files, and reports conflicts before applying changes. Use [installation and recovery](docs/installation.md) for existing instructions and MCP configuration.

## What works

| Capability | Interface | Implementation |
|---|---|---|
| Central management | `aek config`, `aek projects`, `aek upgrade` | User defaults, checkout references, approved adapter updates and recovery |
| Engineering workflow | `aek workflow` | Transactional states, approval fingerprints, diagnostic retry gates, criterion-by-criterion verification, review, handoff |
| Project profiles | `aek profile list` | Five domain profiles and a general profile, with Codex and Claude adapters generated from one skill library |
| Routing and usage | `aek models`, `aek usage` | Capability routing, native handoff arguments, opt-in paid API requests, observed counters |
| Project memory | `aek context`, `aek knowledge`, `aek handoff` | Ranked evidence, freshness, deduplication, conflict hints, explicit cross-project retrieval |
| Codebase intelligence | `aek intelligence` | Scoped source search, optional Graphify relationships, Serena host navigation, and existing knowledge retrieval |
| Research | `aek research` | Linked phases, sources, hypotheses, experiments, measured and theoretical findings, cited synthesis |
| Notion | `aek notion` | Six linked V2 databases, approved sync, scoped queries, offline schema previews and official hosted MCP setup |
| OpenSpec and Superpowers | `aek openspec` and agent skills | Reuse an approved artifact fingerprint. Use installed OpenSpec for strict validation and Superpowers for execution practices |

By default, the workflow, routing and research runtime runs locally. Native hosts control model selection and agent permissions. Paid API requests and Notion writes require explicit setup and approval. Live integration behavior needs verification with authorized credentials.

## Execution modes

| Mode | Routing priority | Suggested specialists | Snapshot / focused target |
|---|---|---|---|
| Economy | Lightweight for routine and moderate work | 0 | 350 / 1,000 estimated tokens |
| Balanced (default) | Standard for moderate work, advanced when warranted | Up to 1 | 500 / 1,600 |
| Deep Research | Frontier recommendation for difficult research when available | Up to 2 | 600 / 2,000 |

The mode controls routing and retrieval targets. The engineering profile controls the installed skills and domain evidence requirements. Skill and delegation guidance runs under the host's permissions.

## Try the workflow

```sh
uv run --no-dev python examples/demo.py
uv run --no-dev aek eval run
```

The demo uses a temporary directory and a simulated kernel task. The default evaluation exercises six legacy behavior scenarios. Use `aek eval list` and `aek eval run --suite all --level 2` to explore the additional offline protocol and component evaluations.

## Configuration and guides

- [Installation, Windows and WSL setup, and conflict recovery](docs/installation.md)
- [Central configuration, project registration, and safe upgrades](docs/central-management.md)
- [Engineering workflow, OpenSpec, and research](docs/workflows.md)
- [Notion Knowledge System V2 setup, sync and recovery](docs/notion-v2.md)
- [Legacy Notion portfolios and OAuth setup](docs/notion.md)
- [Codebase intelligence and optional integrations](docs/codebase-intelligence.md)
- [Advanced model and specialist coordination](docs/advanced-orchestration.md)
- [Comprehensive evaluation suites, verification and comparisons](docs/comprehensive-evaluations.md)
- [Real-project pilot protocol and native evidence](docs/real-project-pilots.md)
- [Model routing, context budgets, and usage](docs/routing-context.md)
- [Architecture and implementation plan](docs/architecture.md)
- [Compatibility and upstream integrations](docs/compatibility.md)
- [Contribution and verification](docs/contributing.md)
- [Product audit, v1.0 scope and release roadmap](docs/release-v1.md)

MIT licensed. Upstream integrations are installed separately.

## Environment coordination

Use aek environments, aek delegate and aek workspace for verified host recommendations and isolated, manually approved assignments. [Setup and commands](docs/environment-coordination.md).

## Skill management

Use aek skills to search existing capabilities and review, evaluate, install or roll back explicitly approved skills. [Skill management guide](docs/skill-management.md).
