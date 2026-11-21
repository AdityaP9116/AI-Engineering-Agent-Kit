# Codebase intelligence

Use AEK intelligence to locate evidence before an engineering decision. Start with the local project snapshot, retrieve a small set of relevant files or records, and inspect original source before acting on a graph or symbol result.

```sh
aek context brief --level 1
aek intelligence status
aek intelligence query "kernel.cu"
aek intelligence query "invalid shape" --intent text --path src --limit 6
aek intelligence query --intent source --path src/kernel.cu --line 48 --limit 12
```

Run from an initialized Git worktree root. Native retrieval uses tracked and unignored files from Git with no external index. The CLI reports backend, worktree revision, source paths, line numbers and hashes where available, timestamp, freshness, evidence limitations, and truncation. The budget estimates the compact JSON evidence size. It does not represent a provider token count.

## Configuration and routing

Optional backends are disabled by default. Add this block to `.aek/project.toml` and enable only the integrations you use.

```toml
[intelligence]
graphify = true
serena = true
notion = false
include = ["src/**", "tests/**", "*.md"]
exclude = ["src/experiments/**"]
```

| Need | Preferred operation |
|---|---|
| File, exact text, or original source | Bounded native lookup |
| Definition, references, implementation, or symbol overview | Confirmed read operation in a Serena host, with lexical native fallback |
| Dependencies, architecture, impact, or a path between symbols | Fresh Graphify artifact, with lexical native fallback |
| Design rationale | Existing AEK knowledge first, then scoped Notion V2 if permitted |
| Current state | Existing AEK context snapshot |

Preview selection with `aek intelligence route`. Supply `--intent` for an explicit choice, or `--backend` to request a backend. Pass an exact name when looking up a symbol. `--prior BACKEND` skips an unsuccessful backend during automatic routing. An explicit `--backend` request can check it again. `--limit`, `--depth`, and `--budget` bound the requested evidence. Session initialization and execution remain single-agent by default. The current engineering mode supplies the default context budget.

Notion reads require `intelligence.notion = true`, a verified local portfolio registration, the REST credential, and `--allow-notion`. The CLI queries the existing V2 decision database. The hosted Notion MCP remains available to authorized agents through the existing registration. Intelligence commands create no Notion content.

## Graphify

Install Graphify separately. The verified executable contract is Graphify **0.9.114** from official commit `b582ad401aaef4378935ec6620e3b165ae8e03c1`. The upstream PyPI distribution is `graphifyy`. Upstream declares Python 3.11.5 through 3.14 and documents Windows and Unix-like installs. The checked source is Apache 2.0 with a notice for earlier MIT contributions. [Official repository and installation](https://github.com/Graphify-Labs/graphify) · [Checked source](https://github.com/Graphify-Labs/graphify/tree/b582ad401aaef4378935ec6620e3b165ae8e03c1)

```sh
uv tool install "graphifyy @ git+https://github.com/Graphify-Labs/graphify.git@b582ad401aaef4378935ec6620e3b165ae8e03c1"
aek intelligence index --dry-run
aek intelligence index
aek intelligence query tile_kernel --intent dependencies
aek intelligence query tile_kernel --intent impact --depth 4
aek intelligence query launch --intent architecture --limit 8
aek intelligence query run_pipeline --intent path --target tile_kernel
```

AEK invokes `graphify update . --no-cluster` in a new temporary directory outside the worktree. The staged directory contains only in-scope code. The adapter strips credential and agent environment variables, disables Graphify backend selection and query logging, and reads the resulting graph JSON. AEK traverses that artifact directly and retains its edge direction and extracted, inferred, or unknown confidence. For ambiguous labels, use a unique file or Graphify node ID. Dependency and impact traversal use recorded edge direction. An inferred edge or a missing edge requires source verification.

Version, branch, revision, platform, scope, and current file hashes determine freshness. Relevant dirty edits and additions or deletions invalidate the graph. `index` reuses a current graph. `refresh` explicitly rebuilds the approved scope because AEK's isolated staging does not reuse upstream's incremental manifest. A timed-out or failed build is reported, and an interrupted receipt expires after its recovery window. Published private artifacts remain under `.aek/local/`. Upstream graphs found in `graphify-out/graph.json` can be adopted explicitly with `index --import-graph graphify-out/graph.json` and used for exploration with `--allow-stale`. Imported graphs lack a verified source snapshot. Windows and Linux maintain separate index receipts.

The staging rules are Git ignores plus AEK's configured globs, source allowlist, file and corpus limits, and rejection of links, secrets and private or generated locations. AEK does not run Graphify hooks, semantic document extraction, cloud backends, hosted features, or automatic indexing. The optional upstream skill and MCP have separate setup paths. Agent retrieval uses AEK's generated skill and CLI.

## Serena

Install Serena separately with `uv tool install -p 3.13 serena-agent==2.1.0`. Upstream recommends uv, and also publishes source and other install paths. Serena's application is GPL-3.0-or-later and its SolidLSP component is MIT. AEK communicates across the CLI/MCP boundary. [Installation](https://oraios.github.io/serena/02-usage/010_installation.html) · [License](https://github.com/oraios/serena/blob/main/LICENSE)

```sh
aek intelligence serena-config --host codex
aek intelligence serena-config --host claude --write-context
aek intelligence route tile_kernel --intent definition --path src/kernel.cu --host-tool find_symbol
aek intelligence query tile_kernel --intent definition --serena-result .aek/local/symbol-response.json
```

The first command previews a host entry and its custom context. `--write-context` creates or verifies only that project-private context. Review and merge the returned entry into the host configuration for a trusted project. The generated launch uses the local stdio transport, a single explicit project, the LSP backend, and the per-tool interface with a fixed allowlist of symbolic reads. The generated entry directs Serena's state to the private AEK directory. Tool availability and path exclusions remain part of the host's trust and language-server setup. Verify the active project and advertised tools before using the contract. AEK never registers or starts a Serena server from these commands.

Use `--host-tool` only after the host confirms the named operation and the relevant language server. The CLI emits the operation and bounded arguments, then the agent invokes it through the host. Save the MCP JSON response for optional normalization. The normalizer keeps scoped symbol locations and omits raw snippets or instructions. Native host policy, process isolation, and Serena's project exclusions govern what the LSP may inspect. AEK's globs scope AEK retrieval and result normalization. They are not an LSP sandbox.

| Language | Status |
|---|---|
| Python | Advertised symbol contract when the Python server is working |
| C/C++ and CUDA | Configured clangd/ccls project and correct compilation database required. CUDA uses the C++ route and has no dedicated verification here. |
| Rust | Requires a working rust-analyzer and project metadata |
| MATLAB | Requires the upstream MATLAB language tooling and licensed installation. AEK does not disambiguate Objective-C `.m` files. |
| SystemVerilog and Verilog | Requires upstream Verible configuration. Plain Verilog coverage varies. |
| JavaScript and TypeScript | Requires a working TypeScript backend with relevant project configuration |

Unavailable tools, unrecognized extensions, malformed responses and unresolved symbols fall back to native matches. A lexical match is evidence of text occurrence. It does not establish callers or implementation identity. [Serena features and limitations](https://oraios.github.io/serena/01-about/025_features.html) · [Host configuration](https://oraios.github.io/serena/02-usage/030_clients.html) · [Language requirements](https://oraios.github.io/serena/01-about/020_programming-languages.html)

## Troubleshooting

- Run `aek intelligence doctor` from the initialized Git worktree root. Use `route` to see the chosen backend and the reason.
- When Graphify reports an incompatible version, install the pinned version on the host's PATH. If an index is stale, review the active branch and configured globs, then run `aek intelligence refresh`. Set the operating system's temporary directory to a location outside the project if staging is rejected.
- When Serena fails to advertise a tool, confirm the host's trusted project root and use the upstream setup instructions for its language server. Remove the `--host-tool` argument to use native search while diagnosing the issue.
- When Notion is unavailable, check the local portfolio registration and the REST credential in the current shell. Explicitly authorize the scoped read with `--allow-notion`.

## Installation, verification, and benchmarks

`aek init --dry-run` previews generated Codex and Claude skills. Known older generated skills can remain installed while the new capability is added. Compare any customized skill with `aek init --show-file PATH` before changing it. Keep custom MCP configuration under the host's control. Repeat the setup in the operating system that runs the host.

```sh
uv run --locked --extra dev pytest
uv run --locked python examples/codebase_intelligence_benchmark.py
uv run --locked python examples/codebase_intelligence_benchmark.py --live
```

Set `AEK_LIVE_GRAPHIFY=1` or `AEK_LIVE_SERENA=1` to opt into the corresponding tests in `tests/test_intelligence_live.py`. The live benchmark and tests use temporary synthetic repositories. Serena may require its language server to be installed by upstream tooling. No model credentials are used.

The benchmark repeats six fixed questions across native, native plus Serena, native plus Graphify, and unified retrieval. It reports fixture coverage and extra paths, end-to-end latency, top-level queries and calls, serialized evidence size, and estimated context. Tool setup and cold versus warm graph times are recorded separately. Provider usage is unavailable. See the [validation audit](audits/codebase-intelligence-validation.md) for the recorded run.
