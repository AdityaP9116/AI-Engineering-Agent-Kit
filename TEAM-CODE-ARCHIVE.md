# Saved team code, December 13, 2026

This branch keeps AEK's unmerged team code in readable form. It is for reference and porting. Do not merge it into main: it starts from an older main (`64f30e0`, December 3) and conflicts with later work on the same files.

## Where it came from

| Original branch | Commit | What it held |
| --- | --- | --- |
| `qualification/ubuntu-sealed-regression` | `109434b` | The whole source tree, packed as base64 in `source-*.b64`. Archive SHA-256 `2594b7a84b1e687cb0966e9e5d14731b675ac5b016da090047b7432ece524370` |
| `qualification/ubuntu-host-bridge` | `f0adf5e` | `src/` only, packed the same way. Archive SHA-256 `75eaa9c3939f911216a8339c41b576bde9a5423eb0b64e3022a75ee79906c7bf` |
| `qualification/ubuntu-host-preflight` | `5b64d9d` | One workflow file, no packed source |

Both archives match the hashes written in their own workflow files. The two `src/` trees are identical except that only the first one has `codex_session_0114.py`, so this branch uses the first. The original branches are unchanged.

What differs from the packed tree:

- `PKG-INFO` is left out, and `pyproject.toml` is the original file rather than the rewritten build copy.
- `.gitattributes` is kept from `64f30e0`, because the package never included it.
- The three branch-only workflow scripts are in `archive/qualification-workflows/` as text, so they cannot run here.

**This may not be the newest copy.** The coordinator log in Notion describes a later private tree, `777cdd02`, that is not on GitHub. Compare it with this branch before porting anything.

## What was checked

On December 22, 2026, on Linux with Python 3.13, the full suite of this tree gave 587 passed and 13 skipped. The skipped tests need extra setup, such as Linux namespaces or an optional tool. Nothing here has started a real agent, and Windows was not tested.

## What to reuse

New modules total about 3,600 lines, plus about 600 lines added to existing ones. "Port" means copy the code and fit it to current main. "Borrow" means keep the idea and the tests, and rewrite the code.

| Part | Files | Verdict | When |
| --- | --- | --- | --- |
| Required reviews: a plan names 2 to 16 reviews, and the task can't be accepted until each one is in | `workflow.py` (`_required_reviews`), `review_packet.py`, `tests/test_parallel_parent_gate.py` | Port | Roadmap step 2, for the verifier |
| Repeat one failed review without resetting the others | `coordination.py` (`retry_review`), `context_cli.py` (`--review-retry`) | Port | Step 2 |
| Plan-event fingerprint, so an equal plan from another attempt is not taken for the same plan | `orchestration.py` (`plan_event_fingerprint`) | Port | Step 2 |
| Outcome report that follows the exact execute, verify and review chain across a pause | `orchestration_outcomes.py` (`_reviewed_chain`), `tests/test_parallel_telemetry.py` | Port | Step 2 or 3 |
| Task-order simulator: dependencies, limits on parallel work, retries, restart without double starts | `scheduler.py`, `scheduler_cli.py`, `docs/offline-scheduler.md`, `tests/test_scheduler.py` | Borrow. It allows only read-only work, one lead and two specialists, and uses a pretend clock. Its tests are a ready checklist for the coordinator trial | Step 4 |
| Status report that separates unknown, stale, held and verified | `monitoring.py`, `monitoring_cli.py`, `examples/verification-dashboard/web/src/monitor.mjs` | Borrow the states and the rule that missing numbers stay empty | Step 6 |
| Signed patch receipt: a separate checker signs the result for one exact patch, plan and attempt | `patch_handoff.py`, `docs/patch-only-workflow.md`, `tests/test_patch_handoff.py` | Borrow for the "independently checked" level | Step 2 or 5 |
| Limits for a worker: no network, read-only files, deadline that survives a restart, late results refused | `native_readonly.py`, `native_fixture.py`, `native_fixture_worker.py`, `native_broker_journal.py`, `native_stop_proof.py` | Borrow the rules and the failure tests. The code is tied to one fixed test process | Step 5 |
| Codex 0.114.0 start-up and message decoding | `codex_wire_0114.py`, `codex_session_0114.py`, `native_dispatch.py`, `native_admission_bridge.py`, `native_fail_reconcile.py`, `native_reconciled_retry.py`, `native_readonly_cli.py` | Leave. It is pinned to one old Codex version | Not planned |
| Calibration runs with fixed answers | `eval_calibration.py`, `eval_calibration_cli.py` | Leave. It compares labels, not agents. Its balanced run order is worth a look for the value test | Step 1 or 3 |
| Rule that every code task must use Superpowers or explain why not | `development_lane.py`, parts of `workflow.py` and `installation.py` | Leave. It forces one tool on every task | Not planned |

Main already has its own version of the handoff-freshness work from this tree (`require_record_capture` and `select_handoff` in `workflow_continuity.py`). Keep main's version.
