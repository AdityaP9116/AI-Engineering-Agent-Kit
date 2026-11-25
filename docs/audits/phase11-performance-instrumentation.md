# Phase 11.4 offline performance instrumentation

PR #17 passed review and merged as `a823f9c`. This work measures or replays timing and usage outside the native host. It leaves all four treatments, independent grading and trial acceptance controls in place.

## External dependency

Authenticated trials remain blocked by the protected-path lifecycle defect in Codex 0.171.0. All four Phase 11.3 fixtures retained six paths under the synthetic Git administrative root after abrupt termination. In all three arms with a recorded replay, the paths persisted. Released 0.172.0 source at `3d86e43b075adeba2193ec5c22ac92f55afd82e6` and the rechecked main snapshot `bede3b5df8dfcdfa4ff74c8d762f1fb72ccaff9e` use the same mount construction and relevant cleanup logic. Native remediation is tracked upstream. [Issue 31599](https://github.com/openai/codex/issues/31599) · [Latest reviewed stable source](https://github.com/openai/codex/blob/3d86e43b075adeba2193ec5c22ac92f55afd82e6/codex-rs/linux-sandbox/src/bwrap.rs) · [Phase 11.3 case matrix](phase11-hard-kill-qualification.md)

Review and pin a native build before rerunning the same four model-free profiles. Verify ordinary and scoped Git writes, protected paths and sockets, scratch isolation, normal and interrupted stops, overlapping activity and legitimate metadata. Verify the original protected fingerprint after independently observed process teardown and before any subsequent launch. Record any later recovery separately. The existing scope, independent grader and exact trial authorization continue to govern readiness.

## Measurement contract

Run the same offline replay on either supported OS. It emits structured JSON and a SHA-256 of the exact input bytes.

~~~sh
uv run --locked python -m aek.eval_pilot_timing examples/phase11-timing-sample.json
~~~

- `evidence` records whether the input is a synthetic fixture or an operator observation. Receipt replay verifies shape, bounds and arithmetic. It establishes neither the authenticity nor the completeness of an operator's observations.
- Phases are startup, agent turn, teardown, worktree inspection, grading and result verification. Record start and end with the same monotonic clock within each phase. Individual phases can run on separate hosts or clock epochs. Record absent phases as missing and started but incomplete phases with a null end. The library's `record_interval` supplies the local monotonic timestamps. Capture transport send/acknowledgement or stream boundaries from a common local observer and use the closed interval they establish.
- Spans cover planning, implementation, context retrieval, transport, tools, subprocesses, builds and tests. Use `measured` when both category and boundary were observed. Use `estimated` for inferred planning or implementation boundaries. Keep individual summed intervals and the union, so overlapping tools or builds do not inflate elapsed time. The phase residual excludes the union of measured closed spans. The residual can contain unobserved or ongoing work, including transport or reasoning. Span counts count supplied observations. For command accounting, emit a single observation per command attempt and distinguish compound tool windows from their child calls.
- Supply one final cumulative provider usage snapshot per measured turn. Cached input is included in input. Uncached input is input minus cache when both are available. Reasoning output is included in output. The reported total is retained as supplied. Repeated cumulative notifications are retained in original evidence and enter the metric snapshot once.
- Retry frequency uses observed application retries divided by observed application attempts. Native notices and relay reconnects are separate counters. A partial log can retain notices with an unavailable denominator. Report resource counters from a named dedicated cgroup or isolated process, with scope, provenance and observation interval kept in the receipt custody notes. Capture scoped cumulative CPU and I/O with the appropriate baseline and peak memory and scratch over the same retained execution scope when available. CPU and peak memory from different hosts or scopes cannot be pooled.
- Retrieval rows need a redacted SHA-256 identity covering the source, content revision, operation and workspace/permission policy. Use half-open line ranges for excerpts and null endpoints for whole operations. Exact repeats and partial overlaps measure repeated evidence coverage. Start a different identity after a permission, configuration or content change. Repeat counts alone cannot distinguish needless retrieval from an intentional independent check.
- Null means unavailable. An empty spans list means the recorder supplied zero spans. Neither form supplies proof that no work occurred. The input is restricted to schema-defined observations. Keep prompts, command payloads, account details and private grader data in the separate approved evidence store.

### Independent offline verification

1. Freeze the public starter, task, exact scope and private grader manifest. Verify the manifest outside the candidate's environment and retain its original commitment.
2. Collect native monotonic timings locally. Confirm teardown and run the existing stopped-worktree inspection before any cleanup or new agent launch. Preserve the failed inspection if present.
3. Reconstruct the exact candidate and static scope in the isolated reviewer checkout. Run the unchanged independent grade with pinned dependencies and the original public, hidden and controlled-fault checks. Capture reviewer-local timing from grader start to receipt completion. Label reused, previously sealed reference controls separately from candidate-specific checks.
4. Keep grading, worktree inspection and independent result verification as separate observations. Rehash the original records, replay the redacted timing receipt and compare its digest and derived values with the expected fixture. Keep receipt provenance, failures and missing observations with the record. Timing replay has no path to accept or override a candidate. [Pilot review commands](../real-project-pilots.md#grade-and-import)

## Validation results

The deterministic example has a 900 ms agent-turn window. Two observed tool spans sum to 250 ms and cover 230 ms in union. Measured spans across categories leave 210 ms unattributed. Estimated planning does not consume that residual. Two source reads overlap prior coverage, including an exact reread. They contribute 60 repeated line units of 120 requested. One retry over four observed application attempts gives 25%. Two notices and one reconnect remain separate. Usage reports 800 input, 600 cached input and 200 uncached input. The independent grading interval spans a different clock domain and remains separate.

A separate regression uses a real local subprocess with an inert echo payload. It verifies monotonic transport timing over an actual pipe and records only the controller process's CPU use. Provider access, child CPU and controller peak memory are outside that observation.

### Historical comparison

Reverified the 12 startup-correction and 94 study evidence files, then checked the four-arm comparison against the published trace ledger. The original failed D worktree survived, alongside its 17/17 isolated grade. The pre-turn blocked D attempt remains a separate record.

| Observation | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| Native turn (s) | 379.234 | 244.516 | 285.452 | 437.488 |
| Native tool items | 24 | 19 | 21 | 53 |
| Native retry notices | 5 | 0 | 0 | 0 |
| Uncached input tokens | 32,945 | 63,786 | 62,442 | 63,376 |
| Time outside observed tool windows (s) | 164.380 | 74.751 | 79.472 | 112.600 |
| Final original worktree | Pass | Pass | Pass | Fail |

The retained streams lack comparable, directly attributed planning, implementation and transport spans. B's transport excerpt starts after its measured turn. The retained C resource sample, 95.285 s after submission, records approximately 20.437 cumulative cgroup CPU seconds and 464,998,400 bytes of peak memory at that point. It is a partial scope sample. Comparable full-run resources across arms and exact retry denominators are unavailable. [Four-arm audit](phase11-four-arm-audit.md) · [Trace ledger](phase11-native-trace-ledger.md)
