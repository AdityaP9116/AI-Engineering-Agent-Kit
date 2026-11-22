# Context optimization

Start from the active task and choose the narrowest evidence source. AEK uses the existing Economy, Balanced and Deep Research budgets. Balanced defaults to 1,600 estimated tokens for focused selection, with an orientation allowance of up to 500. Existing context and intelligence commands retain their behavior.

```console
aek context retrieve --level 0
aek context route tile_kernel --intent architecture
aek context retrieve tile_kernel --intent architecture --receipt kernel-review --level 1
aek context retrieve tile_kernel --intent symbol --receipt kernel-review --level 2
aek context expand kernel-review ITEM_ID --radius 8
```

| Intent | First route | How to verify |
|---|---|---|
| Current project | Snapshot, active workflow, approved plan and Git | Pass `--workflow` to choose a specific task. Orientation reports omitted fields when its allowance is full. |
| Exact source | Git-scoped native search | Add `--path` and expand the hash-checked lines. |
| Architecture | Current Graphify index | Check edges against original source. If the index is unavailable, the native route reports its limitation. |
| Symbol | Read-only Serena host action when available | Supply the host tool with `--host-tool` and review the response with `--serena-result`. AEK also returns native lexical evidence while waiting for the host. |
| Failure | Existing local log | Retrieve high-priority lines, confirm the exit status, then expand around an original line. |
| Documentation | Installed metadata and explicitly selected local docs | Compare installed, requested and resolved versions. Review a public Context7 request when needed. |
| History and handoff | Project knowledge and handoffs, with eligible episodic memory as a fallback | Use `--backend memory` to target historical observations. A Notion decision read requires `--backend notion --allow-notion` and the existing registration and credential checks. |
| Scientific question | Existing phase, reviewed records and exact corpus passages | Use `--phase`. Phase 6 evidence review excludes historical-only sources, passages and findings before applying the candidate limit. Inspect historical evidence with `aek research show`, `aek research search` or `aek research evidence`. |
| Source transfer | Explicit paths and a Git diff or source bundle | Use `context package --diff` with a justification and check the inventory. |

The selection layer returns one provenance block per item and merges corroborating lookups only when the canonical location, revision and fingerprint agree. A symbol name alone does not establish identity. Different text, different revisions, separate interpretations and primary evidence remain separate. Selection reports omitted items and the reasons. Use the existing backend-specific commands for exhaustive investigation of a particular source.

## Expansion and accounting

Levels 0 through 2 provide orientation, a source map and focused evidence. Level 3 reads surrounding lines with `context expand` or the existing research evidence command linked from a corpus result. Level 4 uses an explicit local package or the existing graph and scientific expansion commands.

Pass the same `--receipt` and use the same budget at each retrieval to share the cap. A receipt keeps compact evidence hashes, permitted local file pointers and counters for at most 24 hours of inactivity. It supports up to 128 items and 64 total retrieval and expansion operations. A completed call counts even if its result is empty or its token budget is exhausted. Route previews do not consume an operation. A concurrent retrieval can only reserve an external lookup or commit results against the receipt it originally read. One external lookup can reserve the receipt at a time and concurrent uses of that receipt fail until the lookup completes. A receipt allows at most one external lookup attempt. Expansion is capped at half of the initial allowance, with at most 1,200 reserved tokens per expansion. A map entry may subsequently reveal its focused excerpt. Previously displayed lines are omitted from later expansions. Source bytes, revision and path scope are checked before an expansion is returned.

`aek context report` shows selected bytes, token estimates and operation counts separately from existing provider usage records. The local estimate is based on serialized UTF-8 size. Host serialization, tool metadata and the actual model input window can differ. Provider-reported input and output usage comes from `aek usage record` when supplied. AEK has no native window or quota measurement for these commands.

## Existing logs and Context Mode

```console
aek context retrieve --artifact artifacts/build.log --exit-status 2 --limit 8 --receipt build-review --cache
aek context expand build-review ITEM_ID --radius 12
aek context report
aek context purge cache
```

Use a previously authorized artifact within the current project, up to 8 MB. The exit status supplied on the command line is operator-attested. Failure lines, expected and observed values, units, benchmark conditions and warnings have separate priority signals. The result identifies the original artifact, hash, line numbers and omitted lines. The opt-in cache stores line offsets and counts only. Scope, query, Git revision, source bytes and selector version determine reuse. AEK reopens the original to check the fingerprint. Cache entries age out after an hour and are capped at 32 entries. Purge cache or receipts when deleting sensitive artifacts or removing a project association. Existing artifact retention governs the original file.

Context Mode 2.2.1 documents `ctx_index` for an explicit file and `ctx_search` for local indexed results. The native fallback covers Phase 7 log retrieval. A future optional host comparison can use those two tools against a reviewed synthetic log in an isolated host configuration with all automatic hooks disabled. Node 24.15.0 or newer is required and Windows also needs Git Bash. Context Mode's execution tool runs code with host permissions. Keep native permission prompts and avoid its execution, URL, gateway and automatic capture paths for this workflow. Removal follows the host's plugin uninstall flow and any approved local index cleanup. [Pinned source and setup](https://github.com/mksglu/context-mode/blob/99c5f38b622c918a9a2abfe8a263a2737623e21b/README.md).

## Documentation and Context7

```console
aek context retrieve "Optional scientific" --library ai-engineering-agent-kit --path docs/installation.md --local-version 0.3.0
aek context retrieve "Timeout configuration" --library requests --version 2.32.5 --official-url https://requests.readthedocs.io/
aek context retrieve "Timeout configuration" --library requests --library-id /psf/requests --version 2.32.5 --official-url https://requests.readthedocs.io/ --request-id requests-timeout
```

The first example searches a local document. `--local-version` records the operator's description of the version. The second uses an official page for manual lookup. The third previews a single public Context7 request. After reviewing the exact public query, documented library identity and quota or billing plan, run the same command with `--approved-digest` and the returned digest. Supply `CONTEXT7_API_KEY` through the process environment. A request ID is one-use, including failed or ambiguous attempts. AEK never includes a local path, source content, project identity or full task description in the generated HTTP request. Review free text for confidential terms before approval.

Context7 JSON exposes version metadata when available and can return another release. AEK reports `exact` only when the response establishes the requested release or all retained results have matching versioned GitHub URLs. Check `version_match` and the actual installed version before relying on an example. AEK uses `fast=true`, which the API documents as bypassing model reranking, and does not query provider quota. External content and code examples are evidence. The API adapter does not follow redirects or execute returned text. Removing the key disables REST retrieval. Host MCP `resolve-library-id` and `query-docs` may be installed separately using the official Codex or Claude Code guides. Both stdio and hosted MCP ultimately query the hosted service. [Context7 installation](https://context7.com/docs/installation), [API contract](https://context7.com/docs/api-reference/context/get-documentation-context), [data handling](https://context7.com/docs/security/data-privacy).

## Selective source packages and Repomix

```console
aek context package src/aek/context_selection.py --why "Review ranking and evidence identity" --budget 6000
aek context package src/aek/context_cli.py --diff --why "Review the current CLI changes" --budget 6000
```

Provide explicit files or directories. Package includes file hashes, HEAD, Git state and either original UTF-8 text or the current staged and unstaged diff against HEAD for eligible files. Diff mode refuses untracked files. Use eligible parent directories selectively. Built-in exclusions, Git ignore rules, file-count and byte bounds, link checks, and local policy apply before packaging. Default limits are 12 files and 128 KB total, with at most 32 KB per file and the configured context budget. Output goes to standard output, with no archive, upload or remote clone.

Repomix 1.19.0 supports local globs, Git ignore rules, multiple output formats, Secretlint and optional Tree-sitter compression. If separately authorized for comparison, use Node 22 or newer and invoke its local packing interface on a staged disposable directory containing only the already approved files. Keep security scanning enabled and inspect the packed output. The Windows fixture showed that Repomix can change final newlines and retain synthetic credential-like text. AEK does not register its MCP server or invoke it. Remove the isolated installation and packed files using the host's managed cleanup. [Pinned Repomix guide](https://github.com/yamadashy/repomix/blob/20cc7837e9a72e646c7dbfeeb20dbf7b6f5ea12d/README.md).

## Troubleshooting

- Empty source results usually indicate a narrow query or an excluded path. Use the original path and inspect the intelligence scope.
- A stale receipt requires a new retrieval. A receipt belongs to one checkout, project configuration and budget.
- A failed external call releases its in-progress reservation and keeps the lookup charged to that receipt. If the process stops before cleanup, use a new receipt for independent work.
- A missing optional runtime still permits native source and log retrieval. Run `aek context doctor` in the operating system where you intend to work.
- Use `aek context purge receipts` or `aek context purge cache` to clear local retrieval metadata. This does not manage the external host's index or provider storage.
- See the [validation audit](audits/context-optimization-validation.md) for live, simulated and blocked checks.
