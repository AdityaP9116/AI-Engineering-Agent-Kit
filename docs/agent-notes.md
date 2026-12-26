# Agent notes

Agents on one task hand off work, ask questions and record reviews through short notes in a private Obsidian vault. Any agent, and the owner, can read them. The commands are the same in Claude Code and Codex.

The vault holds the words. AEK's local record holds the state: who has read a note, who still has to answer, and which version is under review. Editing a file in the vault changes none of that, and a note never approves anything.

## Set up

Run this once in the main checkout. The folder must sit outside the repository.

```text
aek vault set ~/vaults/my-project
```

AEK creates the folder if needed, gives it its own local Git history and never pushes it. One vault serves one AEK record. If the folder is on a synced drive, its contents leave the machine that way, so pick a local folder.

To try it first, `python examples/agent_notes_setup.py NEW_FOLDER` makes a throwaway project with a planned task, a vault, a builder's copy and a first handoff.

## Join a task

Create and plan the task with `aek workflow` as usual, and have the owner approve its [plan](plan-approval.md) and its [test](checks.md). A review needs a stored run of that test. The lead joins first and builds. A verifier then joins in a new session, from its own Git worktree.

```text
aek agent join parse-duration --seat lead
aek agent join parse-duration --seat verifier
```

For a separate builder, add `aek agent join parse-duration --seat builder-1` from a third worktree. While a builder holds a seat, only the builder can submit work. To build it yourself after that, release the builder's seat first.

Seats are `lead`, `builder-1`, `verifier` and `helper-1`. Joining prints a name such as `parse-duration/builder-1.1`. Pass it as `--as` with every note command. AEK also stores Claude Code's session ID when there is one. Nothing shows it yet. A verifier can't join in a checkout that a lead or builder of the task has used, also after that seat was released or taken over. A builder can't join in a verifier's checkout either. A lead can take over there, but then that verifier has to be released and join from another copy. Joining also shows the numbered acceptance criteria and, for a replacement, the last progress note, handoff and review.

Once an agent has joined, `aek workflow step` and `aek delegate step` for that task also need `--as`, and they accept only the seat that may take that step.

If an agent's session is gone, the lead runs `aek agent release TASK --seat builder-1 --reason TEXT --as NAME`. The replacement joins the same seat and gets the next number. The old session is refused from then on. A lead whose session is gone is replaced with `aek agent join TASK --seat lead --take-over REASON`, from the main checkout. That is the owner's decision.

## Send a note

Notes come from standard input or `--file`. The first line says the point in at most 120 characters. Labelled parts follow. Write `none` where there is nothing to say.

| Kind | Parts | Goes to |
| --- | --- | --- |
| handoff | Goal, Changed, Proven, Not proven, Settled, Still open, Next step | One seat, with `--to` and `--commit` |
| progress | Finished, Checked by, Next, Failed approach | Nobody. A replacement reads it |
| question | Why it matters, Looked at, My suggestion, Meanwhile | One seat, with `--to` |
| answer | Basis (plan, spec, code, test or owner), Source | The agent that asked, with `--reply-to` |
| review | Each criterion by its number, such as `**1:** passed, 41 of 41 cases`, plus Failing case when the verdict is fail | The seat that handed the version over, with `--verdict` and `--check` |

```text
aek note send question --to lead --as parse-duration/builder-1.1 <<'NOTE'
Should an empty input return 0 or raise an error?

**Why it matters:** the parser and two callers depend on it
**Looked at:** spec sections 1 to 3
**My suggestion:** raise an error
**Meanwhile:** unit names, which don't depend on this
NOTE
```

Nobody edits a sent note. Send a corrected one with `--replaces ID`, and it goes to the same seat. Sending the same text again while the first is still open returns the same note.

## Handle notes

| Command | Use |
| --- | --- |
| `aek note list` | Waiting notes, one line each |
| `aek note read ID` | The full text and any warnings. Only this counts as reading |
| `aek note done ID --outcome accepted` | Close a handoff (`accepted` or `refused` with `--reason`) or a review (`confirmed`) |
| `aek note wait ID --for 300` | Wait for an answer without using tokens |
| `aek note withdraw ID` | Take back your own question |
| `aek note escalate ID --recommend TEXT` | Lead only. Put a question on the owner's list |
| `aek note waive ID --seat SEAT --reason TEXT` | Lead only. Drop what a missing agent owes |

Every other AEK command ends with a line on standard error when notes are waiting for a seat in that checkout.

A question the plan, spec, code or a test can't settle goes to the owner. The lead asks in the tool the owner is already using, then answers with `**Basis:** owner` and the exact words under `**Words:**`. A point that has gone three rounds goes to the owner automatically. While the owner is away, the asking agent pauses that piece and carries on with work that doesn't depend on it.

## What AEK refuses

- A handoff to the verifier from the lead while a builder holds a seat.
- A handoff to the verifier while its sender owes a reply, has an unread answer or has an open question.
- A handoff to the verifier with uncommitted files or a commit that isn't the sender's current one.
- A handoff to another checkout without a commit, or one that claims proof without a passing stored check of that commit and plan.
- Accepting a handoff made for an older plan, attempt or version.
- A review without a stored check of the exact version, plan and attempt, or from anyone but the verifier who accepted that version.
- A verifier, or a helper in its checkout, reading a lead's or builder's progress note before the next review of the current version.
- A first join once a task is already verified, or when a criterion's wording looks like a credential to AEK's filter.
- Finishing while anybody owes anything, a note is half sent, or the latest review doesn't pass the current version.
- Common credential formats, notes over 4,000 characters, and anything sent after the task is finished.

## From a finished change to a finished task

The builder here is the lead, unless a separate builder holds a seat.

1. The builder commits everything and hands off with `--commit HEAD`. On a plain task this also records `execute`, which needs the owner's yes to the current plan. For a task with modules, run `aek workflow step TASK execute` or `submit` with its outputs first.
2. The verifier accepts the handoff and checks out that commit in its own copy.
3. Anyone runs the approved test: `aek --root MAIN_CHECKOUT check run TASK --commit ID`. The main checkout holds the record. Until the lead brings the commit in, the result there reads `counts_now: false`. The verifier's review still accepts it.
4. The verifier sends the review with `--verdict` and `--check`. This records `verify` and, when every criterion passed, `review`. A criterion that the test covers can't be marked passed after a failed run. The review goes to the seat that handed the version over. If that was a separate builder, the lead gets a copy and has to read it before the task can finish. Once the lead has read it, a released builder no longer has to confirm it.
5. After a failure, the lead records `diagnose` and `plan` again, and the builder hands off a new version. To replace a version that is waiting for its review, the lead records `rediagnose` first.
6. After a pass, the lead brings the reviewed commit into the lead's checkout, creates the final handoff there, and records the task.

If the task has an [assignment](environment-coordination.md), a separate builder is still needed: the builder takes `return`, the verifier `verify` and the lead `integrate`.

## Keep the vault healthy

`aek vault check` finishes a send that was cut off, restores missing or edited note files, keeps edited copies beside them as `.changed-*.txt`, and lists files that didn't come through AEK. Joining a task runs it too.

If the disk is full or the vault is read-only, a send says the note is recorded but not delivered. Fix the cause and run the check. Receivers see the note only after that.

`Board.md` shows what needs the owner, what is open and each task's stage. AEK saves the vault to its local Git after each accepted handoff and when a task finishes. It leaves the owner's other files out.

## Limits

- One machine and one operating system. Windows and WSL count as two.
- Every agent runs as the same user. An agent that edits the local record, or uses another seat's name from that seat's checkout, isn't stopped. These rules catch mistakes and old notes while someone supervises. They aren't a security boundary for unattended work.
- **AEK can't tell whether the verifier is a different agent.** It compares folders. One session can make a second worktree, join there as the verifier and review its own work. Subagents share their parent's session ID, so a matching ID isn't refused. Start a new session for the review.
- AEK knows only the paths that agents joined from. A folder moved with `git worktree move`, or renamed, counts as a new one, so a verifier could join in a moved copy that the lead built in. AEK also doesn't notice files edited in another folder, a helper that builds, or a verifier that opens a progress note as a file in the vault.
- For a task from before the lead could build, AEK adds the lead's current checkout to its list. It can't add one that an earlier lead used before a take-over, and a review recorded before the upgrade still counts.
- Nothing wakes an idle agent. Session hooks, finding, change, blocked and redirect notes, and archiving come later.
- The reviewed final handoff in `handoffs/` still follows the [vault handoff example](../examples/vault-normal-handoff/README.md).
