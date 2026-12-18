# Stage 2 pilot: resume a verified documentation handoff

This is an opt-in, local example for a completed modular AEK task with an applicable, previously approved OpenSpec change. It does not run a worker, a grader, a model, or a dashboard update. The normal AEK workflow remains the source of truth; a vault note is a pointer.

## Prerequisites

- A trusted local AEK executable built from the matching source revision, and a disposable Git checkout with that AEK project initialized.
- A modular task completed through the normal verification, review, and record steps. Verify and review the exact submitted snapshot first. Capture the handoff in RECORD and record that exact handoff. Stage any in-scope new tracked files before submission; this pilot refuses nonignored untracked files.
- A separate, local Git-backed Markdown vault. A remote and Obsidian are optional; the example reads Git so it does not require Obsidian running.

Run AEK's own OpenSpec check and approval workflow before executing the task. This example checks whether the live approval still matches; it cannot approve a spec or reinterpret an existing approval.

## Run the example

Generate metadata from the live AEK state:

```sh
python -B examples/vault-normal-handoff/vault_normal_handoff.py \
  "$VAULT" "$VALID_VAULT_COMMIT" "$ABSOLUTE_AEK" "$CHECKOUT" "$TASK" --emit-metadata
```

The option writes only to standard output; copy the front matter to `handoffs/<task>.md` in the vault, optionally add a short human note below it, and commit it. Use the resulting full 40-character Git commit ID to check the handoff:

```sh
python -B examples/vault-normal-handoff/vault_normal_handoff.py \
  "$VAULT" "$EXACT_VAULT_COMMIT" "$ABSOLUTE_AEK" "$CHECKOUT" "$TASK"
```

Success returns `current-handoff` with the matching recorded identity and a display-only next action. Matching a handoff is not a fresh verification run, permission to act, or proof of native tool use. The note body is not used. Stale, unbound legacy, missing, and mismatched evidence return exit 2. No vault contents, raw logs, credentials, or human dashboard reports belong in the AEK source repository.

Run the example tests with:

```sh
python -B -m unittest discover -s examples/vault-normal-handoff -p 'test_*.py'
```

This deliberately narrow example does not qualify sync, access isolation, unattended dispatch, or workflow variants without OpenSpec approval.

If a task has a pre-upgrade capture without the new binding, recapture it from RECORD before recording it. A completed legacy task does not acquire new evidence retroactively. Run the example in a quiescent checkout; it is not a guard against concurrent file changes.

For OpenSpec-backed modular documentation, the Git-observed tracked snapshot is captured when the work is submitted. A later edit requires a fresh reviewed submission; capturing a newer note is not sufficient. Resume also rechecks completed output pins.
