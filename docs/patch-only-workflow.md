# Patch-only workflow (offline, experimental)

A workflow that includes implementation can pass `--data contract.json` to
`aek workflow start` instead of selecting writable `files`. The JSON envelope is:

```json
{"contract":{"patch_only":{"attempt":"trial-b","output_files":["src/file.py"]}}}
```

The originating committed worktree and its base are both pinned. A clean copy
with identical bytes and HEAD is not the originating worktree. The contract gives no worker access and AEK neither applies nor
executes the diff. Only bounded, in-place text edits to exact existing regular
non-executable output files are supported.

A trusted controller checks and replays the exact diff against the pinned base
in a separate disposable checkout. The replay checkout is not the origin; copy
the origin receipt fields from the trusted task binding, not from the replay
checkout. A grader and separate human reviewer attest
that the tests passed and the same diff was reviewed. Store each evidence
artifact outside the worker. AEK verifies the controller's attestation, not
the execution of the external grader or the claimed person's identity.

Compute receipt fields with `aek.patch_handoff.context(task, patch)`, add
`grader`, `grade_sha256`, `reviewer`, `review_sha256`, and
`replay_passed: true`. The controller signs the canonical JSON
(sorted keys, compact separators, ASCII escaping), with HMAC-SHA256 over
the prefix `aek:patch-receipt:v1` plus a NUL and the encoded JSON. Set
`AEK_PATCH_CONTROLLER_KEY` only in the trusted local controller environment to
the 32-byte key encoded as 64 lowercase hex characters. Never send that key to
workers or store it in task logs.

Submit the patch as `patch`, the signed payload as `patch_receipt` and its tag as
`patch_signature`. Report the signed grade digest for each verification criterion,
and the signed reviewer identifier and review digest for review acceptance. A
downstream verification reviewer requesting changes blocks the old task; start a
fresh task and produce newly bound replay and review evidence. Resume reports
the pinned base and exact outputs and refuses to recommend continuing from a
dirty, moved, or inaccessible worktree.

This is not live orchestration, a model comparison, or opening a writable lane.
