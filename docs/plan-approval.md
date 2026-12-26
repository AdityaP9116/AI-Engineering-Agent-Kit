# Plan approval and small jobs

AEK refuses `execute` until the owner has approved the task's current plan. That goes for the handoff to a verifier in [agent notes](agent-notes.md) too, because it records `execute`.

~~~sh
aek workflow approve TASK
aek workflow approve TASK --approve DIGEST --approved-by NAME
~~~

The first command shows what the owner would approve and stores nothing: the objective, criteria, plan, file scope, size and who reviews. It also shows the approved test, if there is one. [Approving the test](checks.md) stays a separate command. The second stores the yes to exactly that preview, which also prints it ready to copy as `to_approve`. If the test is replaced in between, preview again.

AEK compares the plan's content. Planning the same steps again after a failed attempt needs no new yes. A step that was changed, added, removed or moved does, and so do other criteria or an edited OpenSpec change (its proposal, design, tasks and `specs/*/spec.md`). An approved OpenSpec change needs this yes as well, because that approval doesn't cover the criteria or the reviewer.

A task that was open before you updated AEK needs one yes before its next `execute`. Work already submitted goes on without one. Modules that take no code, such as research, planning and optimization, use `submit` and need no yes. AEK [refuses their record](workflows.md#tasks-that-take-no-code) if code changed since the task began.

## Small jobs

~~~sh
aek workflow start fix-typo --small --objective "Correct the unit in the error" --criterion "The message says seconds" --step "Change the text"
~~~

A small job has one criterion and one to three `--step`. It skips `understand`, `diagnose` and `plan`, and goes straight to the owner's yes. After that it runs like any other task, and `verify` and `review` don't need a separate verifier. If it fails, it goes back to diagnosis. If its new plan has more than three steps, it becomes a normal task.

Work on a branch and commit before `execute`. AEK then measures the commit against main and shows `changed_lines`, `needs_verifier`, and in `measured` which commit it compared with which branch. It measures the commit checked out in the folder that `--root` names. If you work in another worktree, check the commit out there first. It measures again at `verify` and `review`, and refuses a pass there if the job needs a separate verifier. The lead then [joins the task](agent-notes.md#join-a-task) and hands it to one. These need a verifier, whatever the plan says:

- more than 100 changed lines, added and removed together. A renamed file counts as removed and added
- changed or removed lines in an existing test, or a new test line that can switch a test off, such as `skip`, `xfail`, `@Ignore`, `.only`, `__test__` or a bare `return`
- files that aren't text, lines over 1,000 characters, any change to a link or submodule, and changed permissions
- dependency and lock files, and files that steer tests, such as `conftest.py`
- `.aek`, `.claude`, `.github` and similar settings, `AGENTS.md`, `CLAUDE.md` and `.gitattributes`
- paths the owner lists
- work that AEK can't compare with main, such as a commit that is already on it

If a small job grows into a normal task, it needs a verifier too.

You can also ask for one on any job with `aek workflow approve TASK --reviewer`, until its review is recorded. Use the flag in both commands. After your yes, later previews keep it, and a typed `verify` or `review` can't pass that task.

Main is `origin/main` as last fetched, or the default branch that `origin` names. Without a remote it is the local `main` or `master`. Limits that you committed to local main count only once they are pushed and fetched.

To change the limits, commit `.aek/merge.toml` to main. AEK reads it from there, so a branch can't loosen its own check. If AEK can't read it, every small job needs a verifier.

~~~toml
small_lines = 60
verifier_paths = ["src/login", "*.sql"]
~~~

These two and the other [merge settings](merging.md#settings) share the file. A path covers a file, or a folder and everything in it. `*` also crosses folders. Capitals don't matter. `small_lines = 0` sends every change to a verifier.

## What this doesn't stop

- **Names are typed.** AEK can't prove who approved a plan. An agent with shell access could approve its own, or edit the local database. In Claude Code, [a rule](checks.md#ask-before-an-agent-approves-a-test) makes the app ask you first. It matches the command's text, so an unusual spelling gets past it.
- **The work can differ from the plan.** AEK checks that you approved the plan, not that the code follows it.
- **Git still merges work that skipped all this.** [`aek merge`](merging.md) checks it. A plain `git merge` or `git push` doesn't.
- **Other normal tasks still accept a typed review** at this point. [`aek merge`](merging.md) never counts one.
- **Size isn't risk.** One line can switch off a login check. List such paths, or ask for a reviewer.
- **One big job can be split into several small ones.** The merge card lists the last three.
- **It goes by names and words.** A test in a file or folder that doesn't look like one, or a test that is switched off in the code it calls, isn't noticed. Neither are lines added to an existing test that disarm it another way, such as quotes around the whole file or a second test with the same name. The check for weakened tests comes later.
- **An agent can move main or `origin/main` on this computer,** and the measured change shrinks with it.
