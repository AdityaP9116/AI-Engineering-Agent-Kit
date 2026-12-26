# Merging into main

`aek merge` builds the exact commit that main would get, runs the approved test on its files and shows the owner one card. The owner's yes merges that commit, once.

~~~sh
aek merge TASK
aek merge TASK --approve DIGEST --approved-by NAME
~~~

The first command moves nothing. It prints the card in words as `card`, its details, and the second command ready to copy as `to_approve`. The card also appears on the [vault's board](agent-notes.md) under "Needs you" with the same eight-character `code`, so you can compare it with what an agent tells you.

Merge while the task is in RECORD, then record it. `record` accepts the submitted commit or the merge commit as the checked-out one. In a task with modules, record from the submitted commit. A task that was already recorded can still be merged.

## What must be true

- **Plan:** the owner [approved the current plan](plan-approval.md), size and reviewer.
- **Test:** AEK's newest run of the [approved test](checks.md) on exactly these files passed. If main moved, AEK runs it again on the merged files. The card counts earlier failures on the same files.
- **Review:** a verifier passed the submitted commit from [a separate copy](agent-notes.md). A typed `aek workflow step TASK review` doesn't count. A [small job](plan-approval.md#small-jobs) needs none if its real change against main is still small. The card then says so and lists the last three small merges, so a big job split into small ones shows.
- **No hand edits:** AEK makes the commit itself, from main and the submitted commit.

| What changes | What happens |
|---|---|
| A new commit on the branch | AEK still offers the submitted one. Submit, test and review the new one to merge it |
| Main moved in other files | A new card. The test runs again and the review still counts |
| Main moved in the same files, or conflicts | Bring main into the branch, then submit, test and review again |
| The checkout of main has unfinished edits, or a file Git doesn't track where the merge would write | Refused before anything moves |
| Anything else on the card | The yes no longer works. Run `aek merge TASK` again |

Main can bring a new test setting, such as `conftest.py`, without a new approval of your test. If the task's own branch changes one, the test needs to be approved again.

## With GitHub

If the project has a remote called `origin`, AEK fetches first, builds on `origin/main` and pushes the merge. It refuses if your local main has commits that `origin` doesn't. The push goes through only if main there is still the one on the card. Local main follows afterwards.

If the merge is cut off, for example by a lost connection, AEK says which step it reached. Then nothing else merges until you run:

~~~sh
aek merge --continue
~~~

It finishes the merge you approved. If main moved meanwhile, or the push fails again, it cancels it, and you need a new card. A yes is used up either way.

Squashing or rebasing with GitHub's button makes a different commit, so AEK doesn't recognize it. Use `style = "squash"` below.

## Refuse the other ways

~~~sh
aek merge protect
~~~

This installs one small Git hook, `reference-transaction`, in this copy of the project and all its worktrees. From then on Git refuses to move main with a commit, merge, rebase, reset, `git branch -f` or anything like them, also with `--no-verify`. That includes your own commits. Work on other branches, `git gc` and `git pull` from `origin` go on as before: main may still move forward to what `origin` already has. A pull from another remote, or with `github = false`, is refused. So is a branch whose name differs from main only in capitals.

A refusal leaves main where it was, but the command may have changed your files and staged them already. The message says how to go on: take the changes to a branch with `git switch -c task/NAME`, drop them with `git reset --hard`, or undo a half-done merge or rebase with its `--abort`. A refused `git branch -M` has already dropped the branch's old name. The message then gives the command that restores it, unless Git's branch logs are switched off.

- **Each copy needs its own.** Git never sends hooks along, so a fresh clone has none. Commit `protect = true` in `.aek/merge.toml`, and `aek context brief` and `aek validate` warn in every copy where Git wouldn't run the hook. They also warn where it was installed and is gone. `aek merge` always does.
- **Your hooks stay.** AEK never replaces another `reference-transaction` hook. If `core.hooksPath` is set, as husky does, it stops and says so. It also stops if local main has commits that `origin` doesn't, because those would be locked in.
- **After an update of AEK or a new branch name in the settings,** run it again. The start of the history stays.
- **Main on GitHub was rewritten?** Then `git pull` is refused, because main would lose commits. Check why, then run `git -c core.hooksPath=/dev/null reset --hard origin/main`.
- **It needs a normal checkout.** Submodules and worktrees of a bare repository aren't supported.
- **Fetching hundreds of branches takes longer,** about a second more for 300 on Linux and 7 to 10 seconds more for 100 on Windows, because Git starts the hook for each one.
- **Turn it off** with `aek merge protect --off`.

## Merging anyway

~~~sh
aek merge TASK --override "Demo tonight"
aek merge --commit ID --override "Docs only"
~~~

An override lists everything that is missing and still needs the owner's yes. The reason and the missing items stay in the commit message and the history. AEK refuses an override when nothing is missing, and none covers a conflict or unfinished edits.

`--commit` merges work that has no task. If that commit is already on main, it goes back to it: AEK adds a new commit with the old files, and nothing is erased.

## History

`aek merge history` compares main with AEK's own merges since `aek merge protect` first ran, or else since the first merge. It lists commits that came in another way under `not_through_aek`, merges that main no longer has under `no_longer_on_main`, and counts overrides. It uses `origin` as last fetched. `aek context brief` shows the counts when there is something to look at.

If AEK's records are lost, everything before looks as if it came in another way. `aek merge protect --restart` starts the history from here. The number of restarts stays visible.

## Settings

Commit `.aek/merge.toml` to main. AEK reads it from there, so a branch can't loosen its own check. If AEK can't read it, it merges nothing.

~~~toml
branch = "trunk"               # default: the branch origin names, or main or master
github = false                 # never fetch or push. Default: true when there is an origin
style = "squash"               # one parent and the same files. Default: "merge"
message_suffix = "[skip ci]"   # added to the first line of the commit message
protect = true                 # warn in copies without the hook. Default: false
small_lines = 60               # see Small jobs
verifier_paths = ["src/login"]

[test]                         # runs on the merged files of every merge
command = ["uv", "run", "--frozen", "pytest", "-q"]
expect = "passed"
~~~

`[test]` takes the same `command`, `expect`, `timeout_seconds`, `env` and `uses_python` as [an approved test](checks.md). Being on main is its approval. A result is kept for the same files. A failed one runs again with the next card, and the card counts the failures.

## What this doesn't stop

- **GitHub.** `git push origin BRANCH:main` and GitHub's merge button still work, and a pull then brings the result here. `aek merge history` lists it afterwards. The GitHub rule comes later.
- **The hook can be gone around.** `git -c core.hooksPath=…` or deleting the file turns it off, and in Claude Code a rule asks you first. A `core.hooksPath` set for one worktree opens main there, and only that worktree warns. `git branch -C OTHER main` and, in older Git versions, `git symbolic-ref` change the branch without asking any hook, and so do tools that don't run Git itself. Moving `origin/main` on this computer by hand also opens the way. Except for that last one, the history lists the commits, or says that its start is no longer on main.
- **Names are typed.** An agent with shell access could approve its own merge, or edit the local database. In Claude Code, [a rule](checks.md#ask-before-an-agent-approves-a-test) makes the app ask you first. An unusual spelling gets past it.
- **AEK can't prove that the verifier is another agent.** The card shows both sessions when the tool reports them. Subagents share one.
- **Two changes in different files can still clash** in a way no test sees. The review looked at the work before main moved.
- **Removed or weakened tests** aren't listed on the card yet.
- **Git hooks don't run,** including your own `pre-push`. With Git LFS, push the branch first, so that its files are on the server. AEK's merge commits aren't signed.
- **Untracked files are looked for just before the merge.** One that appears in that moment isn't seen.

AEK needs Git 2.38 or newer here. It refuses to run from a checkout of the project it would merge, so in AEK's own repository use an installed copy. An `origin` that pushes to more than one address is refused. In a partial clone (`--filter`), fetch the missing files first. If a merge changes a submodule, run `git submodule update` afterwards.
