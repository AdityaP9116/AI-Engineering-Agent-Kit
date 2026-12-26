"""Run one approved test on a clean copy of one commit, and label how each result was checked."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

from aek import check_sources
from aek.core import (
    Error,
    Store,
    get,
    identifier,
    line,
    now,
    project_path,
    put,
    records,
    redact,
    require_public_text,
    required,
    strings,
)
from aek.environment_registry import git
from aek.intelligence_source import tool_environment
from aek.workspace import _checkout_config, digest

TEST = "check-test"
RESULT = "check"
SELF_REPORTED = "self-reported"
RERUN = "re-run-by-aek"  # A third level, independently checked, waits for a separate verifier.
RUNNABLE = {"EXECUTE", "VERIFY", "REVIEW", "RECORD"}
MAX_OUTPUT = 50_000_000
TAIL = 4_000
NEW_APPROVAL = ("This test was approved before AEK recorded the files that steer it. Preview it with aek check set, and "
                "have it approved again")
NO_COMMIT = ("This work was submitted before a test was approved, so AEK does not know which commit it was. Record "
             "rediagnose, then plan and submit it again")
COLOR = re.compile(r"\x1b\[[0-9;]*m")


# The approved test


def _command(value):
    command = strings(value, "Test command")
    if not 1 <= len(command) <= 64 or any(len(part) > 2_000 or "\0" in part for part in command):
        raise Error("Give the test command as a list of 1 to 64 arguments")
    return command


def _expected(value):
    text = line(value, "Expected output")
    if len(text) > 200 or not text.isprintable() or not re.search(r"\w", text):
        raise Error("Give expect as one line of at most 200 characters that the test prints only when it "
                    "really ran and passed, such as '12 passed in'")
    return text


def _environment(value):
    if not isinstance(value, dict) or len(value) > 16 or any(
        not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", name) or not isinstance(text, str) or "\0" in text
        for name, text in value.items()
    ):
        raise Error("Give env as at most 16 uppercase names with text values")
    return value


def project_test(data, where):
    """The project-wide test. Being on main is its approval."""
    try:
        if not isinstance(data, dict) or set(data) - {"command", "expect", "timeout_seconds", "env", "uses_python"}:
            raise Error("it accepts command, expect, timeout_seconds, env and uses_python")
        test = {"command": _command(data.get("command")), "expect": _expected(data.get("expect")),
                "timeout_seconds": _timeout(data), "env": _environment(data.get("env", {})), "locked": {},
                "uses_python": data.get("uses_python", True)}
        if type(test["uses_python"]) is not bool or (not test["uses_python"] and check_sources.starts_python(test["command"])):
            raise Error("uses_python must be true, or false for a command that names no Python program")
    except Error as exc:
        raise Error(f"{where} can't be used: {exc}") from None
    return test


def _timeout(data):
    timeout = data.get("timeout_seconds", 600)
    if type(timeout) is not int or not 1 <= timeout <= 7_200:
        raise Error("timeout_seconds must be a whole number from 1 to 7200")
    return timeout


def _entry(root, commit, path):
    """Git's mode, type and object ID for one file or folder at a commit."""
    project_path(root, path)
    return git(root, "ls-tree", commit, "--", path).partition("\t")[0]


def approve(root, conn, project, key, data, *, approver=None, approval=None):
    """Preview a task's test, or store it when the preview digest is approved."""
    task = _task(conn, project, key)
    if task["stage"] == "COMPLETE":
        raise Error("This task is already complete")
    if set(data) - {"command", "expect", "criteria", "timeout_seconds", "env", "locked", "uses_python"}:
        raise Error("A test accepts command, expect, criteria, timeout_seconds, env, locked and uses_python")
    criteria = strings(data.get("criteria", task["criteria"]), "Covered criteria")
    if not criteria or len(set(criteria)) != len(criteria) or set(criteria) - set(task["criteria"]):
        raise Error("Name distinct acceptance criteria of this task")
    timeout = _timeout(data)
    uses_python = data.get("uses_python", True)
    if type(uses_python) is not bool:
        raise Error("uses_python must be true or false")
    head = version(root)["commit"]
    locked = {}
    for path in strings(data.get("locked", []), "Locked paths"):
        locked[path] = _entry(root, head, path)
        if not locked[path]:
            raise Error(f"Locked path is not in the current commit: {path}")
    command, env = _command(data.get("command")), _environment(data.get("env", {}))
    if not uses_python and check_sources.starts_python(command):
        raise Error("This command names a Python program, so uses_python cannot be false")
    files = check_sources.tree(root, head)
    previous = get(conn, TEST, key)
    preview = {
        "id": key, "command": command, "expect": _expected(data.get("expect")),
        "criteria": criteria,
        "timeout_seconds": timeout, "env": env, "locked": locked, "uses_python": uses_python,
        "approved_commit": head,
        "steering": check_sources.steering(root, head, files, {"command": command, "env": env, "locked": locked}),
        "replaces": previous["approval"] if previous else None,
    }
    require_public_text(preview, "Test")
    token = digest(preview)
    if approval is None:
        return preview | {"state": "preview", "digest": token,
                          "not_locked": check_sources.not_locked(files, command, locked)}
    if approval != token:
        raise Error("Approve the digest from a fresh preview of this exact test")
    history = previous["history"] + [{
        name: previous[name] for name in ("approval", "command", "expect", "approved_by", "approved_at")
    } | {"uses_python": previous.get("uses_python", True)}] if previous else []
    return put(conn, TEST, key, preview | {
        "approval": token, "approved_by": line(approver, "Approver"), "approved_at": now(),
        "approved_in_stage": task["stage"], "history": history,
    }, replace=True)


# What a result belongs to


def _task(conn, project, key):
    task = required(conn, "workflow", identifier(key))
    if (task.get("contract") or task).get("project", project) != project:
        raise Error("Select a task belonging to this project")
    return task


def version(root):
    """The commit checked out here, and whether anything differs from it."""
    if Path(git(root, "rev-parse", "--show-toplevel").strip()).resolve() != root.resolve():
        raise Error("Run checks from the Git worktree root")
    head = git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}", accepted=(0, 1)).strip()
    if not head:
        raise Error("Checks need at least one commit")
    status = git(root, "status", "--porcelain", "--untracked-files=normal")
    return {"commit": head, "clean": not status}


def _binding(task):
    """The plan and attempt a result counts for. An equal plan in a later attempt is a new one."""
    stage = task["stage"]
    if stage == "BLOCKED":
        stage = task["history"][-1]["evidence"]["resume_to"]
    event = next((row for row in reversed(task["history"]) if row["event"] == "plan"), None)
    if stage not in RUNNABLE | {"MODULE_COMPLETE", "COMPLETE"} or not event or not task.get("plan"):
        return None
    contract = task.get("contract")
    return {
        "module": contract["modules"][contract["index"]] if contract else None,
        "plan": digest(task["plan"]), "plan_event": digest(event),
        "attempt": task["attempt"] + (stage == "EXECUTE"),
    }


def _plan_applies(root, conn, task):
    if not task["change"]:
        return True
    from aek.workflow import openspec_fingerprint

    approved = get(conn, "plan", task["change"])
    try:
        current = openspec_fingerprint(root, task["change"])
    except (Error, OSError):
        return False
    return bool(approved) and approved["fingerprint"] == current == task["plan"]["fingerprint"]


def submitted_commit(task):
    """The commit named when this plan's work was submitted. Older records name none."""
    for entry in reversed(task["history"]):
        if entry["event"] in {"execute", "submit"}:
            return entry["evidence"].get("commit")
        if entry["event"] == "plan":
            return None
    return None


def submitted_without_commit(task):
    """Whether work was handed in before a test was approved, so that no commit was recorded for it."""
    stage = task["stage"]
    if stage == "BLOCKED":
        stage = task["history"][-1]["evidence"]["resume_to"]
    return stage in {"VERIFY", "REVIEW", "RECORD"} and not submitted_commit(task)


def _outdated(root, conn, task, test, row, here):
    """Every reason a stored result no longer counts."""
    bound = _binding(task)
    reasons = []
    if bound is None:
        reasons.append("the task went back to planning")
    elif row["binding"] != bound or not _plan_applies(root, conn, task):
        reasons.append("the plan or attempt changed")
    if row["approval"] != test["approval"]:
        reasons.append("the approved test changed")
    elsewhere = row["commit"] != here["commit"] and row["commit"] == submitted_commit(task)
    if row["commit"] != here["commit"] and not elsewhere:
        reasons.append("the commit changed")
    elif not elsewhere and not here["clean"]:
        reasons.append("the checkout has uncommitted changes")
    if (named := submitted_commit(task)) and named != row["commit"]:
        reasons.append(f"the task submitted commit {named[:12]}")
    if gate(conn, task) and submitted_without_commit(task):
        reasons.append("the work was submitted before a test was approved")
    if elsewhere:
        code = row["commit"][:12]
        applies = "" if reasons else f". The result applies in a copy that has {code} checked out, such as the verifier's copy"
        reasons.append(f"this checkout is on {here['commit'][:12]} and not on the submitted {code}{applies}")
    return reasons


def _results(conn, key):
    return sorted((row for row in records(conn, RESULT) if row["task"] == key), key=lambda row: int(row["id"]))


def _current(root, conn, task, test):
    """The newest result that still applies, and what stops it from proving a pass."""
    again = f"Run aek check run {task['id']}"
    here = _here(root, conn, task)
    if not here["clean"]:
        return None, f"Uncommitted changes are not covered by any check. Commit them. {again}"
    if "steering" not in test:
        return None, NEW_APPROVAL
    if submitted_without_commit(task):
        return None, NO_COMMIT
    named = submitted_commit(task)
    if named and named != here["commit"]:
        return None, (f"The commit changed after the work was submitted. This task submitted commit {named[:12]}. Check it "
                      "out again, or record rediagnose, then plan and submit the new commit")
    reasons = []
    for row in reversed(_results(conn, task["id"])):
        outdated = _outdated(root, conn, task, test, row, here)
        if outdated:
            reasons = reasons or [row["id"], " and ".join(outdated)]
        elif row["passed"]:
            return row, None
        else:
            return row, (f"AEK ran the approved test on this commit and it did not pass (check {row['id']}, "
                         f"{row['outcome']}). Record the failure and return to diagnosis")
    if reasons:
        return None, f"Check {reasons[0]} no longer counts because {reasons[1]}. {again}"
    return None, f"AEK has not run the approved test for this task. {again}"


def _here(root, conn, task):
    """This checkout's version. The commit that aek merge made from the submitted one counts as that one."""
    from aek import merge

    here, named = version(root), submitted_commit(task)
    if named and merge.made_from(conn, task["id"], here["commit"]) == named:
        here["commit"] = named
    return here


# How workflow steps use results


def gate(conn, task):
    """The approved test that applies now. Work before the implementation has nothing to test."""
    test = get(conn, TEST, task["id"])
    modules = (task.get("contract") or {}).get("modules", ())
    if test and "implementation" in modules and task["contract"]["index"] < modules.index("implementation"):
        return None
    return test


def submitted(root, conn, task):
    """Name the commit being submitted, so uncommitted work is caught before verification."""
    if not gate(conn, task) and not task.get("small_job"):
        return {}
    here = version(root)
    if not here["clean"]:
        raise Error("This task has an approved test. Commit the change before submitting it" if gate(conn, task) else
                    "Commit the change before submitting a small job, so that AEK can measure it")
    return {"commit": here["commit"]}


def tree_of(root, commit):
    """Git's ID for exactly these files. Commits with the same files share it."""
    return git(root, "rev-parse", "--verify", "--quiet", f"{commit}^{{tree}}", accepted=(0, 1, 128)).strip() or commit


def _failures(root, conn, task, row):
    """Failed runs of this test on the same files, also under another commit, plan or attempt."""
    failed = [other["commit"] for other in _results(conn, task["id"])
              if not other["passed"] and other["approval"] == row["approval"]]
    trees = {commit: tree_of(root, commit) for commit in {*failed, row["commit"]}}
    return sum(trees[commit] == trees[row["commit"]] for commit in failed)


def proof(root, conn, task, results):
    """Label each criterion. Refuse a pass that AEK's own run does not support."""
    if any("proof" in result for result in results.values()):
        raise Error("AEK sets the proof level. Remove proof from the results")
    labels = {criterion: {"level": SELF_REPORTED} for criterion in results}
    test = gate(conn, task)
    if not test:
        return labels
    row, problem = _current(root, conn, task, test)
    if problem and any(results[criterion]["passed"] for criterion in test["criteria"]):
        raise Error(problem)
    if row is None:
        return labels
    failures = _failures(root, conn, task, row) if row["passed"] else 0
    for criterion in test["criteria"]:
        if results[criterion]["passed"] == row["passed"]:
            labels[criterion] = {"level": RERUN, "check": row["id"], "commit": row["commit"]}
            if failures:
                labels[criterion]["failed_runs_on_this_code"] = failures
    return labels


def require_verified(root, conn, task):
    """Accepting or recording needs the same commit that verification covered."""
    test = gate(conn, task)
    if not test:
        return
    row, problem = _current(root, conn, task, test)
    if problem:
        raise Error(problem)
    verified = next(entry for entry in reversed(task["history"]) if entry["event"] == "verify")
    labels = verified["evidence"].get("proof", {}).values()
    covered = [required(conn, RESULT, label["check"]) for label in labels if "check" in label]
    if not any(old["commit"] == row["commit"] and old["approval"] == row["approval"] for old in covered):
        raise Error("The code or the approved test changed after verification. Use rediagnose to verify it again")


def summary(root, conn, task):
    """What a resumed session needs to know about the approved test."""
    test = gate(conn, task)
    if not test:
        return None
    result = {name: test[name] for name in ("command", "expect", "criteria", "approved_by", "approved_at")}
    result["uses_python"] = test.get("uses_python", True)
    try:
        row, problem = _current(root, conn, task, test)
    except (Error, OSError) as exc:
        row, problem = None, redact(str(exc))
    return result | {"latest_check": row["id"] if row else None, "problem": problem}


# The run itself


def _checkouts(root):
    rows = git(root, "worktree", "list", "--porcelain", "-z").split("\0")
    return [Path(row[9:]).resolve() for row in rows if row.startswith("worktree ")]


def _inside(path, folders):
    return any(path.resolve().is_relative_to(folder) for folder in folders)


def _copy(root, commit, copy, files):
    """Check out one commit, byte for byte, in a new repository that shares objects and nothing else."""
    where = ("rev-parse", "--path-format=absolute", "--git-path")
    copy.mkdir()
    kind = git(root, "rev-parse", "--show-object-format").strip()
    git(copy, "init", "--quiet", "--template=", f"--object-format={kind}")
    info = copy / ".git/objects/info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "alternates").write_text(git(root, *where, "objects").strip() + "\n", encoding="utf-8", newline="\n")
    shallow = Path(git(root, *where, "shallow").strip())
    if shallow.is_file():
        shutil.copyfile(shallow, copy / ".git/shallow")
    # These attributes come before the project's own, so no setting changes line endings or any other content.
    (copy / ".git/info").mkdir(exist_ok=True)
    (copy / ".git/info/attributes").write_text("* -text -ident !filter !working-tree-encoding\n", encoding="utf-8")
    filters = [*_checkout_config(root), "-c", "core.autocrlf=false"]
    git(copy, *filters, "checkout", "--quiet", "--detach", commit, timeout=300)
    if (git(copy, "rev-parse", "HEAD").strip() != commit
            or git(copy, *filters, "status", "--porcelain", "--ignored", "--untracked-files=all", timeout=120)):
        raise Error("Git could not make an exact copy of this commit")
    check_sources.exact_bytes(copy, files)


def _program(name, copy, checkouts, path):
    """Find the program without using one that a checkout put on the PATH."""
    if "/" in name or "\\" in name:
        found = Path(name) if Path(name).is_absolute() else project_path(copy, name.removeprefix("./"))
        if found.is_file():
            return found
    elif (match := shutil.which(name, path=path)) and not _inside(Path(match).parent, checkouts):
        return Path(match).absolute()
    raise Error(f"Test program not found outside the checkout: {name}")


def _imports_checkout(program, checkouts):
    """Detect a Python environment that would load the project from a checkout, not from the copy."""
    prefix = program.parent.parent
    if not (program.name.startswith("py") or (prefix / "pyvenv.cfg").is_file()):
        return False
    sites = [*prefix.glob("lib/python*/*-packages"), prefix / "Lib/site-packages"]
    if not (prefix / "pyvenv.cfg").is_file():
        sites += [program.parent / "Lib/site-packages", *Path.home().glob(".local/lib/python*/site-packages"),
                  *Path.home().glob("AppData/Roaming/Python/Python*/site-packages")]
    for site in sites:
        for file in (*site.glob("*.pth"), *site.glob("*.dist-info/direct_url.json")):
            try:
                text = file.read_text(encoding="utf-8")
                if file.suffix == ".json":
                    source = json.loads(text)
                    lines = [url2pathname(urlsplit(source["url"]).path)] if "dir_info" in source else []
                else:
                    lines = [row for row in text.splitlines() if not row.startswith(("import ", "import\t", "#"))]
                if any(Path(row).is_absolute() and _inside(Path(row), checkouts) for row in lines):
                    return True
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return False


def _stop(child):
    """Stop the program and anything it left running in its process group."""
    if os.name == "nt":
        if child.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(child.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    else:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    child.wait()


def _execute(argv, copy, environment, timeout, log):
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    outcome = None
    with log.open("wb") as output:
        started = time.monotonic()
        try:
            child = subprocess.Popen(argv, cwd=copy, env=environment, stdin=subprocess.DEVNULL,
                                     stdout=output, stderr=subprocess.STDOUT, **group)
        except OSError as exc:
            raise Error(f"The test program could not start ({exc.strerror})") from None
        try:
            while outcome is None:
                try:
                    outcome = "passed" if child.wait(timeout=0.1) == 0 else "failed"
                except subprocess.TimeoutExpired:
                    if time.monotonic() - started > timeout:
                        outcome = "timed-out"
                    elif log.stat().st_size > MAX_OUTPUT:
                        outcome = "too-much-output"
        finally:
            seconds = round(time.monotonic() - started, 2)
            _stop(child)
    return {
        "outcome": outcome, "passed": outcome == "passed", "seconds": seconds,
        "exit_code": child.returncode if outcome in {"passed", "failed"} else None,
    }


def _printed(log, expect):
    """Whether one line shows the expected text on its own, so "1 passed" is not found in "11 passed"."""
    wanted = re.compile(rf"(?<!\w){re.escape(expect)}(?!\w)")
    with log.open(encoding="utf-8", errors="replace") as handle:
        return any(wanted.search(COLOR.sub("", row)) for row in handle)


def _output(log):
    with log.open("rb") as handle:
        sha256 = hashlib.file_digest(handle, "sha256").hexdigest()
        size = handle.tell()
        handle.seek(max(0, size - TAIL))
        tail = redact(handle.read().decode("utf-8", errors="replace"))
    try:
        require_public_text(tail, "Output")
    except Error:
        tail = "[Hidden because it may contain a credential]"
    return {"bytes": size, "sha256": sha256, "tail": tail}


def perform(root, commit, test, files, approved):
    """Run a test on a clean copy of one commit. Returns the program and what happened."""
    checkouts = _checkouts(root)
    environment = tool_environment()
    environment["PATH"] = os.pathsep.join(
        entry for entry in environment.get("PATH", "").split(os.pathsep)
        if Path(entry).is_absolute() and not _inside(Path(entry), checkouts)
    )
    with tempfile.TemporaryDirectory(prefix="aek-check-", ignore_cleanup_errors=True) as scratch:
        copy, log = Path(scratch).resolve() / "copy", Path(scratch) / "output.log"
        _copy(root, commit, copy, files)
        watch = check_sources.Watch(copy.parent, copy, files, approved)
        chosen = {name: value.replace("{copy}", str(copy)) for name, value in test["env"].items()}
        environment = watch.environment(environment, chosen)
        program = _program(test["command"][0], copy, checkouts, environment["PATH"])
        if "PYTHONPATH" not in test["env"] and _imports_checkout(program, checkouts):
            raise Error("This Python environment loads the project from a checkout, so it would not test the copy. "
                        "Use a command that installs from the copy, such as uv run, or set PYTHONPATH in env")
        result = _execute([str(program), *test["command"][1:]], copy, environment, test["timeout_seconds"], log)
        watch.require_inside(program, result["passed"], test.get("uses_python", True))
        if result["passed"] and not _printed(log, test["expect"]):
            # A program can exit with 0 without testing anything, for example when every test is skipped.
            result |= {"outcome": "expected-output-missing", "passed": False}
        result["output"] = _output(log)
    return program, result


def run(root, project, key, revision="HEAD", *, main=None):
    """Run the approved test on one commit and store what happened, pass or fail.

    Steering files that are the same on main came in through a merge of their own, so a merge passes main here.
    """
    store = Store(root)
    with store.transaction(write=False) as conn:
        task = _task(conn, project, key)
        test = get(conn, TEST, key)
        binding = _binding(task)
    if test is None:
        raise Error(f"Approve a test for this task first. See aek check set {key}")
    if task["stage"] not in RUNNABLE | {"MODULE_COMPLETE", "COMPLETE"}:
        raise Error(f"Plan the work before running its test. This task is in {task['stage']}")
    commit = git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{revision}^{{commit}}",
                 accepted=(0, 1, 128)).strip()
    if not commit:
        raise Error("That commit is not in this repository")
    for path, entry in test["locked"].items():
        if _entry(root, commit, path) != entry:
            raise Error(f"{path} differs from the approved version in this commit. Restore it, "
                        "or have the test approved again")
    if "steering" not in test:
        raise Error(NEW_APPROVAL)
    if not git(root, "rev-parse", "--verify", "--quiet", f"{test['approved_commit']}^{{commit}}", accepted=(0, 1, 128)):
        raise Error("The commit this test was approved on is gone. Preview the test and have it approved again")
    files, approved = check_sources.tree(root, commit), check_sources.tree(root, test["approved_commit"])
    before, after = test["steering"], check_sources.steering(root, commit, files, test, approved)
    if main:
        ours = check_sources.tree(root, main)
        before, after = ({path: entry for path, entry in side.items() if files.get(path) != ours.get(path)}
                         for side in (before, after))
    changes = check_sources.steering_changes(before, after)
    if changes:
        more = f" and {len(changes) - 5} more" if len(changes) > 5 else ""
        raise Error(f"Files that steer the tests were added, changed or removed since approval: {', '.join(changes[:5])}"
                    f"{more}. Restore them, or have the test approved again")
    started = now()
    program, result = perform(root, commit, test, files, approved)
    with store.transaction() as conn:
        number = str(max((int(row["id"]) for row in records(conn, RESULT)), default=0) + 1)
        row = put(conn, RESULT, number, {
            "id": number, "task": key, "level": RERUN, "commit": commit, "tree": tree_of(root, commit),
            "command": test["command"],
            "expect": test["expect"],
            "approval": test["approval"], "binding": binding, **result, "started_at": started, "finished_at": now(),
            "host": {"os": platform.system().lower(), "machine": platform.machine(), "program": str(program)},
        })
        return _describe(root, conn, _task(conn, project, key), row)


def _describe(root, conn, task, row):
    reasons = _outdated(root, conn, task, required(conn, TEST, task["id"]), row, _here(root, conn, task))
    return row | {"counts_now": row["passed"] and not reasons, "outdated_because": reasons}


def show(root, project, conn, key, number=None):
    task = _task(conn, project, key)
    test = get(conn, TEST, key)
    if number is not None:
        row = required(conn, RESULT, identifier(number))
        if row["task"] != key:
            raise Error("That check belongs to another task")
        return _describe(root, conn, task, row)
    rows = [_describe(root, conn, task, row) for row in reversed(_results(conn, key)[-10:])]
    fields = ("id", "level", "outcome", "exit_code", "commit", "finished_at", "counts_now", "outdated_because")
    return {"task": key, "stage": task["stage"], "test": test,
            "checks": [{name: row[name] for name in fields} for row in rows]}


# Command line


def add_parsers(commands, data_arg):
    group = commands.add_parser("check", help="Run a task's approved test on a clean copy of one commit")
    actions = group.add_subparsers(dest="action", required=True)
    choose = data_arg(actions.add_parser("set", help="Preview or approve the test for a task"), required=True)
    choose.add_argument("key")
    choose.add_argument("--approve", metavar="DIGEST")
    choose.add_argument("--approved-by")
    start = actions.add_parser("run", help="Run the approved test and store the result")
    start.add_argument("key")
    start.add_argument("--commit", default="HEAD", help="Commit to test (default: HEAD)")
    display = actions.add_parser("show", help="Show the approved test and which results still count")
    display.add_argument("key")
    display.add_argument("--id", dest="number", help="Show one full result")


def _terminated(*_):
    raise SystemExit(143)


def command(root, project, args, data):
    if args.action == "run":
        # A host tool may end a long command. Unwind, so the test program and the copy go too.
        signal.signal(signal.SIGTERM, _terminated)
        return run(root, project, args.key, args.commit)
    with Store(root).transaction(write=args.action == "set") as conn:
        if args.action == "show":
            return show(root, project, conn, args.key, args.number)
        return approve(root, conn, project, args.key, data, approver=args.approved_by, approval=args.approve)
