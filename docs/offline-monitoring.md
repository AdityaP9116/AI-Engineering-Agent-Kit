# Offline orchestration monitoring

The read-only report is an internal offline evidence projection, not a production dashboard or a connector. It does not start work, mutate Store records, load plugins, access provider accounts, qualify native tool execution, or calculate billing.

```sh
aek monitor report
aek monitor report --graph GRAPH > report.json
aek monitor report --workflow TASK > report.json
```

The top-level and per-attempt views distinguish unknown, intentionally unavailable, historical, stale, held, verified, and blocked. A graph can retain historical verification after its parent naturally advances; this is not a current plan-corruption finding. Unknown ownership and committed launch intents continue to hold the slot. A new retry does not inherit earlier attempt counters, extension stages or tool results. Per-attempt scope evidence is labeled synthetic; direct child reaping is not verified whole-native teardown.

Imported cumulative usage is workflow-only; it is never assigned to an exact worker without an exact binding, or summed into synthetic fixture usage. Standalone self-scoped session streams remain separate by origin and report only the last internally valid sample, after duplicate/conflicting and regressions checks. Missing metrics stay null even when older samples had a value. Explicit zero is displayed as zero. “Reported” represents imported provenance, not AEK-authenticated provider traffic. Cached input remains separately reported; uncached input is derived only when a subset relation was explicitly recorded. No billing is inferred.

Superpowers remains required by the scoped software implementation standard, with its explicit native or degraded lane. Selection and discoverability do not show that an extension was loaded or invoked. This report does not modify that existing policy. The optional internal `monitor-extension-proof` SQLite kind is only a projection contract for the deterministic test fixture or trusted offline reader's supplied attestations; there is no public import/write command. A row is bound to `graph,node,attempt,launch_id,approval_digest` and names an `extension`, one `stage` (`selected, loaded, invoked, verified`), `tier` (`synthetic-attested, operator-attested`), and separate `evidence_sha256, review_sha256`. No current fixture claim becomes genuine independent native verification, and an unsubstantiated or conflicting stage remains labeled. No URLs, host paths, raw prompts, tool contents, account identifiers or arbitrary source labels are used in the view.

## Static dashboard view and smoke checks

The existing verification dashboard build stages `monitor.html` alongside its normal React queue; queue behavior and API are untouched. The new page is a separate, dependency-free JavaScript view using the same static assets and styles. Open it from a local static build and pick a JSON report. The selected file never leaves the page or enters browser storage. The parser validates the whole report against an explicit field and enum allowlist, fails without displaying malicious-looking markup or extra fields, and the content security policy disables external requests. For a monitor-only static build:

```sh
node examples/verification-dashboard/web/build-monitor.mjs ./monitor-dist
node --test examples/verification-dashboard/browser/monitor-module.test.mjs
```

The real browser test uses the existing Playwright package and stages only local assets. With installed Chromium, run `node --test examples/verification-dashboard/browser/monitor.test.mjs`. The current cloud has Playwright and a Chromium wrapper, but the underlying browser binary is absent; startup is blocked and no browser test pass or React dependency build is claimed. The Node module test uses the exact staged source with a deterministic DOM contract and rejects unexpected fetches/HTML. It is not a browser-engine test.
