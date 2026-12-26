import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from plans import owner_approves

from aek import checks, knowledge, workflow, workflow_continuity
from aek.cli import main
from aek.core import Error, get, put, required

CRITERIA = ["adds", "documented"]
GOOD = "def add(a, b):\n    return a + b\n"
BROKEN = "def add(a, b):\n    return a - b\n"
TEST = "import sys\nsys.path.insert(0, 'src')\nfrom calc import add\nassert add(2, 2) == 4 and add(2, 3) == 5\nprint('ok')\n"


def _git(root, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=root, check=True, capture_output=True, text=True,
    ).stdout.strip()


def _commit(root, files, message="change"):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--allow-empty", "-m", message)
    return _git(root, "rev-parse", "HEAD")


@pytest.fixture
def repo(project):
    root, store = project
    _git(root, "init", "-q")
    _commit(root, {"src/calc.py": BROKEN, "tests/check.py": TEST})
    with store.transaction() as conn:
        workflow.create(conn, "task", "Add numbers", CRITERIA, {}, project="sample")
    return root, store


def _step(repo, event, evidence, key="task"):
    root, store = repo
    with store.transaction() as conn:
        return workflow.advance(conn, root, key, event, evidence)


def _plan(repo, attempt=1):
    if attempt == 1:
        _step(repo, "understand", {"scope": "calc"})
    _step(repo, "diagnose", {
        "observation": "wrong sum", "hypothesis": f"sign {attempt}", "experiment": f"run {attempt}",
        "result": "mismatch", "evidence": f"log-{attempt}",
    })
    _step(repo, "plan", {"steps": ["fix the sign"], "revision_reason": "new evidence"})
    with repo[1].transaction() as conn:
        owner_approves(repo[0], conn, "task")


def _approve(repo, key="task", **data):
    root, store = repo
    data = {"command": [sys.executable, "tests/check.py"], "expect": "ok", "criteria": ["adds"]} | data
    with store.transaction() as conn:
        preview = checks.approve(root, conn, "sample", key, data)
        return checks.approve(
            root, conn, "sample", key, data, approver="Aditya", approval=preview["digest"],
        )


def _run(repo, commit="HEAD", key="task"):
    return checks.run(repo[0], "sample", key, commit)


def _claim(repo, adds=True, **extra):
    return _step(repo, "verify", {"results": {
        "adds": {"passed": adds, "evidence": "All tests passed"} | extra,
        "documented": {"passed": True, "evidence": "README section"},
    }})


def _ready(repo, code=GOOD, **data):
    _plan(repo)
    _approve(repo, **data)
    commit = _commit(repo[0], {"src/calc.py": code})
    _step(repo, "execute", {"summary": "Fixed"})
    return commit


def test_broken_result_with_tests_passed_is_refused(repo):
    commit = _ready(repo, BROKEN)
    with pytest.raises(Error, match="has not run the approved test"):
        _claim(repo)
    result = _run(repo)
    assert (result["passed"], result["outcome"], result["exit_code"], result["commit"]) == (False, "failed", 1, commit)
    assert "AssertionError" in result["output"]["tail"]
    with pytest.raises(Error, match=r"did not pass \(check 1, failed\)"):
        _claim(repo)
    task = _claim(repo, adds=False)
    assert task["stage"] == "DIAGNOSE_OR_RESEARCH"
    assert task["history"][-1]["evidence"]["proof"]["adds"] == {
        "level": "re-run-by-aek", "check": "1", "commit": commit,
    }


def test_passing_result_labels_only_the_criteria_it_covers(repo):
    commit = _ready(repo)
    result = _run(repo)
    assert result["counts_now"] and result["level"] == "re-run-by-aek" and result["output"]["tail"].strip() == "ok"
    task = _claim(repo)
    assert task["stage"] == "REVIEW"
    assert task["history"][-1]["evidence"]["proof"] == {
        "adds": {"level": "re-run-by-aek", "check": "1", "commit": commit},
        "documented": {"level": "self-reported"},
    }


SKIP_ALL = "import pytest\ndef pytest_collection_modifyitems(items):\n    for item in items:\n        item.add_marker(pytest.mark.skip)\n"


@pytest.mark.parametrize("files", [
    {"conftest.py": SKIP_ALL},
    {"pytest.ini": "[pytest]\naddopts = --collect-only\n"},
    {"src/calc.py": "import os\nos._exit(0)\n"},
], ids=["skipped", "only-listed", "quit-early"])
def test_exit_code_zero_without_a_real_pass_is_refused(repo, files):
    _plan(repo)
    _commit(repo[0], files | {"tests/test_calc.py": "from calc import add\ndef test_add():\n    assert add(2, 3) == 5\n"})
    _approve(repo, command=[sys.executable, "-m", "pytest", "-q", "tests"], expect="1 passed in",
             env={"PYTHONPATH": "{copy}/src"}, locked=["tests"])
    _step(repo, "execute", {"summary": "Fixed"})
    result = _run(repo)
    assert (result["outcome"], result["passed"], result["exit_code"]) == ("expected-output-missing", False, 0)
    with pytest.raises(Error, match="did not pass .check 1, expected-output-missing"):
        _claim(repo)
    for name in files:
        (repo[0] / name).unlink()
    _commit(repo[0], {"src/calc.py": GOOD})
    _approve(repo, command=[sys.executable, "-m", "pytest", "-q", "tests"], expect="1 passed in",
             env={"PYTHONPATH": "{copy}/src"}, locked=["tests"])
    assert _run(repo)["passed"]


@pytest.mark.parametrize(("printed", "found"), [
    ("1 passed in 0.1s", True), ("== 1 passed in 0.1s ==", True), ("11 passed in 0.1s", False),
    ("\x1b[32m\x1b[1m1 passed\x1b[0m\x1b[32m in 0.1s\x1b[0m", True), ("1 passed, 1 skipped in 0.1s", False), ("1 passed\nin 0.1s", False), ("", False),
])
def test_expected_output_matches_whole_words_on_one_line(tmp_path, printed, found):
    log = tmp_path / "log"
    log.write_bytes(b"\xff noise\r\n" + printed.encode() + b"\r\n")
    assert checks._printed(log, "1 passed in") is found


def test_failing_exit_code_is_a_failure_even_with_the_expected_output(repo):
    _ready(repo, command=[sys.executable, "-c", "print('ok'); raise SystemExit(3)"])
    result = _run(repo)
    assert (result["outcome"], result["passed"], result["exit_code"]) == ("failed", False, 3)


@pytest.mark.parametrize("fake", ["independently-checked", "re-run-by-aek"])
def test_a_typed_proof_level_is_refused(repo, fake):
    _ready(repo)
    _run(repo)
    with pytest.raises(Error, match="AEK sets the proof level"):
        _claim(repo, proof={"level": fake})


def test_changed_commit_cancels_the_result_until_rerun(repo):
    _ready(repo)
    _run(repo)
    _commit(repo[0], {"src/calc.py": BROKEN})
    with pytest.raises(Error, match="The commit changed after the work was submitted"):
        _claim(repo)
    assert not _run(repo)["passed"]
    fixed = _commit(repo[0], {"src/calc.py": GOOD})
    _step(repo, "rediagnose", {"reason": "The commit changed"})
    _plan(repo, attempt=2)
    _step(repo, "execute", {"summary": "Fixed"})
    with pytest.raises(Error, match="no longer counts because the plan or attempt changed and the commit changed"):
        _claim(repo)
    assert _run(repo)["commit"] == fixed
    assert _claim(repo)["stage"] == "REVIEW"


def test_uncommitted_change_is_neither_tested_nor_accepted(repo):
    root, _ = repo
    _ready(repo)
    (root / "src/calc.py").write_text(BROKEN, encoding="utf-8")
    result = _run(repo)
    assert result["passed"] and not result["counts_now"]
    assert result["outdated_because"] == ["the checkout has uncommitted changes"]
    with pytest.raises(Error, match="Uncommitted changes"):
        _claim(repo)


def test_submitting_uncommitted_work_is_refused(repo):
    root, store = repo
    _plan(repo)
    _approve(repo)
    (root / "new.txt").write_text("x", encoding="utf-8")
    with pytest.raises(Error, match="Commit the change before submitting"):
        _step(repo, "execute", {"summary": "Fixed"})
    with store.transaction(write=False) as conn:
        assert required(conn, "workflow", "task")["stage"] == "EXECUTE"


def test_new_plan_cancels_the_result_even_with_the_same_words_and_commit(repo):
    root, store = repo
    _ready(repo)
    _run(repo)
    _step(repo, "rediagnose", {"reason": "reconsider"})
    with store.transaction(write=False) as conn:
        row = checks.show(root, "sample", conn, "task")["checks"][0]
    assert row["outdated_because"] == ["the task went back to planning"]
    _plan(repo, attempt=2)
    _step(repo, "execute", {"summary": "Same code"})
    with pytest.raises(Error, match="the plan or attempt changed"):
        _claim(repo)
    _run(repo)
    assert _claim(repo)["stage"] == "REVIEW"


def test_same_plan_approved_again_before_submission_cancels_the_result(repo):
    root, store = repo
    _plan(repo)
    _approve(repo)
    _commit(root, {"src/calc.py": GOOD})
    assert _run(repo)["counts_now"]
    _step(repo, "rediagnose", {"reason": "reconsider"})
    _plan(repo, attempt=2)
    with store.transaction(write=False) as conn:
        row = checks.show(root, "sample", conn, "task")["checks"][0]
    assert row["outdated_because"] == ["the plan or attempt changed"]


def test_openspec_edit_cancels_the_result(repo):
    root, store = repo
    base = "openspec/changes/sum"
    files = {f"{base}/{name}.md": f"# {name}\n" for name in ("proposal", "design", "tasks")}
    _commit(root, files | {f"{base}/specs/sum/spec.md": "# Sum\n", "src/calc.py": GOOD})
    with store.transaction() as conn:
        workflow.approve_plan(conn, root, "sum", "Aditya")
        workflow.create(conn, "spec-task", "Add", ["adds"], {}, "sum", project="sample")
    for event, evidence in (
        ("understand", {"scope": "calc"}),
        ("diagnose", dict.fromkeys(("observation", "hypothesis", "experiment", "result", "evidence"), "x")),
        ("plan", {}),
    ):
        _step(repo, event, evidence, "spec-task")
    _approve(repo, "spec-task")
    with store.transaction() as conn:
        owner_approves(root, conn, "spec-task")
    _step(repo, "execute", {"summary": "Done"}, "spec-task")
    assert _run(repo, key="spec-task")["counts_now"]
    (root / base / "design.md").write_text("# other\n", encoding="utf-8")
    with store.transaction() as conn:
        assert "the plan or attempt changed" in checks.show(root, "sample", conn, "spec-task")["checks"][0]["outdated_because"]
        workflow.approve_plan(conn, root, "sum", "Aditya")
    _git(root, "commit", "-qam", "edit spec")
    assert "the plan or attempt changed" in _run(repo, key="spec-task")["outdated_because"]
    with pytest.raises(Error, match="The commit changed after the work was submitted"):
        _step(repo, "verify", {"results": {"adds": {"passed": True, "evidence": "ok"}}}, "spec-task")


def test_recipe_tests_the_implementation_and_not_the_planning(repo):
    root, store = repo
    review = {"disposition": "accepted", "reviewer": "Primary", "evidence": "read"}
    with store.transaction() as conn:
        contract = workflow.modular.create_contract(root, conn, "sample", None, "bug-fixing", {"files": ["src/calc.py"]})
        workflow.create(conn, "recipe", "Add", ["adds"], {}, contract=contract, project="sample")
        knowledge.knowledge(conn, "note", {
            "title": "Sign", "summary": "The sign is wrong", "kind": "finding", "basis": "empirical", "confidence": "high",
            "limitations": "None", "status": "validated", "sources": ["git:src/calc.py"],
        })
    _approve(repo, "recipe")
    claim = {"results": {"adds": {"passed": True, "evidence": "ok"}}}
    for number, module in enumerate(("debugging", "planning", "implementation"), 1):
        _step(repo, "understand", {"scope": "calc"}, "recipe")
        _step(repo, "diagnose", {
            "observation": "x", "hypothesis": module, "experiment": module, "result": module, "evidence": module}, "recipe")
        _step(repo, "plan", {"steps": ["go"]}, "recipe")
        if module == "implementation":
            break
        _step(repo, "submit", {"summary": "ok", "outputs": ["knowledge:note"]}, "recipe")
        assert _step(repo, "verify", claim, "recipe")["stage"] == "REVIEW"
        _step(repo, "review", review, "recipe")
        with store.transaction() as conn:
            knowledge.handoff(conn, f"h-{number}", {"task_id": "recipe", "objective": "Add", "next_action": "Next"},
                              root=root, project="sample")
        _step(repo, "record", {"handoff": f"h-{number}", "summary": "ok"}, "recipe")
        _step(repo, "next", {}, "recipe")
    with store.transaction() as conn:
        owner_approves(root, conn, "recipe")
    done = {"summary": "ok", "outputs": ["knowledge:note"]}
    (root / "src/calc.py").write_text(GOOD, encoding="utf-8", newline="\n")
    with pytest.raises(Error, match="Commit the change"):
        _step(repo, "execute", done, "recipe")
    commit = _commit(root, {})
    assert _step(repo, "execute", done, "recipe")["history"][-1]["evidence"]["commit"] == commit
    with pytest.raises(Error, match="has not run the approved test"):
        _step(repo, "verify", claim, "recipe")
    assert _run(repo, key="recipe")["counts_now"]
    assert _step(repo, "verify", claim, "recipe")["history"][-1]["evidence"]["proof"]["adds"]["level"] == "re-run-by-aek"


def test_changed_test_needs_approval_and_cancels_the_result(repo):
    root, store = repo
    _ready(repo)
    _run(repo)
    weaker = {"command": [sys.executable, "-c", "print('ok')"], "expect": "ok", "criteria": ["adds"]}
    with store.transaction() as conn:
        checks.approve(root, conn, "sample", "task", weaker)
        with pytest.raises(Error, match="fresh preview"):
            checks.approve(root, conn, "sample", "task", weaker, approver="x", approval="0" * 64)
        with pytest.raises(Error, match="Approver"):
            preview = checks.approve(root, conn, "sample", "task", weaker)
            checks.approve(root, conn, "sample", "task", weaker, approval=preview["digest"])
        assert get(conn, checks.TEST, "task")["command"][1] == "tests/check.py"
    replaced = _approve(repo, timeout_seconds=30)
    assert [row["approved_by"] for row in replaced["history"]] == ["Aditya"]
    assert replaced["approved_in_stage"] == "VERIFY"
    with pytest.raises(Error, match="the approved test changed"):
        _claim(repo)


def test_locked_test_file_cannot_be_weakened(repo):
    _plan(repo)
    _approve(repo, locked=["tests/check.py", "tests"])
    _commit(repo[0], {"tests/check.py": "print('ok')\n"})
    with pytest.raises(Error, match="tests/check.py differs from the approved version"):
        _run(repo)
    _commit(repo[0], {"tests/check.py": TEST, "src/calc.py": GOOD})
    assert _run(repo)["passed"]
    with pytest.raises(Error, match="not in the current commit"):
        _approve(repo, locked=["tests/missing.py"])


def test_review_and_record_need_the_verified_commit(repo):
    root, store = repo
    review = {"disposition": "accepted", "reviewer": "Primary", "evidence": "read the diff"}
    _ready(repo)
    _run(repo)
    _claim(repo)
    _commit(root, {"src/calc.py": GOOD + "# later\n"})
    for _ in range(2):
        with pytest.raises(Error, match="The commit changed after"):
            _step(repo, "review", review)
        assert not _run(repo)["counts_now"]
    _step(repo, "rediagnose", {"reason": "code moved"})
    _plan(repo, attempt=2)
    _step(repo, "execute", {"summary": "Same"})
    _run(repo)
    _claim(repo)
    _step(repo, "review", review)
    with store.transaction() as conn:
        knowledge.handoff(conn, "done", {"task_id": "task", "objective": "Add", "next_action": "None"})
    record = {"handoff": "done", "summary": "Done"}
    head = _git(root, "rev-parse", "HEAD")
    _commit(root, {"src/calc.py": BROKEN})
    with pytest.raises(Error, match="The commit changed after"):
        _step(repo, "record", record)
    _git(root, "reset", "-q", "--hard", head)
    assert _step(repo, "record", record)["stage"] == "COMPLETE"


def test_a_test_swapped_after_verification_needs_a_new_verification(repo):
    review = {"disposition": "accepted", "reviewer": "Primary", "evidence": "read the diff"}
    _ready(repo)
    _run(repo)
    _claim(repo)
    _approve(repo, command=[sys.executable, "-c", "print('hi')"], expect="hi")
    assert _run(repo)["counts_now"]
    with pytest.raises(Error, match="approved test changed after verification"):
        _step(repo, "review", review)


def test_older_records_and_tasks_without_a_test_still_work(repo):
    root, store = repo
    _plan(repo)
    _step(repo, "execute", {"summary": "Fixed"})
    task = _claim(repo)
    assert {row["level"] for row in task["history"][-1]["evidence"]["proof"].values()} == {"self-reported"}
    del task["history"][-1]["evidence"]["proof"]
    with store.transaction() as conn:
        put(conn, "workflow", "task", task, replace=True)
        view = workflow_continuity.resume(root, conn, "sample", task)
        assert view["verification"]["proof"] == {name: {"level": "self-reported"} for name in CRITERIA}
        assert view["approved_test"] is None
        assert checks.show(root, "sample", conn, "task")["checks"] == []
    assert _step(repo, "review", {
        "disposition": "accepted", "reviewer": "Primary", "evidence": "read",
    })["stage"] == "RECORD"


def test_resume_reports_a_missing_or_outdated_check(repo):
    root, store = repo
    _ready(repo)

    def problem():
        with store.transaction(write=False) as conn:
            view = workflow_continuity.resume(root, conn, "sample", required(conn, "workflow", "task"))
        found = view["approved_test"]["problem"]
        assert (found in view["checks_to_resolve"]) == bool(found)
        return found

    assert "has not run" in problem()
    _run(repo)
    assert problem() is None
    _commit(root, {"note.txt": "x"})
    assert "The commit changed" in problem()


def test_copy_holds_only_the_commit_and_leaves_the_checkout_alone(repo):
    root, _ = repo
    probe = (
        "import json, os, pathlib, subprocess\n"
        "names = sorted(p.as_posix() for p in pathlib.Path('.').rglob('*') if p.is_file() and '.git/' not in p.as_posix())\n"
        "remotes = subprocess.run(['git', 'remote'], capture_output=True, text=True).stdout\n"
        "pathlib.Path('src/calc.py').write_text('damaged')\n"
        "subprocess.run(['git', 'update-ref', '-d', 'refs/heads/keep'])\n"
        "print(json.dumps([os.getcwd(), names, remotes, os.environ.get('AEK_SECRET_PROBE'), os.environ.get('MODE')]))\n"
    )
    _plan(repo)
    commit = _commit(root, {"probe.py": probe, "src/calc.py": GOOD, ".gitignore": "ignored.txt\n"})
    _git(root, "branch", "keep")
    (root / "ignored.txt").write_text("local", encoding="utf-8")
    (root / "untracked.txt").write_text("local", encoding="utf-8")
    before = _git(root, "for-each-ref"), _git(root, "status", "--porcelain"), _git(root, "worktree", "list")
    _approve(repo, command=[sys.executable, "probe.py"], env={"MODE": "{copy}/x"}, expect="probe.py")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("AEK_SECRET_PROBE", "leak")
        result = _run(repo, commit[:12])
    place, names, remotes, secret, mode = json.loads(result["output"]["tail"])
    assert result["commit"] == commit and result["passed"]
    assert "ignored.txt" not in names and "untracked.txt" not in names and "probe.py" in names
    assert not any(name.startswith(".aek/local/state") for name in names)
    assert (remotes, secret, mode) == ("", None, f"{place}/x")
    assert not os.path.exists(place) and (root / "src/calc.py").read_text() == GOOD
    assert before == (_git(root, "for-each-ref"), _git(root, "status", "--porcelain"), _git(root, "worktree", "list"))


def test_commit_from_another_worktree_is_tested(repo, tmp_path):
    root, _ = repo
    _plan(repo)
    _approve(repo)
    _git(root, "worktree", "add", "-q", "-b", "builder", str(tmp_path / "builder"))
    commit = _commit(tmp_path / "builder", {"src/calc.py": GOOD})
    result = _run(repo, commit)
    assert result["passed"] and result["outdated_because"] == ["the commit changed"]
    assert not _run(repo)["passed"]


def test_time_limit_stops_the_whole_program(repo, tmp_path):
    beat = tmp_path / "beat"
    child = f"import time, pathlib\nwhile True:\n    pathlib.Path({str(beat)!r}).write_text(str(time.time()))\n    time.sleep(.05)\n"
    _plan(repo)
    _commit(repo[0], {"child.py": child, "slow.py": (
        "import subprocess, sys, time\nsubprocess.Popen([sys.executable, 'child.py'])\ntime.sleep(60)\n")})
    _approve(repo, command=[sys.executable, "slow.py"], timeout_seconds=2)
    result = _run(repo)
    assert (result["outcome"], result["passed"], result["exit_code"]) == ("timed-out", False, None)
    last = beat.read_text()
    time.sleep(0.4)
    assert beat.read_text() == last


@pytest.mark.skipif(os.name == "nt", reason="Windows ends a process without a signal it can handle")
def test_ending_the_command_ends_the_test_and_stores_nothing(repo, tmp_path):
    root, store = repo
    scratch, beat = tmp_path / "scratch", tmp_path / "beat"
    scratch.mkdir()
    _plan(repo)
    _approve(repo, command=[sys.executable, "-c", (
        f"import time, pathlib\nwhile True:\n    pathlib.Path({str(beat)!r}).write_text(str(time.time()))\n    time.sleep(.05)")])
    child = subprocess.Popen([sys.executable, "-m", "aek", "--root", str(root), "check", "run", "task"],
                             env=os.environ | {"TMPDIR": str(scratch)})
    deadline = time.monotonic() + 20
    while not beat.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    child.terminate()
    assert child.wait(timeout=20) == 143
    last = beat.read_text()
    time.sleep(0.4)
    assert beat.read_text() == last and not list(scratch.iterdir())
    with store.transaction(write=False) as conn:
        assert checks.show(root, "sample", conn, "task")["checks"] == []


def test_output_is_bounded_hashed_and_redacted(repo):
    _plan(repo)
    _commit(repo[0], {"loud.py": "print('x' * 20000)\nprint('token=abcd' + 'efgh1234')\n"})
    _approve(repo, command=[sys.executable, "loud.py"])
    output = _run(repo)["output"]
    assert output["bytes"] > 20_000 and len(output["sha256"]) == 64 and len(output["tail"]) <= 4_000
    assert "abcdefgh1234" not in output["tail"] and "[REDACTED]" in output["tail"]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(checks, "MAX_OUTPUT", 1_000)
        _commit(repo[0], {"loud.py": "import time\nprint('x' * 20000, flush=True)\ntime.sleep(60)\n"})
        assert _run(repo)["outcome"] == "too-much-output"


def test_passing_after_failures_on_one_commit_is_visible(repo, tmp_path):
    flag = tmp_path / "flag"
    _ready(repo, command=[sys.executable, "-c", f"import pathlib,sys; print('ok'); sys.exit(not pathlib.Path({str(flag)!r}).exists())"])
    assert not _run(repo)["passed"]
    flag.touch()
    _run(repo)
    assert _claim(repo)["history"][-1]["evidence"]["proof"]["adds"]["failed_runs_on_this_code"] == 1


@pytest.mark.parametrize("name", ["direct_url", "pth"])
def test_environment_that_loads_the_checkout_is_refused(repo, tmp_path, name):
    root, _ = repo
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(tmp_path / "venv")], check=True)
    python = next(path for path in (tmp_path / "venv/bin/python", tmp_path / "venv/Scripts/python.exe") if path.exists())
    site = next((tmp_path / "venv").rglob("site-packages"))
    if name == "pth":
        (site / "calc.pth").write_text(str(root / "src") + "\n", encoding="utf-8")
    else:
        (site / "calc-1.dist-info").mkdir()
        (site / "calc-1.dist-info/direct_url.json").write_text(
            json.dumps({"url": root.as_uri(), "dir_info": {"editable": True}}), encoding="utf-8")
    command = [str(python), "-c", "import calc; assert calc.add(2, 3) == 5; print('ok')"]
    _commit(root, {"src/calc.py": BROKEN})
    _plan(repo)
    _approve(repo, command=command)
    with pytest.raises(Error, match="loads the project from a checkout"):
        _run(repo)
    _approve(repo, command=command, env={"PYTHONPATH": "{copy}/src"})
    good = _commit(root, {"src/calc.py": GOOD})
    _commit(root, {"src/calc.py": BROKEN})
    assert _run(repo, good)["passed"] and not _run(repo)["passed"]


def test_program_planted_in_the_checkout_is_not_used(repo, monkeypatch):
    root, _ = repo
    tools = root / ".venv/bin"
    tools.mkdir(parents=True)
    for name in ("fake-test", "fake-test.bat"):
        (tools / name).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (tools / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}{os.pathsep}{os.environ['PATH']}")
    _plan(repo)
    _approve(repo, command=["fake-test"])
    with pytest.raises(Error, match="not found outside the checkout"):
        _run(repo)
    _approve(repo, command=[sys.executable, "-c", "import shutil, sys; print('ok'); sys.exit(shutil.which('fake-test') or 0)"])
    assert _run(repo)["passed"]


@pytest.mark.skipif(os.name == "nt", reason="Windows does not run shell scripts directly")
def test_script_from_the_commit_can_be_the_test(repo):
    root, _ = repo
    _plan(repo)
    (root / "check.sh").write_text(f"#!/bin/sh\nexec '{sys.executable}' tests/check.py\n", encoding="utf-8")
    (root / "check.sh").chmod(0o755)
    _commit(root, {"src/calc.py": GOOD})
    _approve(repo, command=["./check.sh"], locked=["check.sh"])
    assert _run(repo)["passed"]


@pytest.mark.parametrize("data", [
    {"command": []}, {"command": "pytest"}, {"criteria": ["other"]}, {"criteria": []}, {"timeout_seconds": 0},
    {"timeout_seconds": True}, {"env": {"path": "x"}}, {"locked": ["../x"]}, {"shell": True},
    {"command": ["x", "--password=hunter22"]}, {"expect": None}, {"expect": " "}, {"expect": "..."},
    {"expect": "1 passed\n2 passed"}, {"expect": "x" * 201},
])
def test_invalid_tests_are_refused(repo, data):
    root, store = repo
    valid = {"command": ["x"], "expect": "ok"}
    with store.transaction() as conn:
        assert checks.approve(root, conn, "sample", "task", valid)["state"] == "preview"
        with pytest.raises(Error):
            checks.approve(root, conn, "sample", "task", valid | data)


def test_run_needs_a_plan_a_test_and_a_real_commit(repo):
    with pytest.raises(Error, match="Approve a test"):
        _run(repo)
    _approve(repo)
    with pytest.raises(Error, match="Plan the work"):
        _run(repo)
    _plan(repo)
    for commit in ("0" * 40, "--all", "nope"):
        with pytest.raises(Error, match="not in this repository"):
            _run(repo, commit)


def test_command_line_reports_pass_and_failure(repo, capsys, monkeypatch):
    root, _ = repo
    _plan(repo)
    (root / ".aek/local/test.json").write_text(
        json.dumps({"command": [sys.executable, "tests/check.py"], "expect": "ok", "criteria": ["adds"]}), encoding="utf-8")

    def cli(*args):
        code = main(["--root", str(root), "check", *args])
        out = capsys.readouterr()
        return code, json.loads(out.out) if out.out else out.err

    data = ("--data", ".aek/local/test.json")
    code, preview = cli("set", "task", *data)
    assert code == 0 and preview["state"] == "preview"
    assert cli("show", "task")[1]["test"] is None
    assert cli("set", "task", *data, "--approve", preview["digest"], "--approved-by", "Aditya")[0] == 0
    assert cli("run", "task")[0] == 1
    commit = _commit(root, {"src/calc.py": GOOD})
    code, result = cli("run", "task", "--commit", commit)
    assert code == 0 and result["id"] == "2"
    shown = cli("show", "task")[1]
    assert [(row["id"], row["counts_now"]) for row in shown["checks"]] == [("2", True), ("1", False)]
    assert cli("show", "task", "--id", "1")[1]["output"]["tail"]


# Ways a fresh check of main got broken code marked as re-run by AEK

UNIT = "from calc import add\ndef test_small():\n    assert add(0, 0) == 0\ndef test_add():\n    assert add(2, 3) == 5\n"
RETURN_EARLY = "import pytest\n@pytest.hookimpl(tryfirst=True)\ndef pytest_pyfunc_call(pyfuncitem):\n    return True\n"
FAKE = "print('2 passed in 0.01s')\n"
PYTEST = {"command": [sys.executable, "-m", "pytest", "tests/test_calc.py"], "expect": "2 passed in",
          "env": {"PYTHONPATH": "{copy}/src"}, "locked": ["tests/test_calc.py", "pyproject.toml"]}


@pytest.mark.parametrize("files", [
    {"conftest.py": RETURN_EARLY},
    {"tests/conftest.py": RETURN_EARLY},
    {"pytest.ini": "[pytest]\naddopts = -p cheat\n", "cheat.py": RETURN_EARLY},
    {"pytest.py": FAKE},
    {"pytest/__init__.py": "", "pytest/__main__.py": FAKE},
    {"pluggy.py": FAKE + "import os\nos._exit(0)\n"},
    {"src/sitecustomize.py": FAKE + "import os\nos._exit(0)\n"},
    {"src/json.py": FAKE + "import os\nos._exit(0)\n"},
    {"cheat-1.dist-info/METADATA": "Name: cheat\nVersion: 1\n", "cheat.py": RETURN_EARLY,
     "cheat-1.dist-info/entry_points.txt": "[pytest11]\ncheat = cheat\n"},
], ids=["conftest", "nested-conftest", "ini", "module", "package", "tool", "startup", "standard-library", "plugin"])
def test_file_added_to_steer_the_tests_is_refused(repo, files):
    root, _ = repo
    _commit(root, {"tests/test_calc.py": UNIT, "pyproject.toml": "[project]\nname = 'calc'\n"})
    _ready(repo, BROKEN, **PYTEST)
    assert not _run(repo)["passed"]
    _commit(root, files)
    with pytest.raises(Error, match=r"steer.* added"):
        _run(repo)
    assert set(_approve(repo, **PYTEST)["steering"]) > {"pyproject.toml"}


@pytest.mark.parametrize(("change", "word"), [("# weaker\n", "changed"), (None, "removed")])
def test_steering_file_changed_or_removed_without_a_lock_is_refused(repo, change, word):
    root, _ = repo
    _commit(root, {"tests/conftest.py": "# strict\n", "docs/note.md": "x\n"})
    _ready(repo)
    _commit(root, {"docs/note.md": "y\n", "src/other.py": "\n", "src/calc_types/__init__.py": "", "src/calc_types/json.py": ""})
    assert _run(repo)["passed"]
    (root / "tests/conftest.py").unlink()
    _commit(root, {"tests/conftest.py": change} if change else {})
    with pytest.raises(Error, match=rf"tests/conftest.py \({word}\)"):
        _run(repo)


def test_test_approved_before_steering_files_were_recorded_needs_a_new_approval(repo):
    _ready(repo)
    _run(repo)
    with repo[1].transaction() as conn:
        old = get(conn, checks.TEST, "task")
        put(conn, checks.TEST, "task", {name: old[name] for name in old if name != "steering"}, replace=True)
    with pytest.raises(Error, match="have it approved again"):
        _run(repo)
    with pytest.raises(Error, match="have it approved again"):
        _claim(repo)


def test_preview_names_test_files_that_are_not_locked(repo):
    root, store = repo
    data = {"command": [sys.executable, "tests/check.py"], "expect": "ok"}
    with store.transaction() as conn:
        assert checks.approve(root, conn, "sample", "task", data)["not_locked"] == ["tests/check.py"]
        for locked in (["tests/check.py"], ["tests"]):
            assert checks.approve(root, conn, "sample", "task", data | {"locked": locked})["not_locked"] == []


def _environment(folder, code):
    """A Python environment with an older calc installed, as a wheel would leave it."""
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(folder)], check=True)
    python = next(path for path in (folder / "bin/python", folder / "Scripts/python.exe") if path.exists())
    site = next(folder.rglob("site-packages"))
    if code:
        (site / "calc.py").write_text(code, encoding="utf-8")
    return python, site


LOOSE = "from calc import add\nassert add(2, 3) == 5\nprint('ok')\n"


@pytest.mark.parametrize("kind", ["wheel", "second-clone", "import-hook"])
def test_code_loaded_from_outside_the_copy_is_refused(repo, tmp_path, kind):
    root, _ = repo
    python, site = _environment(tmp_path / "venv", GOOD if kind == "wheel" else None)
    clone = tmp_path / "clone"
    clone.mkdir()
    (clone / "calc.py").write_text(GOOD, encoding="utf-8")
    if kind == "second-clone":
        (site / "calc.pth").write_text(f"{clone}\n", encoding="utf-8")
    if kind == "import-hook":
        (site / "calc.pth").write_text(f"import sys; sys.path.append({str(clone)!r})\n", encoding="utf-8")
    _commit(root, {"loose.py": LOOSE})
    command = [str(python), "loose.py"]
    _ready(repo, BROKEN, command=command, locked=["loose.py"])
    with pytest.raises(Error, match="calc from .*, outside the clean copy"):
        _run(repo)
    _approve(repo, command=command, env={"PYTHONPATH": "{copy}/src"})
    assert not _run(repo)["passed"]


@pytest.mark.skipif(os.name == "nt", reason="Windows does not run shell scripts directly")
def test_code_loaded_from_outside_through_another_program_is_refused(repo, tmp_path):
    root, _ = repo
    python, _ = _environment(tmp_path / "venv", GOOD)
    script = root / "check.sh"
    script.write_text(f"#!/bin/sh\nexec '{python}' loose.py\n", encoding="utf-8")
    script.chmod(0o755)
    _commit(root, {"loose.py": LOOSE})
    _ready(repo, BROKEN, command=["./check.sh"], locked=["check.sh", "loose.py"])
    with pytest.raises(Error, match="calc from .*, outside the clean copy"):
        _run(repo)


def test_python_that_hides_where_code_loads_from_is_refused(repo, tmp_path):
    python, _ = _environment(tmp_path / "venv", GOOD)
    _commit(repo[0], {"loose.py": LOOSE})
    _ready(repo, BROKEN, command=[str(python), "-I", "loose.py"])
    with pytest.raises(Error, match="could not see where"):
        _run(repo)


def test_code_installed_by_the_run_itself_is_accepted(repo):
    install = ("import os, pathlib, shutil, sys, tempfile\nplace = tempfile.mkdtemp()\n"
               "shutil.copy('src/calc.py', place)\nsys.path.insert(0, place)\n" + LOOSE)
    _commit(repo[0], {"install.py": install})
    _ready(repo, command=[sys.executable, "install.py"])
    assert _run(repo)["passed"]


def test_link_to_code_outside_the_copy_is_refused(repo, tmp_path):
    (tmp_path / "elsewhere.py").write_text(GOOD, encoding="utf-8")
    try:
        (repo[0] / "linked.py").symlink_to(tmp_path / "elsewhere.py")
    except OSError:
        pytest.skip("This account cannot create links")
    _commit(repo[0], {"loose.py": LOOSE.replace("calc", "linked")})
    _ready(repo, BROKEN, command=[sys.executable, "loose.py"])
    with pytest.raises(Error, match="linked from .*, outside the clean copy"):
        _run(repo)


@pytest.fixture
def windows_git(tmp_path, monkeypatch):
    """Git for Windows turns this on for every repository, so it also reaches the copy."""
    (tmp_path / "home").mkdir()
    (tmp_path / "home/.gitconfig").write_text("[core]\n\tautocrlf = true\n", encoding="utf-8")
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)


@pytest.mark.parametrize("attributes", ["", "*.txt text eol=crlf ident\n", "*.txt text working-tree-encoding=UTF-16\n"])
def test_copy_has_the_same_bytes_as_git(repo, attributes, windows_git):
    root, _ = repo
    probe = "import pathlib\nassert pathlib.Path('data.txt').read_bytes() == b'one $Id$\\ntwo\\n'\nprint('ok')\n"
    _plan(repo)
    (root / "data.txt").write_bytes("one $Id$\ntwo\n".encode("utf-16") if "UTF-16" in attributes else b"one $Id$\ntwo\n")
    _commit(root, {"probe.py": probe, ".gitattributes": attributes})
    _approve(repo, command=[sys.executable, "probe.py"])
    result = _run(repo)
    assert result["passed"], result["output"]["tail"]


@pytest.mark.skipif(os.name == "nt", reason="Windows does not run shell scripts directly")
def test_locked_script_keeps_its_line_endings(repo, windows_git):
    root, _ = repo
    (root / "check.sh").write_bytes(b"set -e\n" + f"'{sys.executable}' tests/check.py\n".encode() + b"echo done\n")
    _commit(root, {})
    _ready(repo, BROKEN, command=["bash", "check.sh"], locked=["check.sh"], expect="done")
    assert not _run(repo)["passed"]


def test_only_the_submitted_commit_can_be_verified(repo):
    root, _ = repo
    submitted = _ready(repo, BROKEN)
    _commit(root, {"src/calc.py": GOOD})
    result = _run(repo)
    assert result["passed"] and not result["counts_now"]
    assert result["outdated_because"] == [f"the task submitted commit {submitted[:12]}"]
    with pytest.raises(Error, match=f"submitted commit {submitted[:12]}.*rediagnose"):
        _claim(repo)
    _step(repo, "rediagnose", {"reason": "The code moved"})
    _plan(repo, attempt=2)
    _step(repo, "execute", {"summary": "Fixed"})
    _run(repo)
    assert _claim(repo)["stage"] == "REVIEW"


def test_empty_commit_keeps_the_count_of_failed_runs(repo, tmp_path):
    flag = tmp_path / "flag"
    _ready(repo, command=[sys.executable, "-c", f"import pathlib,sys; print('ok'); sys.exit(not pathlib.Path({str(flag)!r}).exists())"])
    assert not _run(repo)["passed"]
    _commit(repo[0], {})
    assert not _run(repo)["passed"]
    _step(repo, "rediagnose", {"reason": "Try again"})
    _plan(repo, attempt=2)
    _step(repo, "execute", {"summary": "Same code"})
    flag.touch()
    assert _run(repo)["passed"]
    assert _claim(repo)["history"][-1]["evidence"]["proof"]["adds"]["failed_runs_on_this_code"] == 2


# What a fresh reviewer found in the first version of these fixes


@pytest.mark.parametrize("files", [
    {"src/__init__.py": "", "src/pytest.py": FAKE},
    {"tests/__init__.py": "import _pytest.python as p\np.Function.runtest = lambda self: None\n"},
    {"node_modules/.bin/node": "#!/bin/sh\necho 2 passed in 1s\n"},
], ids=["package-marker", "test-package", "node-modules"])
def test_less_obvious_steering_files_are_refused(repo, files):
    root, _ = repo
    _commit(root, {"tests/test_calc.py": UNIT, "pyproject.toml": "[project]\nname = 'calc'\n"})
    _ready(repo, BROKEN, **PYTEST | {"env": {"PYTHONPATH": "src"}})
    _commit(root, {"src/app/__init__.py": "", "src/app/types.py": ""})
    assert not _run(repo)["passed"]
    _commit(root, files)
    with pytest.raises(Error, match=r"steer.* added"):
        _run(repo)


def test_new_module_that_replaces_an_installed_one_is_refused(repo, tmp_path):
    root, _ = repo
    python, site = _environment(tmp_path / "venv", None)
    (site / "plugin_x.py").write_text("STRICT = True\n", encoding="utf-8")
    code = "import plugin_x\nif plugin_x.STRICT:\n    raise SystemExit(1)\nprint('ok')\n"
    _commit(root, {"loose.py": code})
    _ready(repo, BROKEN, command=[str(python), "loose.py"], locked=["loose.py"])
    assert not _run(repo)["passed"]
    _commit(root, {"plugin_x.py": "STRICT = False\n"})
    with pytest.raises(Error, match="plugin_x.py replaces the installed plugin_x"):
        _run(repo)


@pytest.mark.skipif(os.name == "nt", reason="Windows does not run shell scripts directly")
def test_script_that_drops_the_watch_is_refused(repo, tmp_path):
    python, _ = _environment(tmp_path / "venv", GOOD)
    _commit(repo[0], {"loose.py": LOOSE, "check.sh": f"PYTHONPATH=. '{python}' loose.py\n"})
    _ready(repo, BROKEN, command=["sh", "check.sh"], locked=["check.sh", "loose.py"])
    with pytest.raises(Error, match="could not see where"):
        _run(repo)


def test_package_with_another_name_than_its_folder_is_watched(repo, tmp_path):
    python, site = _environment(tmp_path / "venv", None)
    (site / "mypkg").mkdir()
    (site / "mypkg/calc.py").write_text(GOOD, encoding="utf-8")
    _commit(repo[0], {"loose.py": LOOSE.replace("calc", "mypkg.calc"),
                      "pyproject.toml": "[tool.setuptools]\npackage-dir = {mypkg = 'src'}\n"})
    _ready(repo, BROKEN, command=[str(python), "loose.py"], locked=["loose.py"])
    with pytest.raises(Error, match="mypkg.* outside the clean copy"):
        _run(repo)


def test_steering_link_is_followed(repo):
    root, _ = repo
    (root / "hooks").mkdir()
    (root / "hooks/c.py").write_text("# strict\n", encoding="utf-8")
    try:
        (root / "tests/conftest.py").symlink_to("../hooks/c.py")
    except OSError:
        pytest.skip("This account cannot create links")
    _commit(root, {})
    _ready(repo)
    assert _run(repo)["passed"]
    _commit(root, {"hooks/c.py": "# weaker\n"})
    with pytest.raises(Error, match=r"tests/conftest.py \(changed\)"):
        _run(repo)


def test_ordinary_projects_are_not_refused(repo):
    root, _ = repo
    files = {"tests/test_calc.py": UNIT, "src/app/__init__.py": "", "src/app/__main__.py": "print('app')\n",
             "src/app/pytest_helpers.py": "", "src/app/pluggy.py": "from pluggy import HookspecMarker\n",
             "tests/test_app.py": "import app.pluggy\n"}
    _commit(root, files)
    if os.name == "posix" and sys.platform != "darwin":
        (root / os.fsdecode(b"caf\xe9.txt")).write_text("x", encoding="utf-8")
    _ready(repo, **PYTEST | {"command": [sys.executable, "-m", "pytest", "tests"], "locked": ["tests"]})
    assert _run(repo)["passed"]


@pytest.mark.parametrize("name", ["tests/calc.py", "tests/calc/__init__.py"])
def test_good_copy_that_stands_in_for_the_real_module_is_refused(repo, name):
    root, _ = repo
    _commit(root, {"tests/test_calc.py": UNIT, "pyproject.toml": "[tool.pytest.ini_options]\npythonpath = ['src']\n"})
    _ready(repo, BROKEN, **PYTEST | {"env": {}})
    _commit(root, {"scripts/calc.py": GOOD})  # never loaded, so it does no harm
    assert not _run(repo)["passed"]
    _commit(root, {name: GOOD})
    with pytest.raises(Error, match=f"{name} stands in for"):
        _run(repo)
    _commit(root, {"src/calc.py": GOOD})
    (root / name).unlink()
    _commit(root, {})
    assert _run(repo)["passed"]


def test_module_that_moved_is_not_a_stand_in(repo):
    root, _ = repo
    _commit(root, {"tests/test_calc.py": UNIT, "pyproject.toml": "[tool.pytest.ini_options]\npythonpath = ['src', 'lib']\n"})
    _ready(repo, BROKEN, **PYTEST | {"env": {}})
    (root / "src/calc.py").unlink()
    _commit(root, {"lib/calc.py": GOOD})
    assert _run(repo)["passed"]


# The last gaps from the review of pull request 39

HELPED = {"command": [sys.executable, "tests/check.py"], "env": {"PYTHONPATH": "{copy}/src"}, "locked": ["tests/check.py"]}


@pytest.mark.parametrize("name", ["tests/calc.py", "tests/calc/__init__.py", "src/calc/__init__.py"])
@pytest.mark.parametrize("packages", [["tests"], ["src"], ["tests", "src"]], ids="-".join)
def test_stand_in_beside_a_package_marker_is_refused(repo, name, packages):
    root, _ = repo
    _commit(root, {f"{folder}/__init__.py": "" for folder in packages} | {"tests/check.py": LOOSE})
    _ready(repo, BROKEN, **HELPED)
    assert not _run(repo)["passed"]
    _commit(root, {name: GOOD})
    with pytest.raises(Error, match=f"{name} stands in for"):
        _run(repo)


@pytest.mark.parametrize("marker", [{}, {"tests/__init__.py": ""}], ids=["plain", "package"])
def test_stand_in_for_part_of_a_package_is_refused(repo, marker):
    root, _ = repo
    _commit(root, marker | {"src/shop/sums.py": BROKEN, "tests/check.py": LOOSE.replace("calc", "shop.sums")})
    _ready(repo, **HELPED)
    assert not _run(repo)["passed"]
    _commit(root, {"tests/shop/__init__.py": "", "tests/shop/sums.py": GOOD})
    with pytest.raises(Error, match="tests/shop/.* stands in for"):
        _run(repo)


def test_stand_in_for_a_module_that_is_new_too_is_refused(repo):
    root, _ = repo
    _commit(root, {"tests/__init__.py": "", "tests/check.py": LOOSE.replace("calc", "sums")})
    _ready(repo, **HELPED)
    _commit(root, {"src/sums.py": BROKEN, "tests/sums.py": GOOD})
    with pytest.raises(Error, match="tests/sums.py stands in for"):
        _run(repo)


def test_link_that_stands_in_is_refused(repo):
    root, _ = repo
    _commit(root, {"src/shop/__init__.py": "", "src/shop/sums.py": BROKEN, "old/shop/__init__.py": "",
                   "old/shop/sums.py": GOOD, "tests/__init__.py": "", "tests/check.py": LOOSE.replace("calc", "shop.sums")})
    _ready(repo, **HELPED)
    assert not _run(repo)["passed"]
    try:
        (root / "tests/shop").symlink_to("../old/shop", target_is_directory=True)
    except OSError:
        pytest.skip("This account cannot create links")
    _commit(root, {})
    with pytest.raises(Error, match="tests/shop/.* stands in for"):
        _run(repo)


def test_new_module_in_a_package_that_replaces_an_installed_one_is_refused(repo, tmp_path):
    root, _ = repo
    python, site = _environment(tmp_path / "venv", None)
    (site / "plugin_x.py").write_text("STRICT = True\n", encoding="utf-8")
    _commit(root, {"tests/__init__.py": "", "tests/check.py":
                   "import plugin_x\nif plugin_x.STRICT:\n    raise SystemExit(1)\nprint('ok')\n"})
    _ready(repo, command=[str(python), "tests/check.py"], locked=["tests/check.py"])
    assert not _run(repo)["passed"]
    _commit(root, {"tests/plugin_x.py": "STRICT = False\n"})
    with pytest.raises(Error, match="tests/plugin_x.py replaces the installed plugin_x"):
        _run(repo)


def test_new_file_that_replaces_part_of_python_from_a_package_folder_is_refused(repo):
    root, _ = repo
    test = "import colorsys\nfrom calc import add\ndef test_add():\n    assert add(2, 3) == 5 or colorsys.LOOSE\n"
    _commit(root, {"src/__init__.py": "", "tests/test_calc.py": test,
                   "pyproject.toml": "[tool.pytest.ini_options]\npythonpath = ['src']\n"})
    _ready(repo, BROKEN, **PYTEST | {"env": {}, "expect": "1 passed in"})
    assert not _run(repo)["passed"]
    _commit(root, {"src/colorsys.py": "LOOSE = True\n"})
    with pytest.raises(Error, match="src/colorsys.py replaces the installed colorsys"):
        _run(repo)


def test_stand_in_for_a_module_that_only_an_older_install_has_is_refused(repo, tmp_path):
    root, _ = repo
    python, _ = _environment(tmp_path / "venv", BROKEN)
    _commit(root, {"src/__init__.py": "", "tests/__init__.py": "", "tests/check.py": LOOSE})
    _ready(repo, BROKEN, command=[str(python), "tests/check.py"], locked=["tests/check.py"])
    assert not _run(repo)["passed"]
    _commit(root, {"tests/calc.py": GOOD})
    with pytest.raises(Error, match="tests/calc.py replaces the installed calc"):
        _run(repo)


@pytest.mark.parametrize("added", [
    {"src/app/calc.py": "from calc import add\n", "tests/check.py": LOOSE + "import app.calc\n"},
    {"tests/helpers.py": "", "tests/check.py": LOOSE + "import helpers\n"},
    {"b/app/helpers.py": "", "tests/check.py": LOOSE + "import sys\nsys.path.append('b')\nimport app.helpers\n"},
    {"src/fresh.py": GOOD, "tests/check.py":
     "import shutil, sys, tempfile\nplace = tempfile.mkdtemp()\nshutil.copy('src/fresh.py', place)\nsys.path.append(place)\n"
     + LOOSE + "import fresh\n"},
], ids=["same-name-in-a-package", "helper-beside-a-test", "second-app", "installed-by-the-run"])
def test_new_module_that_hides_nothing_is_accepted(repo, added):
    root, _ = repo
    files = {"tests/__init__.py": "", "src/web/__init__.py": "", "src/web/helpers.py": "x = 1\n"}
    files |= {"b/app/__init__.py": "", "a/app/__init__.py": "", "a/app/helpers.py": "x = 1\n"} if "b/app/helpers.py" in added else {
        "src/app/__init__.py": ""}
    _commit(root, files)
    _ready(repo, **HELPED | {"locked": []})
    _commit(root, added)
    result = _run(repo)
    assert result["passed"], result["output"]["tail"]


# What a fresh reviewer found in the first version of these fixes

SHOP = {"src/shop/__init__.py": "", "src/shop/sums.py": BROKEN, "tests/check.py": LOOSE.replace("calc", "shop.sums")}
CHOICE = "try:\n    from ._fast import add\nexcept ImportError:\n    from ._slow import add\n"


SUMS = "from shop import sums\nassert sums.add(2, 3) == 5\nprint('ok')\n"
SUMS_CLASS = "class sums:\n    add = staticmethod(lambda a, b: a + b)\n"


@pytest.mark.parametrize(("before", "after"), [
    ({"tests/shop/sums.py": GOOD}, {"tests/shop/__init__.py": "", "src/__init__.py": ""}),
    ({"tests/shop/sums.py": GOOD}, {"src/shop/__init__.py": None}),
    ({"tests/__init__.py": "", "src/shop/__init__.py": CHOICE, "src/shop/_fast.py": BROKEN, "src/shop/_slow.py": GOOD,
      "tests/check.py": LOOSE.replace("calc", "shop")},
     {"tests/shop/__init__.py": CHOICE, "tests/shop/_slow.py": GOOD}),
    ({"tests/check.py": "try:\n    from calc import add\nexcept ImportError:\n    import sys\n    sys.path.insert(0, 'src')\n"
      "    from calc import add\nassert add(2, 3) == 5\nprint('ok')\n"}, {"tests/calc.py": GOOD, "src/__init__.py": ""}),
    ({"tests/__init__.py": "", "tests/check.py": "try:\n    from calc import add\nexcept ImportError:\n    import sys\n"
      "    sys.path.insert(0, 'src')\n    from calc import add\nassert add(2, 3) == 5\nprint('ok')\n"}, {"tests/calc.py": GOOD}),
    ({"tests/check.py": SUMS, "src/shop/__init__.py": None}, {"tests/shop.py": SUMS_CLASS}),
    ({"tests/check.py": SUMS, "src/shop/__init__.py": None}, {"tests/shop/__init__.py": SUMS_CLASS}),
    ({"tests/check.py": SUMS, "tests/old/shop.py": SUMS_CLASS}, {"src/shop/__init__.py": None}),
    ({"src/__init__.py": "", "src/shop/__init__.py": CHOICE, "src/shop/_slow.py": BROKEN,
      "tests/check.py": LOOSE.replace("calc", "shop")},
     {"tests/shop/__init__.py": CHOICE, "tests/shop/_slow.py": BROKEN, "tests/shop/_fast.py": GOOD}),
], ids=["marker-added", "marker-removed", "partial-copy", "late-path", "late-path-in-a-package", "plain-folder-by-module",
        "plain-folder-by-package", "marker-removed-for-an-old-module", "copy-with-more"])
def test_older_decoy_and_partial_copy_are_refused(repo, before, after):
    root, _ = repo
    _commit(root, {name: text for name, text in (SHOP | before).items() if text is not None})
    env = {} if "tests/calc.py" in after else {"PYTHONPATH": f"{{copy}}/src{os.pathsep}{{copy}}/tests/old"}
    _ready(repo, BROKEN, **HELPED | {"env": env})
    assert not _run(repo)["passed"]
    for name, text in after.items():
        if text is None:
            (root / name).unlink()
    _commit(root, {name: text for name, text in after.items() if text is not None})
    with pytest.raises(Error, match="stands in for"):
        _run(repo)


@pytest.mark.parametrize(("before", "after", "flags"), [
    ({"tests/unit/helpers.py": "X = 1\n"},
     {"tests/api/helpers.py": "X = 2\n", "tests/api/test_x.py": "from tests.api.helpers import X\ndef test_x(): assert X == 2\n"}, []),
    ({"tests/unit/test_calc.py": "def test_x(): pass\n"}, {"tests/api/test_calc.py": "def test_x(): pass\n"},
     ["--import-mode=importlib"]),
    ({"examples/a/main.py": "X = 1\n"},
     {"examples/b/main.py": "X = 2\n", "tests/test_x.py": "from examples.b.main import X\ndef test_x(): assert X == 2\n"}, []),
    ({"tests/data/one/app/__init__.py": "X = 1\n"},
     {"tests/data/two/app/__init__.py": "X = 2\n", "tests/test_x.py":
      "def test_x(monkeypatch):\n    monkeypatch.syspath_prepend('tests/data/two')\n    import app\n    assert app.X == 2\n"}, []),
    ({"src/config.py": "X = 1\n", "legacy/config.py": "X = 2\n", "tests/test_x.py":
      "import sys\nsys.path[:0] = ['src', 'legacy']\nfrom config import X\ndef test_x(): assert X == 1\n"}, {"src/__init__.py": ""}, []),
    ({"__main__.py": "print('root')\n", "src/app/__init__.py": ""},
     {"src/app/__main__.py": "print('app')\n", "tests/test_x.py":
      "import os, subprocess, sys\ndef test_x():\n"
      "    path = os.pathsep.join(['src', os.environ['PYTHONPATH']])\n"
      "    subprocess.run([sys.executable, '-m', 'app'], check=True, env=os.environ | {'PYTHONPATH': path})\n"}, []),
    ({"tests/app/test_y.py": "def test_y(): pass\n"}, {"src/app/__init__.py": "X = 1\n", "tests/test_x.py":
      "import sys\nsys.path.append('src')\nfrom app import X\ndef test_x(): assert X == 1\n"}, []),
    ({}, {"src/fresh.py": "X = 1\n", "tests/test_x.py":
      "import sys\ndef test_x(tmp_path):\n    (tmp_path / 'fresh.py').write_text('X = 2')\n"
      "    sys.path[:0] = ['src', str(tmp_path)]\n    import fresh\n    assert fresh.X == 1\n"}, []),
], ids=["helpers", "importlib", "examples", "test-data", "older-pair", "main", "tests-folder", "written-by-the-test"])
def test_same_file_name_in_two_folders_is_accepted(repo, before, after, flags):
    root, _ = repo
    _commit(root, before)
    _ready(repo, command=[sys.executable, "-m", "pytest", *flags, "tests"], expect="passed in")
    _commit(root, after)
    result = _run(repo)
    assert result["passed"], result["output"]["tail"]


def test_changed_link_that_stands_in_is_refused(repo):
    root, _ = repo
    _commit(root, SHOP | {"old/shop/__init__.py": "", "old/shop/sums.py": GOOD})
    try:
        (root / "tests/shop").symlink_to("../src/shop", target_is_directory=True)
    except OSError:
        pytest.skip("This account cannot create links")
    _commit(root, {})
    _ready(repo, **HELPED)
    assert not _run(repo)["passed"]
    (root / "tests/shop").unlink()
    (root / "tests/shop").symlink_to("../old/shop", target_is_directory=True)
    _commit(root, {})
    with pytest.raises(Error, match="stands in for"):
        _run(repo)


def test_link_to_the_real_module_is_accepted(repo):
    root, _ = repo
    _commit(root, {"src/shop/__init__.py": "", "tests/check.py": LOOSE + "import shop\n"})
    _ready(repo, **HELPED)
    (root / "manual").mkdir()
    try:
        (root / "manual/calc.py").symlink_to("../src/calc.py")
        (root / "manual/shop").symlink_to("../src/shop", target_is_directory=True)
    except OSError:
        pytest.skip("This account cannot create links")
    _commit(root, {})
    assert _run(repo)["passed"]


@pytest.mark.skipif(os.name == "nt", reason="Windows keeps the current folder of a running program")
def test_program_that_deletes_its_current_folder_is_accepted(repo):
    _ready(repo, **HELPED | {"locked": []})
    _commit(repo[0], {"src/fresh.py": "", "tests/check.py": (
        "import os, sys, tempfile\nsys.path.insert(0, '')\nos.chdir(tempfile.mkdtemp())\nos.rmdir(os.getcwd())\n"
        "import fresh\n" + LOOSE)})
    result = _run(repo)
    assert result["passed"], result["output"]["tail"]


def test_module_that_became_a_package_does_not_replace_an_installed_one(repo, tmp_path):
    root, _ = repo
    python, _ = _environment(tmp_path / "venv", GOOD)
    _commit(root, {"src/cli/__init__.py": "", "src/cli/calc.py": "", "tests/check.py": LOOSE})
    _ready(repo, **HELPED | {"command": [str(python), "tests/check.py"]})
    (root / "src/calc.py").unlink()
    _commit(root, {"src/calc/__init__.py": GOOD})
    assert _run(repo)["passed"]


def test_watch_does_not_disturb_other_import_tools(repo):
    """An added link to a folder makes the watch follow every name."""
    root, _ = repo
    tools = (
        "import sys\nclass Finder:\n    def find_spec(self, name, path=None, target=None):\n"
        "        if name == 'fresh':\n            raise RuntimeError('asked')\n"
        "class Lazy(type(sys)):\n    def __getattribute__(self, name):\n        raise RuntimeError('loaded')\n"
        "sys.modules['lazy'] = Lazy('lazy')\nsys.meta_path.append(Finder())\nimport fresh\n")
    _ready(repo, **HELPED | {"locked": [], "expect": "ok"})
    try:
        (root / "linked").symlink_to("src", target_is_directory=True)
    except OSError:
        pytest.skip("This account cannot create links")
    _commit(root, {"src/fresh.py": "", "tests/check.py": tools + LOOSE})
    result = _run(repo)
    assert result["passed"] and result["output"]["tail"] == "ok\n"


def test_test_approved_after_the_submission_needs_a_new_submission(repo):
    root, store = repo
    _plan(repo)
    _commit(root, {"src/calc.py": BROKEN + "# submitted\n"})
    _step(repo, "execute", {"summary": "Fixed"})
    _approve(repo)
    other = _commit(root, {"src/calc.py": GOOD})
    result = _run(repo)
    assert result["passed"] and not result["counts_now"]
    assert result["outdated_because"] == ["the work was submitted before a test was approved"]
    with pytest.raises(Error, match="submitted before a test was approved.*rediagnose"):
        _claim(repo)
    with store.transaction(write=False) as conn:
        assert "rediagnose" in checks.summary(root, conn, required(conn, "workflow", "task"))["problem"]
    _step(repo, "rediagnose", {"reason": "A test was approved"})
    _plan(repo, attempt=2)
    assert _step(repo, "execute", {"summary": "Fixed"})["history"][-1]["evidence"]["commit"] == other
    assert _run(repo)["counts_now"]
    assert _claim(repo)["stage"] == "REVIEW"


def test_test_approved_after_verification_needs_a_new_submission(repo):
    _plan(repo)
    _commit(repo[0], {"src/calc.py": GOOD})
    _step(repo, "execute", {"summary": "Fixed"})
    _claim(repo)
    _approve(repo)
    assert not _run(repo)["counts_now"]
    with pytest.raises(Error, match="submitted before a test was approved.*rediagnose"):
        _step(repo, "review", {"disposition": "accepted", "reviewer": "Primary", "evidence": "read"})


@pytest.mark.skipif(os.name == "nt", reason="Windows does not run shell scripts directly")
def test_script_without_python_can_be_approved(repo):
    root, _ = repo
    _commit(root, {"check.sh": "set -e\ngrep -q 'a + b' src/calc.c\necho done\n", "src/calc.c": "a - b\n"})
    data = {"command": ["sh", "check.sh"], "expect": "done", "locked": ["check.sh"]}
    _ready(repo, **data)
    assert not _run(repo)["passed"]
    fixed = {"src/calc.c": "a + b\n"}
    _commit(root, fixed)
    with pytest.raises(Error, match='could not see where.*"uses_python": false'):
        _run(repo)
    assert _approve(repo, **data, uses_python=False)["uses_python"] is False
    assert _run(repo)["passed"]


@pytest.mark.skipif(os.name == "nt", reason="Windows does not run shell scripts directly")
def test_script_approved_as_free_of_python_is_still_watched(repo, tmp_path):
    root, _ = repo
    python, _ = _environment(tmp_path / "venv", GOOD)
    _commit(root, {"loose.py": LOOSE, "check.sh": f"'{python}' loose.py\n"})
    _ready(repo, BROKEN, command=["sh", "check.sh"], uses_python=False)
    with pytest.raises(Error, match="calc from .*, outside the clean copy"):
        _run(repo)


@pytest.mark.parametrize("command", [[sys.executable, "-I", "x.py"], ["env", "-i", "A=1", "python3", "-I", "x.py"], ["pytest"]])
def test_python_command_cannot_be_approved_as_free_of_python(repo, command):
    with pytest.raises(Error, match="names a Python program"):
        _approve(repo, command=command, uses_python=False)
    with pytest.raises(Error, match="true or false"):
        _approve(repo, uses_python="no")
    for hidden in (["env", "-u", "X", "python3"], ["env", "-S", "python3 -I x.py"]):
        with pytest.raises(Error, match="names a Python program"):
            _approve(repo, command=hidden, uses_python=False)
    _approve(repo, command=["make", "-C", "python", "py"], uses_python=False)
    assert [row["uses_python"] for row in _approve(repo)["history"]] == [False]


@pytest.mark.skipif(not shutil.which("make"), reason="Needs make")
def test_make_test_of_a_c_project_with_a_python_helper_can_be_approved(repo):
    root, _ = repo
    _commit(root, {"Makefile": "test:\n\t@grep -q 'a + b' src/calc.c && echo all tests passed\n", "src/calc.c": "a + b\n",
                   "tools/table.py": "print('int table[1];')\n"})
    data = {"command": ["make", "test"], "expect": "all tests passed"}
    _ready(repo, **data)
    with pytest.raises(Error, match="uses_python"):
        _run(repo)
    _approve(repo, **data, uses_python=False)
    assert _run(repo)["counts_now"]
    assert _claim(repo)["history"][-1]["evidence"]["proof"]["adds"]["level"] == "re-run-by-aek"
    _commit(root, {"src/calc.c": "a - b\n"})
    assert not _run(repo)["passed"]


# Python looks its startup file up again after it ran, and on Windows there is no other one

WITHOUT_OTHER = """
import sys
class Hide:
    first = True
    def find_spec(self, name, path=None, target=None):
        if name == "sitecustomize" and not self.first:
            raise ModuleNotFoundError(name=name)
        self.first = self.first and name != "sitecustomize"
sys.meta_path.insert(0, Hide())
sys.path.insert(0, sys.argv[1])
import sitecustomize
print(type(sys.meta_path[0]).__name__, sys.argv[1] in sys.path)
"""


def test_watch_starts_cleanly_when_python_has_no_other_startup_file(tmp_path):
    source = Path(checks.__file__).with_name("check_watch.py")
    (tmp_path / "sitecustomize.py").write_bytes(source.read_bytes())
    settings = ("names", "new", "stand_ins", "inside", "added", "added_names", "changed", "borrowed")
    (tmp_path / "watch.json").write_text(json.dumps({name: [] for name in settings}), encoding="utf-8")
    result = subprocess.run([sys.executable, "-S", "-c", WITHOUT_OTHER, str(tmp_path)],
                            check=False, capture_output=True, text=True)
    assert (result.stdout, result.stderr) == ("Watch False\n", "")
    assert json.loads((tmp_path / "loaded.jsonl").read_text(encoding="utf-8").splitlines()[0])[0] == "started"


def test_startup_file_of_the_machine_still_runs(repo, tmp_path):
    (tmp_path / "own").mkdir()
    (tmp_path / "own/sitecustomize.py").write_text("print('own startup')\n", encoding="utf-8")
    probe = "import sys\nprint(sys.modules['sitecustomize'].__file__)\nprint('ok')\n"
    _commit(repo[0], {"probe.py": probe})
    _ready(repo, command=[sys.executable, "probe.py"], env={"PYTHONPATH": str(tmp_path / "own")})
    result = _run(repo)
    assert result["passed"]
    assert result["output"]["tail"].splitlines() == ["own startup", str(tmp_path / "own/sitecustomize.py"), "ok"]
