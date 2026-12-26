# AEK v1.1.0 release candidate

**Status:** Unpublished. Use a source-pinned candidate only in a disposable or explicitly approved checkout. The README's stable quick start continues to point to the published line until publication is separately approved.

## Changes since v1.0.1

- Opt-in task observability, compact context rendering with unchanged evidence identity and budget, and explicitly imported usage observations.
- Digest-bound manual reviewer packets and research chronology. Reviewer handoffs do not constitute automatic host dispatch or review approval.
- Native Git-aware codebase understanding and a local full-stack profile and team board.
- Opt-in synthetic dashboard example with typed API contract, browser checks and PostgreSQL recovery rehearsal. Example test identities are not production authentication. Example dependencies are not required by the AEK CLI.
- `aek workflow context TASK --resume` also reopens tasks started without a module or recipe. Their new handoffs record the project and Git state, and a task or handoff from another project is refused.
- When a commit or workflow step makes an open task's handoff stale, resume now shows its next action and summary with a `stale_note`. It used to hide both. The checks to resolve are unchanged.
- `aek handoff create` refuses a field it doesn't know, names it and saves nothing. It used to leave the field out without a word. [Handoff fields](knowledge-continuity.md#work-across-sessions)
- `aek check` runs a task's approved test on a clean copy of one commit and stores the result. A pass needs exit code 0 and an agreed line of output, so skipped tests do not count. Verification records whether each criterion is `self-reported` or `re-run-by-aek`. A changed plan, attempt, test or commit cancels a result, and only the submitted commit can be verified. A run is refused if a file that steers the tests, such as `conftest.py`, changed since approval, or if Python loads the project from outside the copy, or a new file in place of project code with the same name. A test approved after the work was submitted needs a new submission, and `"uses_python": false` approves a test such as `make test` that runs no Python. Tasks without an approved test, and older records, work as before. [Approved tests](checks.md)
- Agents on one task can hand off work, ask questions and record reviews through a private Obsidian vault with `aek agent`, `aek note` and `aek vault`. The lead builds unless a separate builder joins, and a verifier must join from a copy that neither has used. Tasks that no agent has joined behave as before. [Agent notes](agent-notes.md).
- `execute` needs the owner's yes to the current plan, given with `aek workflow approve`. Tasks open during the upgrade need one before their next `execute`. `aek workflow start --small` starts a small job that needs no separate verifier unless its change is large or touches tests, settings or dependencies. [Plan approval and small jobs](plan-approval.md)
- `aek merge` merges a reviewed task into main after the owner's yes to one card. It makes the commit, runs the approved test on the merged files and pushes only if main is still the one on the card. `--override REASON` merges with something missing, and `aek merge history` lists commits that came in another way. [Merging into main](merging.md)
- `aek init` adds rules to the project's `.claude/settings.json` that have Claude Code ask you before an agent approves a test, a plan or a merge. Run `aek init` again in existing projects. [The rule and its limits](checks.md#ask-before-an-agent-approves-a-test)
- `aek init` installs 5 general skills instead of 21, plus those of the chosen profile. The rest are read when needed with `aek skills read NAME`, or installed with `--skill NAME`. Existing projects keep theirs. [What a project gets](skill-management.md#what-a-project-gets)
- Agents use Superpowers only when the task names it, even if it is installed. The instructions used to apply it by default. It stays a supported option. Existing projects get the new instructions with `aek upgrade`. It skips files that you edited or whose line endings changed, and lists them as `modified` or `user-owned`. In such an `AGENTS.md`, replace "Apply Superpowers procedures inside that plan." with "Use Superpowers only when the task names it, even if it is installed. Then apply it inside that plan." After you commit the new files, `aek init` and `aek validate` from an older AEK report a conflict, so update AEK for everyone on the project. [How to turn it on](workflows.md#openspec-and-superpowers)
- The instructions that `aek init` installs now tell agents that the owner approves the test, the plan and the merge, that a separate verifier reviews, and which commands do it. `aek upgrade` replaces the earlier text if neither you nor Git's line endings changed it. Instructions guide an agent. They don't stop one. [Plan approval](plan-approval.md)

## Upgrade safely

1. Obtain the wheel built from the approved release commit and compare its SHA-256 to the manifest from that same build. Save the trusted v1.0.1 wheel and manifest for rollback.
2. Stop AEK writers. Make a private backup of the complete project-local state, project configuration and managed files listed by `aek upgrade inventory`. See [backup and restore](central-management.md#backup-and-restore).
3. Use Python 3.12 for the clean smoke test. In a separate environment install the exact wheel without index access or dependencies (for example, `python -m pip install --no-index --no-deps PATH_TO_WHEEL` inside a fresh virtual environment). Check `aek --version`, `aek profile list` and a known project workflow. Use the [installation guide](installation.md) for OS-local tool replacement.
4. In each approved checkout run `aek upgrade --dry-run`. If there are managed-file changes, inspect the preview and apply only the exact reviewed digest with `aek upgrade --approve DIGEST`. Do not overwrite local edits or apply an empty preview. Installing a new CLI does not itself apply the project adapter upgrade.
5. Verify `aek validate` and recover a known task or handoff. Verify optional integrations separately; leave existing remote settings unchanged during the smoke test.

## Roll back or recover

- If an approved project upgrade was interrupted, inspect `aek upgrade history` and follow the documented recovery for that same operation. Do not force a changed destination.
- If a project upgrade completed, use the current CLI to preview `aek upgrade rollback UPGRADE_ID` and apply its fresh rollback digest only after review. If no project changes were applied, no adapter rollback is needed.
- Reinstall the trusted v1.0.1 wheel, then verify the resolved executable and run the same smoke checks. Do not assume data written by a newer CLI is backward compatible: if private-state restoration is needed, stop writers, preserve the current state separately and restore the complete matching backup. Do not mix files from different backups.

## Release gates

Review the full diff against the published v1.0.1 tag and the proposed base. Require the Windows and Ubuntu verify matrix, dashboard workflow, and new-wheel offline smoke against the final candidate. The [install test](installation.md#test-a-release-file) covers the smoke, on Windows and Ubuntu. Review the links and qualified limits in [Phase F](audits/phase-f-qualification.md) and the [dashboard runbook](../examples/verification-dashboard/delivery/README.md). Reuse the pinned TRIPWIRE sandbox result only when its adoption, review, handoff and resume implementation is unchanged. A passing candidate does not authorize either a merge to main or a release publication.
