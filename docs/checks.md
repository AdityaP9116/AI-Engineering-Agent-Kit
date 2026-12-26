# Approved tests and proof levels

An agent can type "tests passed" about code that fails. `aek check` closes that gap for tasks where you approve a test. AEK runs the test itself on a clean copy of one exact commit, stores the result, and refuses a pass that its own run does not support.

It works from any terminal, so Claude Code and Codex use the same commands and the same project record. See it refuse a planted broken change in a temporary project:

~~~sh
python examples/check_runner.py
~~~

## Use it on a task

1. Describe the test in a JSON file, or pass it on standard input.

   ~~~json
   {
     "command": ["uv", "run", "--locked", "pytest", "tests/test_duration.py"],
     "expect": "12 passed in",
     "criteria": ["Minutes are read correctly"],
     "timeout_seconds": 600,
     "locked": ["tests/test_duration.py", "pyproject.toml"]
   }
   ~~~

2. Preview it, then approve the exact digest from the preview.

   ~~~sh
   aek check set TASK --data test.json
   aek check set TASK --data test.json --approve DIGEST --approved-by NAME
   ~~~

3. Have the plan approved with [`aek workflow approve`](plan-approval.md). Commit the change, submit it with `aek workflow step TASK execute`, and run the test.

   ~~~sh
   aek check run TASK
   aek check show TASK
   ~~~

4. Record `verify` as usual. For each criterion the test covers, AEK accepts `"passed": true` only if its newest result for this commit and plan passed, and only for the commit that `execute` submitted.

| Field | Meaning |
| --- | --- |
| `command` | The program and its arguments, as a list. There is no shell. Put several steps in a script in the repository and name it, for example `["./check.sh"]` |
| `expect` | Text the test prints only when it really ran and passed, on one line. Required, at most 200 characters, matched as whole words with the same capitals. See below |
| `criteria` | The task criteria this test covers. Default: all of them. The others stay self-reported |
| `timeout_seconds` | 1 to 7200. Default: 600 |
| `env` | Extra environment variables. `{copy}` stands for the clean copy's path |
| `locked` | Files or folders that must stay exactly as they are in the current commit. If a later commit changes one, the test does not run until you approve it again |
| `uses_python` | Set it to `false` for a test that runs none of the project's Python code, such as `make test` in a C project with one Python helper script. Default: `true`. See [below](#a-test-without-python) |

### Choosing `expect`

A program can exit without an error and still test nothing: a new settings file can skip every test or only list them, and the code under test can quit early. So a run passes only if the exit code is 0 and the expected text is in the output. If the text is missing, the outcome is `expected-output-missing`.

- **pytest:** use the exact count with the word after it, such as `12 passed in`. `12 passed` alone would also match `12 passed, 3 skipped`. When the number of tests or warnings changes, approve the test again. Leave out `-q` if the project's settings already have it, because two of them hide the summary.
- **unittest:** add `-v` and expect one named result, such as `test_minutes (test_duration.Case.test_minutes) ... ok`. `OK` alone also matches `OK (skipped=1)`. Other tools have the same trap: `go test` prints `ok` when every test was skipped.
- **Your own script:** print a line at the very end, after every assertion. In a shell script, start with `set -e`, and avoid `pytest | tee`, which hides a failure (`set -o pipefail` in Bash prevents that). Write messages with `>&2`, not to `/dev/stderr`, which can erase the earlier output.

Name the test files in `command`, and lock them with the settings files that already exist, such as `pyproject.toml` or `conftest.py`. Otherwise a change can point the command at easier tests with the same count. The preview lists files and folders in `command` that are not locked under `not_locked`.

### Files that steer the tests

You can't lock a file that does not exist yet, and a new `conftest.py` can make every test pass. So the approval also records every file that steers the tests, and the preview lists them under `steering`:

- settings and hooks that test runners and build tools read by name, in every folder, such as `conftest.py`, `pytest.ini`, `pyproject.toml`, `uv.lock`, `Makefile`, `package.json` and `Cargo.toml`
- modules that would replace a test tool or part of Python itself, such as `pytest.py` or `json.py` in the project's root folder
- `__init__.py` in the folders around the test files that `command` or `locked` name
- compiled Python files, plugin metadata and a committed `node_modules`

If one was added, changed or removed since approval, the run is refused and names it. Restore it, or preview and approve the test again. That also applies to an honest change, such as a new dependency, or work on a module that is itself called `calendar.py`. A test approved before AEK recorded these files needs one new approval.

Color codes are ignored. Output must be UTF-8, and tabs can't be part of `expect`.

`aek check run` tests `HEAD` unless you pass `--commit`. It exits with 0 for a pass, 1 for any other outcome and 2 if the test could not be run. Some host tools end long commands, so run a long test in the background. An interrupted run stores nothing.

## Proof levels

| Level | What it means |
| --- | --- |
| `self-reported` | Somebody typed it. Every record from before this feature reads this way |
| `re-run-by-aek` | AEK's own run on this exact commit agrees with the claim. The entry names the check and the commit, and `failed_runs_on_this_code` counts earlier failed runs of the approved test on the same files, also from another commit, plan or attempt |
| Independently checked | Not available yet. It needs a separate verifier, so AEK never awards it |

AEK sets the level. A result that brings its own `proof` field is refused. A review is still typed evidence.

## When a result stops counting

A result counts for one plan, one attempt, one approved test and one commit, and that commit must be the one you submitted with `execute`. If any of them changes, `aek check show` says which, and the task needs a new run. Uncommitted changes also stop it, because no check covers them. `counts_now` answers for the checkout you ask from. If that one is on another commit than the submitted one, it is `false`, and `outdated_because` says that the result applies in a copy that has the submitted commit checked out. The old result stays in the record.

AEK records the submitted commit only when the task has an approved test or is a [small job](plan-approval.md#small-jobs). If you approve the first test after `execute`, record `rediagnose`, then plan and submit the work again. Until then no result counts.

Accepting a review and recording the task need the same commit that verification covered. If the code changed after you submitted it, use `aek workflow step TASK rediagnose`, then plan and submit the new commit.

In a recipe, the test applies from the implementation module onward. A task without an approved test works as it did before.

## What the clean copy is

AEK makes a temporary Git repository that shares the project's stored objects, checks out the commit there, confirms that it matches, and deletes it afterwards. Your checkout, branches and worktree list are not touched. Uncommitted, untracked and ignored files are not in the copy, so dependencies must come from the command (as with `uv run`) or from an environment you name by its full path. Git LFS files are left as pointers, and submodules are empty. Every file has exactly the bytes that Git stores. Settings such as `core.autocrlf` and `.gitattributes` do not change line endings in the copy.

The test receives a short list of environment variables and no credentials. Programs inside a checkout are left off its `PATH`. If a Python environment would load your project from a checkout, for example through an editable install, AEK refuses to run, because the test would not see the commit. `uv run` avoids this. So does setting `PYTHONPATH`, for example `"env": {"PYTHONPATH": "{copy}/src"}`.

AEK also watches where each Python program in the run loads the project's modules from, including programs started by `make`, a script or `uv`. If one comes from outside the copy, such as an older installed version or a second clone, the run is refused and nothing is stored. To do this, AEK adds its own folder to the front of `PYTHONPATH` and gives the run its own temporary folder. Code that the run installs in either place counts as inside. A new module that takes the place of an installed one, such as a pytest plugin, is refused too. So is a new file that Python loads instead of different project code with the same name, such as a second `calc.py` beside the test. That also holds if the folder has an `__init__.py`, if both files are new, and if an added or removed `__init__.py` makes Python pick an older file. Remove or rename one of the two, or have the test approved again. An honest file can meet this rule too, such as a new `tools/gen/config.py` that a script there loads as `config` in a project with `src/config.py`.

Python options such as `-I` and `-E` hide all this from AEK. So does a script or `Makefile` that replaces `PYTHONPATH`. Add to it instead, for example `PYTHONPATH=src:$PYTHONPATH`. If AEK sees no Python program at all in a passing run of `make`, a shell script or Python, it refuses the run.

### A test without Python

In a project that has some Python files, AEK can't tell a `make test` that needs no Python from one that hides it. If the test runs none of the project's Python code, say so in the test and approve it:

~~~json
{"command": ["make", "test"], "expect": "all 12 tests passed", "uses_python": false}
~~~

The preview shows `"uses_python": false`, so you see it before you approve. AEK then accepts a run in which it saw no Python. It still watches any Python program that does start, and refuses one that loads the project from outside the copy. A command that starts Python directly, such as `python` or `pytest`, can't be approved this way. You can also name the test program itself in `command`, such as `npm test`.

AEK stores the outcome, exit code, expected text, time, commit, plan, output size and hash, and the last 4,000 bytes of output with recognized credentials removed.

## Ask before an agent approves a test

`aek init` adds 14 rules to the project's `.claude/settings.json`, so that Claude Code asks you before it runs `aek check set`, [`aek workflow approve`](plan-approval.md) or [`aek merge`](merging.md) with `--approve`, `aek merge` with `--override`, or a command that [turns off the hook on main](merging.md#refuse-the-other-ways) or restarts its history, also in auto mode. Other previews still run without asking.

~~~json
{
  "permissions": {
    "ask": [
      "Bash(* check set *--approve*)",
      "PowerShell(* check set *--approve*)",
      "Bash(* workflow approve *--approve*)",
      "PowerShell(* workflow approve *--approve*)",
      "Bash(* merge *--approve*)",
      "PowerShell(* merge *--approve*)",
      "Bash(* merge *--override*)",
      "PowerShell(* merge *--override*)",
      "Bash(* merge protect *--off*)",
      "PowerShell(* merge protect *--off*)",
      "Bash(* merge protect *--restart*)",
      "PowerShell(* merge protect *--restart*)",
      "Bash(* core.hooksPath*)",
      "PowerShell(* core.hooksPath*)"
    ]
  }
}
~~~

Your other settings keep their values. Their layout can change, because AEK writes the file again. If AEK can't read the file or change it safely, `aek init` stops before it installs anything. AEK never writes through a linked file.

- **Start Claude Code in the project's root folder.** From a subfolder it doesn't load the project's settings, and it won't ask.
- **Commit the file.** Other worktrees and teammates get it from Git.
- **In an existing project,** run `aek init` again. If it stops because you customized other AEK files, add the rules above by hand. `aek upgrade` does not add the rules. `aek validate` shows `asks_before_test_approval`, which is `false` until all 14 are there.
- **It is a safeguard, not a lock.** Claude Code matches the text of a command, so a script or an unusual spelling gets past it. An agent that can edit the settings can remove it.
- **Codex** gets no such rule yet.

## Limits

- **Not a sandbox.** The test runs with your permissions, network and files. Approve only commands you would run yourself.
- **Names are typed.** AEK cannot prove who approved a test. An agent with shell access could approve a weaker one or edit the local database. `aek check show` lists the approver, the stage it was approved in and every test it replaced. For Claude Code, the rule above makes this harder to miss.
- **A test proves what it tests.** `expect` catches tests that did not run. It does not stop code that prints the expected line on purpose and then quits. Without `locked`, a change can also edit its own tests. A reviewer still has to read it.
- **`uses_python` is your word.** With `false`, a script that hides Python from AEK on purpose gets past it. Read what the command starts before you approve it.
- **The watch covers Python modules.** It does not see code in other languages, data files, files that a program opens and runs by itself, or one hidden Python program among others that it can see. Tools that clear the environment, such as `tox`, can hide one. It looks for the names of the project's own modules, and leaves out folders such as `tests`, `docs`, `examples` and `vendor`. For modules in a folder with `__init__.py`, it looks for the full name, such as `src.calc` and not `calc`. It sees which file Python loads, not where a build step took that file from.
- **It compares what Python can find.** If your code needs a module that only the test folder has, the test still passes. So does a test that adds a package folder to its path only after another file already answered. Lock the test folder to rule that out.
- **Helper files need a lock.** AEK records steering files by name. Lock the test folder and any other file your tests load, such as a plugin or a script that your `Makefile` starts, and links that lead to code.
- **One command on one commit.** There are no build steps, matrices, caches or remote machines.
- **Delegated assignments** (`aek delegate`) still take typed evidence.
- **A separate worktree** has no record of its own. AEK names the main checkout to use with `--root`. Commit there, then run the check from the main checkout with `--commit`. `aek context brief` reads the main checkout's record by itself. Submitting and verifying with `aek workflow step` still need that commit checked out in the main checkout. With [agent notes](agent-notes.md), the builder's and verifier's own copies are enough.
