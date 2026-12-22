# Deterministic offline scheduler

This experimental lane exercises state transitions with a fake adapter. It does not dispatch a process or model, run a patch, give a worker repository access, or authenticate a human/broker identity. The fake controller and checker attest to explicit fixture facts. Production integrations must supply their own transport, process containment, and provenance.

Run the local fixture from a source install with `PYTHONPATH="$PWD/src" python tests/fixtures/scheduler_cli_smoke.py`. Each fixture CLI invocation uses a fresh process. The fixture creates and removes its own temporary Git repository. All real project interaction from `scheduler` is read-only other than the project Store transaction.

## CLI

- `aek scheduler preview GRAPH --workflow TASK --data graph.json` reads an existing read-only modular workflow at EXECUTE and emits a review fingerprint. Git must be clean and observable, and any linked OpenSpec approval must match.
- `aek scheduler freeze GRAPH --workflow TASK --data reviewed.json` takes that same definition with `review:{reviewer,approval_digest,evidence_sha256}`. The approval digest must match exactly. Nodes are defined by `id,worker,role,required,depends_on,artifact,expected_sha256,timeout,retries`. Artifact is an ID, never a path. The role is `lead` or `specialist`. One required lead and up to two simultaneous specialists are allowed; the same worker cannot occupy concurrent slots. The graph can contain up to 12 nodes.
- `aek scheduler launch GRAPH` stages due work transactionally; newly staged intent contains `node,attempt,launch_id,worker,state,deadline`. The launch ID is a deterministic, nonsecret correlation ID. Calling launch again while ownership remains unsettled does not duplicate the reservation.
- `aek scheduler receipt GRAPH NODE --data -` takes `event_id,attempt,worker,launch_id,outcome,evidence_sha256`. The fake controller outcomes are `accepted` (running), `unknown` (still reserves capacity), and `stopped` (definitive failure). A restart can accept a formerly unknown intent before its logical deadline; after deadline, require confirmed stop. An exact repeated event ID is de-duplicated; reuse for changed evidence is refused.
- `aek scheduler complete GRAPH NODE --data -` takes the same four ownership/event fields plus `artifact,artifact_sha256`. Returning a declared artifact yields `returned`, not verified success.
- `aek scheduler verify GRAPH NODE --data -` takes the four fields plus `verifier,result,artifact_sha256,evidence_sha256`. The fake independent checker cannot be an assigned worker and its proof digest must be distinct. A pass must match the frozen expected artifact digest.
- `aek scheduler tick GRAPH --data -` takes absolute integer `from,to` watermarks (step 1 to 1,000). Clock ticks are simulated, not system time. Exact latest replay and older already-passed ticks are no-ops; stale requests trying to move the current clock are refused. The clock retains only the latest pair and actual deadline ownership transitions, not idle ticks. Deadline expiry marks in-flight activity unknown; it never creates a replacement. A second distinct unknown receipt for an already unknown attempt is refused; submit definitive reconciliation evidence.
- `aek scheduler retry GRAPH NODE --data -` takes the four fields only. Only a definitive failed attempt within approved retry limits can return to pending. Existing siblings and attempts remain unchanged.
- `aek scheduler status GRAPH` gives a graph-local ledger with keyed nodes, current source/plan binding state, attempts and audit events. `aek scheduler finish GRAPH` creates a digest after independent required verification and no unresolved activity. It preserves optional failures and marks unstarted optional work skipped. The parent task stays at EXECUTE and may proceed through normal submit, verify, review and record. A scheduler gate applies only to the module that opted in.

## Acceptance matrix

| Boundary | Expected | Evidence |
| --- | --- | --- |
| Graph ethics/scope | DAG + graph review; no permissions, real hosts or paths | negative graph fixture |
| Pin drift | copied checkout, dirty source, plan event, or changed approved OpenSpec stop the graph without mutating it | CLI drift tests |
| Durable intent | two fresh launch processes contend; only one reserves the eligible workers; next process reopens their attempts | concurrent process test and smoke |
| Capacity and deadline | 1 lead + 2 specialists; unknown consumes capacity; tick never launches | slot/timeout fixtures |
| Ownership and retries | exact repeats no-op; conflicts and stale or foreign returns fail; retry leaves successful siblings unchanged | staged CLI synthetic scenario |
| Evidence and parent | no fan-in on returned-only or wrong digest, preserve known optional failure, normal parent verification kept | staged workflow CLI scenario |
| Compatibility | no schema migration; old records and scheduler records coexist transactionally | Store shape test |
