# Task utilization and local usage reports

Context receipts track bounded retrieval and expansion. Task utilization is an independent local record of explicitly associated operations. A native session reference is optional evidence supplied through a reviewed usage import.

## Context activity

To enable local task utilization, add this section to `.aek/project.toml` in the intended checkout.

```toml
[observability]
task_utilization = true
```

```sh
aek context retrieve "alignment invariant" --workflow review --receipt review-source --representation compact
aek context expand review-source ITEM_ID --radius 4
aek context report --workflow review
aek orchestration report --workflow review
```

Use a real task ID, receipt ID and expandable item ID from the checkout. Context retrieval with an explicit unfinished task is observed when the backend is attempted. Expansion of a tracked source item inherits its recorded task. Orientation-only reads, implicit task selection and historical inspection can remain observationally unassociated. Inspect a disabled project in the same way. Setting `task_utilization = false` stops new automatic recording.

The default render is full. Compact retains the same selected evidence, IDs, source, revision, fingerprint, freshness, trust, excerpt, source links and expansion. Relevance and per-item size diagnostics are available in the full render. Where compact omits the single duplicated provenance entry, its fields are already on the item and its location. Distinct provenance entries are retained. `representation.rendered` measures the compact selection. Receipt charges use the full selection to preserve the existing budget and access rules.

The report counts successful retrieval and expansion, eligible retrieval failures, backend outcomes, selected bytes, context estimates and repeated evidence deliveries within retention. An item suppressed by the same receipt contributes to the reuse counter. Across distinct receipts, repeated delivery is observable without assuming that a later agent still has the earlier evidence. The task report cannot observe direct source reads, arbitrary native tools, or host context.

## Usage receipts

Use `aek usage record KEY --data usage.json` with reviewed source metadata. This example uses invented values.

```json
{
  "source": "git:reviewed-usage.json",
  "provider": "openai",
  "input_tokens": 120,
  "cached_input_tokens": 40,
  "output_tokens": 20,
  "measurement": {
    "origin": "operator-attested",
    "aggregation": "session-final",
    "event": "fixture-final",
    "session": "fixture-session",
    "task": "review",
    "cached_input_subset": true
  }
}
```

`aek usage report --workflow review` includes normalized metadata for the named task. Legacy totals retain their checkout-wide meaning in `known_totals`. Explicit imports live under `observed_usage` and follow their declared origin. Use `session-snapshot` with a source-order sequence for cumulative snapshots, `turn-total` with a session and turn ID, or `delta` for a single distinct event. Records with unknown aggregation remain inspectable and are excluded from sums. Later cumulative totals supersede deltas or earlier snapshots within the session. Omitted metrics remain unknown. Uncached input is computed only for confirmed subset semantics. The context-window metric is reported on individual observations and is never added across events.

`aek usage record KEY --format codex-0.171.0 --data usage.json` accepts a single `thread/tokenUsage/updated` notification in a wrapper with `notification`, `sequence`, `source` and `provider`. A task and approved assignment may be supplied when known. The importer uses the cumulative `total` breakdown. It does not infer cache subset semantics, model or effort from the event. Treat the origin as reported by the supplied native event. Keep raw response and tool payloads outside AEK.

Exact event replays reuse existing records. Reimporting an existing record key or event with a different source reference produces a conflict and preserves the original record. Conflicting identity, source order or task attribution produces an error. Link a separate specialist session using its exact `assignment`, `task` and `parent_session` where documented. Use `coverage` to distinguish `self`, `includes-specialists` and `unknown`. Linked child usage is excluded when a cumulative parent already includes it or overlap cannot be resolved. Reviewed contribution is distinct from native usage and can be reported without an orchestration recommendation.

## Retention and recovery

Named context receipts continue to have a one-day inactivity window, 64 operations, 128 item entries, a project and checkout scope, and a shared token estimate budget. Optional log indexes keep their separate limits. Task utilization retains at most 512 observations across 90 days in the checkout. Expired data is excluded from reports and removed during the next recorded observation.

Task observations contain narrow counters, bounded references, timestamps and evidence identity hashes. Usage imports retain reviewed source, event and optional session identifiers in local state. They are bounded to 4,096 explicit records, with removal controlled by the operator. Neither record type retains source excerpts, query text, raw prompts, transcripts or credentials. There is no automatic Notion publication. Inspect and remove these optional records independently of historical workflow and receipt data.

```sh
aek context purge utilization
aek usage purge-observations
```

Back up private state using the existing project recovery procedure. Restoration is supported in the same checkout. A restored backup can include records purged since its creation, so apply the corresponding retention to older backup copies. Read-only reports do not change the store. An interrupted optional observation write rolls back its local changes and leaves a successful receipt intact when the surrounding transaction can still commit.

## Evidence coverage in orchestration reports

The task-scoped orchestration report includes a `native_evidence` section.
It counts recorded operator attestations, reviewed assignments, recorded
repository verification, and matching, incomplete, or mismatched imported
receipts separately. Receipt matching compares available attribution metadata;
it does not authenticate the identity of the worker. Repository verification
is not proof of native execution.

Reported task counters are `null` when no qualifying measurement is available;
a reported zero stays zero. Task counters may include eligible native reports
without an assignment match. Per-assignment counter coverage indicates which
fields are present on matching receipts; it is not itself an aggregated usage
total. Use the separately normalized usage report for time and token analysis
and retain its overlap and missingness qualifications.
