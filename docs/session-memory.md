# Session memory

AEK session memory is optional and scoped to one Git-backed project. Start with `aek memory status` and `aek memory doctor`. The native adapter uses the existing private AEK SQLite Store. It launches no worker and uses no model, embedding, or network service.

## Memory layers

| Layer | Authority | Examples |
|---|---|---|
| Working context | Current Codex or Claude Code session | Active task and visible host conversation |
| Episodic evidence | Optional AEK session memory | Reviewed observations, previous attempts, interruptions |
| Validated engineering knowledge | AEK knowledge, workflows, and handoffs | Accepted decisions, verified findings, experiment evidence |
| Durable project knowledge | Authorized Notion V2 portfolio | Project sources, experiments, decisions, tasks, and handoffs |

Git is authoritative for code and test artifacts. Historical evidence can be accurate for an earlier revision and inapplicable now. Search returns excerpts and IDs. Use `memory show` to check the provenance and referenced evidence.

## Enable and capture

Run from the Git worktree root after `aek init` and the first commit. Keep each Windows or Ubuntu checkout on its own native filesystem. Work in separate checkouts and transfer reviewed JSON between them.

All memory is off by default. Create a reviewed policy file such as `.aek/local/memory-policy.json`. This example enables capture for selected categories.

```json
{"enabled": true, "capture": true, "categories": ["implementation", "verification", "verification-failure", "handoff", "debugging"], "exclude_paths": ["research/private/**", "fixture-data"], "retain_days": 30, "max_records": 500, "max_bytes": 1000000}
```

```text
aek memory status
aek memory doctor
aek memory policy --data .aek/local/memory-policy.json
aek memory policy --data .aek/local/memory-policy.json --approve POLICY_DIGEST
aek memory start session-a --data .aek/local/memory-session.json
```

Use a registered, freshly observed Phase 3 environment if one is supplied in the session data. Use only a workflow that already exists. Omit `task` when recording a standalone session.

```json
{"provider": "codex", "objective": "Verify calibration kernel output", "task": "calibration-review"}
```

When capture is enabled and the session is active, successful AEK workflow transitions can record fixed implementation, verification, verification failure or handoff facts with a workflow pointer. Only allowlisted categories are captured. A capture failure returns a short diagnostic after the workflow transition has committed. Change the approved policy to `{"capture": false}` to continue manual intake only.

## Reviewed intake and retrieval

Prepare concise observations with safe references. A manual or MCP-assisted intake file uses this form. Optional fields include `observed_at` (UTC), `revision` (full Git commit), `branch`, `symbols`, `supersedes` (observation fingerprints), `confidence`, and `verification` (`unverified`, `operator-attested`, `contradicted`, or `rejected`). Use the relevant earlier revision when recording a past event. An omitted timestamp uses the session start so submitting the same input twice is idempotent.

```json
{
  "schema": 1,
  "reviewed_by": "Project owner",
  "session": "session-a",
  "observations": [
    {
      "category": "debugging",
      "summary": "Prior tolerance excluded the smallest input range.",
      "files": ["src/calibration.py"],
      "symbols": ["calibrate"],
      "evidence": ["aek:workflow/calibration-review"],
      "verification": "operator-attested",
      "confidence": "medium"
    }
  ]
}
```

```text
aek memory import --data .aek/local/memory-observations.json
aek memory import --data .aek/local/memory-observations.json --approve IMPORT_DIGEST
aek memory sessions
aek memory resume session-a --query "calibration"
aek memory context "tolerance" --budget 650
aek memory search "calibration" --file src/calibration.py --symbol calibrate --limit 4
aek memory search --task calibration-review --category verification-failure
aek memory show OBSERVATION_ID
```

The stored observation adds project and Git repository identity, session, provider, environment, workflow, source backend, revision, file and symbol pointers, timestamps, privacy classification, content fingerprint and supersession links. The policy sets retention. The digest detects content changes and groups repeated events. It provides content identity without signing a claim or establishing who originally produced it. A batch is atomic. Repeated events with new timestamps increase the occurrence count within the configured storage limits.

Search also accepts `--session`, `--revision`, and `--since` with a UTC timestamp. It marks stale Git revisions, changes to referenced working-tree files, rejected and contradicted observations, and superseded history. Keep using current source retrieval through native search, Graphify or Serena when a finding depends on current code. Use the usual Notion read boundary for authorized durable knowledge. `memory context` loads the snapshot and reviewed records first, then fits episodic references into the remaining Economy, Balanced or Deep Research budget. Operator-reported outcomes remain historical evidence.

For related projects, the source owner approves a policy with `"share_with": ["receiving-project-id"]`. The receiver passes a focused query and `--related PATH`. Export and import remain scoped to matching projects and repositories.

## Close or transfer a session

Summarize with the explicitly reviewed outcome `interrupted` or `completed`. A completed summary requires verification, and a linked workflow must reach its normal completed state. For an interrupted session, retain remaining work and the next action. Summaries can reference observation IDs and Git commits.

```text
aek memory summarize session-a --data .aek/local/memory-summary.json
aek memory export --session session-a --reviewed-by OWNER > .aek/local/reviewed-memory.json
aek memory import --data .aek/local/reviewed-memory.json
aek memory import --data .aek/local/reviewed-memory.json --approve IMPORT_DIGEST
```

On Windows, use PowerShell 7 or another UTF-8 redirection method. In the receiving checkout, initialize AEK with the same project ID and verify the same Git repository identity. Use a separately approved local policy. Inspect the imported records against the actual receiving revision before starting a fresh session. Imported sessions preserve their original host and are read-only. Existing AEK handoffs remain available when memory is off.

Export includes only retained timestamps from a repeated observation. The receiver applies its own retention cutoff. If an observation has no retained events, export a fresh selection. The observation ID stays the same when timestamps age out. If retention changes the selection between preview and approval, generate a fresh preview. Use an updated AEK CLI in the receiving checkout so it can read the supersession flag. If an observation supersedes another record, select both IDs with `--id` arguments, including any earlier dependencies. AEK stops if a dependency is expired, excluded, or missing. Select records with available dependencies in that case. Export never adds another observation's content to your selection automatically.

## Promote validated knowledge

Draft a promotion JSON object with `id`, `reviewed_by`, and `record`. The record uses AEK knowledge fields such as `kind`, `title`, `summary`, and `sources`. A finding also needs `basis` and `confidence`. Use a current clean tracked Git artifact in the form `git:FULL_COMMIT#path`, or an existing validated record in the form `aek:knowledge/ID`. The operator reviews the claim itself and its evidence. AEK checks the current revision, source existence, eligibility, duplicate summaries and occupied IDs.

```text
aek memory promote OBSERVATION_ID --data .aek/local/promotion.json
aek memory promote OBSERVATION_ID --data .aek/local/promotion.json --approve PROMOTION_DIGEST
```

The validated record cites the selected evidence and the episodic record ID. Only the existing Notion V2 preview, approval and synchronization steps can publish durable project records.

## Privacy, retention and revocation

Record only reviewed engineering facts and evidence pointers. Fields are bounded and checked before persistence. Explicit references to protected paths, configured exclusions, known credential patterns, and URLs with query strings are rejected. Keep prompts, transcripts, command output, credentials, personal information, medical or human-subject data, and proprietary datasets out of intake files. Project owners must review free-text content because pattern detection cannot classify it reliably.

The policy controls permitted categories, exclusion patterns, retention days, maximum records, and maximum logical bytes. Expired observations stay out of retrieval. Session age also bounds availability. Storage limits fail closed. Inspect the deletion preview before removing old material.

```text
aek memory delete --expired
aek memory delete --expired --approve DELETION_DIGEST
aek memory delete --id OBSERVATION_OR_SUMMARY_ID
aek memory delete --session session-a
```

Use the displayed digest with the same selection to apply deletion. Deleting an observation removes its dependent summaries in the active Store. If a deleted observation superseded a surviving one, direct deletion and retention cleanup preserve a boolean flag on the survivor. The flag keeps the survivor ineligible for promotion and travels with future exports. It retains no content or ID from the deleted successor and is removed with the surviving observation. Reimporting an older copy cannot clear the flag on an existing observation. Earlier exports cannot reflect later supersession decisions.

Deletion leaves reviewed knowledge, prior exports and backups under their own retention policies. Disabling memory revokes future retrieval and capture in that checkout and retains existing records for explicit deletion. To disable only the external adapter, approve `{"allow_claude_mem_import": false}`.

## Optional backends and host setup

| Host | AEK support | Claude-Mem v16.0.3 |
|---|---|---|
| Codex on Windows | Generated skill, local CLI and portable import fixture | Upstream Codex manifest and Windows hook wrappers reviewed. Native runtime unverified. |
| Codex on Ubuntu/WSL | Generated skill, local CLI and portable import fixture | Upstream Codex adapter and POSIX hooks reviewed. Native runtime unverified. |
| Claude Code on Windows | Generated skill and local CLI fixtures | Native upstream hooks and launcher documented. Native CLI and isolated authentication required for live checks. |
| Claude Code on Ubuntu/WSL | Generated skill and local CLI fixtures | Native upstream hooks and launcher documented. Linux-native CLI and isolated authentication required for live checks. |

For Claude-Mem, AEK supports transferring a reviewed subset of documented MCP observations from pinned v16.0.3. An independently approved host may use the upstream `search`, `timeline`, and `get_observations` tools progressively. Select the relevant records and rewrite the envelope as concise reviewed fields. Set `source` to `{"backend":"claude-mem","version":"16.0.3","id":"UPSTREAM_OBSERVATION_ID"}` and approve the policy field `allow_claude_mem_import` before importing. AEK validates this format and version. The host manages its own MCP runtime. AEK never starts the worker, installs hooks, reads native authentication directories, runs observer requests, or deletes upstream data. [Pinned upstream plugin](https://github.com/thedotmack/claude-mem/tree/4a04765b17c46d36d6ecdd91b41f1adffffa2a81)

Register a candidate in the Phase 4 skill registry with `aek skills register claude-mem --data .aek/local/claude-mem-candidate.json`. Provide `source_type: plugin`, name `claude-mem`, the pinned upstream repository and version, license, and documented provider and environment metadata. Use `skills verify` only after an authorized native observation. AEK's memory policy separately approves reviewed imports, and `memory doctor` reports matching registry candidates.

The upstream installer can add a launcher to user PATH and install runtime dependencies. The worker normally starts on demand and binds to loopback. Validate any future pilot in a disposable native profile with a separate data directory, no remote worker URL, autostart and hooks disabled for read-only checks, and an explicit resource boundary. General-purpose tool and transcript hooks stay disabled for AEK. Turn on observer processing only after separate approval. Claude and Codex subscription-backed observers depend on native authentication and consume separate observer usage. Hosted inference or embeddings may use API credentials and cost money. Track primary and specialist agent usage separately from observer, embedding, retrieval and summarization usage. AEK's native retrieval and summaries use no inference. [Pinned configuration](https://github.com/thedotmack/claude-mem/blob/4a04765b17c46d36d6ecdd91b41f1adffffa2a81/docs/public/configuration.mdx)

Basic Memory v1.0.0 is deferred. Its Markdown graph, local semantic embeddings and MCP search are useful for an editable knowledge corpus. Adding its index and sync lifecycle to AEK would overlap the existing local knowledge and handoff system, and no benefit on this episodic benchmark justifies adopting it. [Pinned Basic Memory](https://github.com/basicmachines-co/basic-memory/tree/c9bd187b83baba549d5cd16bacc180f8023d51c8)

For errors about Git identity, use the native worktree root with matching project registration. For expired, excluded, or mismatched evidence, inspect `memory status` and start a new session if needed. Recover from an unavailable optional backend through normal AEK context and a reviewed local import. See the [validation audit](audits/session-memory-validation.md).
