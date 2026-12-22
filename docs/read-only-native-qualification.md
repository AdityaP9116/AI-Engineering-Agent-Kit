# Read-only transport qualification

Phase 3 has distinct evidence tiers:

1. **Synthetic automatic transport.** The product's fixed rehearsal launches a single packaged Python fixture through a fail-closed Linux namespace wrapper. It dispatches over private stdio only after a committed launch reservation can be read from a new Store connection and child-reported checks demonstrate the mounted fixture is readable and read-only, the disposable decoy is inaccessible, no host home is present, PID namespace is distinct, routes/uplinks are absent and external connect fails. Before sending the first command, the broker reads back the reservation a second time. Fixed child, bounded frame sizes, boot-bound elapsed time and no worker process API limit the test. The sole worker fixture runs no tools and starts no descendants.
2. **Real metadata only.** An opt-in operator diagnostic pins one installed Codex executable by SHA-256, uses its own private namespace, fresh disposable HOME/CODEX_HOME, no credentials and synthetic mounts, and sends `initialize` then `initialized`. A second invocation generates exact-build protocol schema. The shell/app/hook/plugin/agent feature flags used are configuration intents, not proof of an empty native tool inventory. The diagnostics never request account, thread, turn, tool or model activity.
3. **Actual native terminal/usage and whole process scope: unqualified.** Clean waiting on the direct sandbox supervisor does not prove all native descendants exited. The synthetic empty-scope status refers only to the fixed fixture/cooperative namespace case. If an eligible dedicated production cgroup or trustworthy equivalent, exact-build tool denial, and loopback-only synthetic provider transport are not positively proved, do not start a native turn or infer native usage. No fallback to user credentials, live egress, direct native tool calls or provider calls.

## CLI and wire

- `aek native-readonly profile` shows the single fixed synthetic read-only configuration and its digest. It does not contact a provider.
- A planned, frozen Phase 2 graph must first stage an ordinary launch intent. Use `aek native-readonly bind GRAPH NODE --data -` with `graph,node,attempt,worker,launch_id,profile_sha256,scope_sha256,controller,deadline_seconds,signature`; the receipt is bound to exact active ownership and accepts 1–120 physical elapsed seconds. The deadline is started in the controller, stored with a boot fingerprint, and survives application restarts without extension. It is not driven by fake scheduler ticks or external JSON timestamps.
- `aek native-readonly event GRAPH NODE --data -` uses the same ownership fields (without `deadline_seconds`), plus `kind,event_id,data,signature`. Proof is local fixture-only HMAC-SHA256 with a separately configured lowercase 32-byte fixture controller key. It covers the NUL-terminated domain prefix `aek:native-readonly-fixture:v1` and compact sorted ASCII JSON `[operation, unsigned_payload]`. It admits fixture controller claims only, not real identity. The raw signature, text, prompt, event bodies and provider credentials are not retained. Repeat exact event IDs are de-duplicated; conflicting reuse is rejected.
- Allowed event data: `unknown:{}, ack:{pid_sha256,thread_sha256}, turn:{thread_sha256,turn_sha256}, usage:{thread_sha256,turn_sha256,sequence,input,cached_input,output,reasoning,total}, terminal:{thread_sha256,turn_sha256,outcome,artifact,artifact_sha256}, stop:{pid_sha256,result,reason,direct_child_reaped,evidence_sha256}`. Stop result is `synthetic-empty` or `unverified`; scope status is separate from the direct-child flag. Stop can reconcile a pre-ack attempt with no known PID only through matching scope evidence, and no result is credited after deadline. Terminal events with successful outcome require a usage snapshot and the declared evidence slot. Actual passing evidence still requires separate scheduler verification.
- `aek native-readonly rehearse GRAPH NODE --scenario normal|cancel|deadline|pre-ack|parent-death` creates only the fixed synthetic process. The artifact ID is `fixture-output` and the expected hash is SHA-256 of UTF-8 `AEK synthetic read-only fixture`. The `parent-death` fixture waits until its broker vanishes; the verification harness kills only its newly created broker and observes direct-scope evidence without upgrading it to whole-scope proof.
- `aek native-readonly status GRAPH NODE [--attempt N]` reads a bounded, payload-free ledger; no changes on status. Directly invoking generic scheduler completion or stop is refused for an adapter-owned attempt.

## Verification examples

On eligible Linux, from the source root with dependencies ready:
```sh
AEK_SYNTHETIC_PROCESS_GATE=1 PYTHONPATH="$PWD/src" unshare -Urn python -m pytest -q tests/test_native_readonly.py
PYTHONPATH="$PWD/src" unshare -Urn python tests/fixtures/pinned_metadata_probe.py metadata
PYTHONPATH="$PWD/src" unshare -Urn python tests/fixtures/pinned_metadata_probe.py schema
```

The real probe fails with an absent or differently hashed runtime. It has no supported flag for a model turn, live account, user home, custom executable, arbitrary command or writable real repository.
