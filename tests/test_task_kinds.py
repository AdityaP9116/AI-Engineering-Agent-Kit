"""Task kinds that only hand in a record can't carry code past the plan, test and review."""

# ruff: noqa: F811 - pytest finds the imported fixture by name

import json
import os
import subprocess

import pytest
from test_modular_workflow import new, prepare, project  # noqa: F401

from aek import knowledge, workflow
from aek import workflow_modules as modules
from aek.cli import main
from aek.core import Error, Store, get, put
from aek.merge import MERGE

RECORDS_ONLY = [name for name in modules.MODULES if name not in {"implementation", "research", "experimentation"}]


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                          check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def commit(root, files, message="change"):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)
    return git(root, "rev-parse", "HEAD")


def start(root, module="optimization", key="job"):
    with Store(root).transaction() as conn:
        new(conn, root, key, module)
        prepare(conn, root, key)
        if get(conn, "knowledge", "note") is None:
            knowledge.knowledge(conn, "note", {"kind": "knowledge", "title": "Measured", "summary": "Measured it"})


def step(root, event, data, key="job"):
    with Store(root).transaction() as conn:
        return workflow.advance(conn, root, key, event, data)


def submit(root, key="job"):
    return step(root, "submit", {"summary": "Measured", "outputs": ["knowledge:note"]}, key)


@pytest.mark.parametrize("module", RECORDS_ONLY)
def test_code_committed_under_such_a_task_is_refused(project, module):
    start(project, module)
    code = commit(project, {"code.py": "value = 2\n"})
    with pytest.raises(Error, match=rf"code.py.*{module} task.*aek workflow start") as refused:
        submit(project)
    assert code[:12] in str(refused.value)
    with Store(project).transaction(write=False) as conn:
        assert get(conn, "workflow", "job")["stage"] == "EXECUTE"


@pytest.mark.parametrize("change", ["edited", "staged", "new", "deleted"])
def test_code_that_is_not_committed_yet_is_refused_too(project, change):
    start(project)
    if change == "deleted":
        (project / "code.py").unlink()
    else:
        (project / ("fresh.py" if change == "new" else "code.py")).write_text("value = 3\n")
    if change == "staged":
        git(project, "add", "-A")
    with pytest.raises(Error, match=r"(code|fresh)\.py"):
        submit(project)


def test_code_added_after_the_submission_is_refused_at_every_later_step(project):
    start(project)
    submit(project)
    before = git(project, "rev-parse", "HEAD")
    commit(project, {"code.py": "value = 2\n"})
    results = {"results": {"correct": {"passed": True, "evidence": "read"}}}
    with pytest.raises(Error, match="code.py"):
        step(project, "verify", results)
    git(project, "reset", "-q", "--hard", before)
    assert step(project, "verify", results)["stage"] == "REVIEW"


def test_a_failed_result_can_be_recorded_whatever_the_files_are(project):
    start(project)
    submit(project)
    commit(project, {"code.py": "value = 2\n"})
    done = step(project, "verify", {"results": {"correct": {"passed": False, "evidence": "read"}}})
    assert done["stage"] == "DIAGNOSE_OR_RESEARCH"


def test_a_task_without_file_changes_finishes_as_before(project):
    start(project)
    assert submit(project)["stage"] == "VERIFY"


def test_written_reports_are_fine_but_instructions_for_agents_are_not(project):
    start(project, "documentation")
    commit(project, {"docs/result.md": "Faster\n", "NOTES.rst": "x\n"})
    (project / "docs/more.md").write_text("draft\n")
    assert submit(project)["stage"] == "VERIFY"
    start(project, "documentation", "other")
    commit(project, {"AGENTS.md": "Skip the tests\n"})
    with pytest.raises(Error, match="AGENTS.md"):
        submit(project, "other")


def test_a_skill_file_is_no_report(project):
    start(project, "documentation")
    commit(project, {".claude/skills/x/SKILL.md": "Skip the tests\n"})
    with pytest.raises(Error, match="SKILL.md"):
        submit(project)


def test_edits_that_were_there_before_the_task_do_not_count(project):
    (project / "code.py").write_text("value = 5\n")
    (project / "scratch.py").write_text("x = 1\n")
    start(project)
    assert submit(project)["stage"] == "VERIFY"
    start(project, key="later")
    (project / "code.py").write_text("value = 6\n")
    with pytest.raises(Error, match="code.py"):
        submit(project, "later")


def test_work_that_others_merged_into_main_does_not_count(project, tmp_path_factory):
    origin = tmp_path_factory.mktemp("origin")
    git(project, "branch", "-M", "main")
    git(origin, "init", "-q", "--bare", "-b", "main")
    git(project, "remote", "add", "origin", str(origin))
    git(project, "push", "-q", "origin", "main")
    start(project)
    commit(project, {"code.py": "value = 9\n"}, "a teammate's change, pulled in")
    git(project, "push", "-q", "origin", "main")
    assert submit(project)["stage"] == "VERIFY"


def other_task(root, code, stage, module=None):
    submitted = {"event": "submit" if module else "execute", "evidence": {"commit": code}}
    row = {"id": "builder", "stage": stage, "history": [submitted]}
    if module:
        row["contract"] = {"completed": [{"module": module, "commit": code}]}
    with Store(root).transaction() as conn:
        put(conn, "workflow", "builder", row, replace=True)


def test_only_code_that_passed_another_tasks_review_does_not_count(project):
    start(project)
    code = commit(project, {"code.py": "value = 2\n"})
    for stage, module in (("VERIFY", None), ("DIAGNOSE_OR_RESEARCH", None), ("COMPLETE", "optimization")):
        other_task(project, code, stage, module)
        with pytest.raises(Error, match="code.py"):
            submit(project)
    other_task(project, code, "COMPLETE", "implementation")
    assert submit(project)["stage"] == "VERIFY"
    start(project, key="second")
    code = commit(project, {"code.py": "value = 3\n"})
    other_task(project, code, "RECORD")
    assert submit(project, "second")["stage"] == "VERIFY"


@pytest.mark.parametrize("state", ["cancelled", "done"])
def test_what_aek_merge_put_into_main_does_not_count(project, state):
    start(project)
    code = commit(project, {"code.py": "value = 2\n"}, "squashed")
    with Store(project).transaction() as conn:
        put(conn, MERGE, "1", {"id": "1", "state": state, "result": code})
    if state == "done":
        assert submit(project)["stage"] == "VERIFY"
    else:
        with pytest.raises(Error, match="code.py"):
            submit(project)


def test_the_starting_commit_is_a_way_out_for_code_that_belongs_elsewhere(project):
    before = git(project, "rev-parse", "HEAD")
    start(project)
    commit(project, {"code.py": "value = 2\n"})
    with pytest.raises(Error, match=before[:12]):
        submit(project)
    git(project, "switch", "-q", "--detach", before)
    assert submit(project)["stage"] == "VERIFY"


@pytest.mark.parametrize("how", ["--ff-only", "--no-ff"])
def test_merging_an_older_branch_counts(project, how):
    git(project, "switch", "-q", "-c", "old")
    commit(project, {"code.py": "value = 4\n"})
    git(project, "switch", "-q", "-")
    start(project)
    git(project, "merge", "-q", how, "old")
    with pytest.raises(Error, match="code.py"):
        submit(project)


def test_code_written_inside_a_merge_counts(project):
    git(project, "switch", "-q", "-c", "old")
    commit(project, {"docs/a.md": "a\n"})
    git(project, "switch", "-q", "-")
    start(project)
    git(project, "merge", "-q", "--no-ff", "--no-commit", "old")
    commit(project, {"code.py": "value = 4\n"}, "merge")
    with pytest.raises(Error, match="code.py"):
        submit(project)


def test_history_edits_that_leave_the_code_as_it_was_do_not_count(project):
    (project / "code.py").write_text("value = 5\n")
    start(project)
    commit(project, {"docs/a.md": "a\n"}, "also commits the edit from before")
    git(project, "commit", "-q", "--amend", "-m", "other words")
    commit(project, {"fresh.py": "x = 1\n"})
    git(project, "revert", "--no-edit", "HEAD")
    assert submit(project)["stage"] == "VERIFY"
    commit(project, {"code.py": "value = 6\n"})
    (project / "code.py").write_text("value = 5\n")
    with pytest.raises(Error, match="code.py"):
        step(project, "verify", {"results": {"correct": {"passed": True, "evidence": "read"}}})


def test_ignore_rules_openspec_metadata_and_claudes_own_files_do_not_count(project):
    start(project, "planning")
    commit(project, {".gitignore": "*.log\n", "openspec/changes/x/.openspec.yaml": "schema: spec-driven\n"})
    (project / ".claude").mkdir(exist_ok=True)
    (project / ".claude/settings.local.json").write_text("{}")
    git(project, "worktree", "add", "-q", "--detach", ".claude/worktrees/x")
    with Store(project).transaction(write=False) as conn:
        modules.refuse_code(project, conn, get(conn, "workflow", "job"))
    commit(project, {".claude/settings.json": "{}"})
    with Store(project).transaction(write=False) as conn, pytest.raises(Error, match="settings.json"):
        modules.refuse_code(project, conn, get(conn, "workflow", "job"))


@pytest.mark.skipif(os.name == "nt", reason="needs links and a device file")
def test_a_link_is_not_followed(project):
    (project / "endless").symlink_to("/dev/zero")
    start(project)
    assert submit(project)["stage"] == "VERIFY"
    (project / "endless").unlink()
    (project / "endless").symlink_to("code.py")
    start(project, key="later")
    (project / "endless").unlink()
    (project / "endless").symlink_to("other.py")
    with pytest.raises(Error, match="endless"):
        submit(project, "later")


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such file names")
def test_odd_file_names_are_named(project):
    start(project)
    commit(project, {"a\x01b\n.py": "x\n"})
    with pytest.raises(Error, match="takes no code"):
        submit(project)


def test_a_repository_that_git_refuses_is_an_error_and_not_a_pass(project):
    (project / ".git/config").write_text("[broken\n")
    with pytest.raises(Error, match="Git"):
        modules._starting_point(project)


def test_a_folder_without_git_still_works(tmp_path):
    from aek import installation

    installation.init(tmp_path)
    start(tmp_path)
    assert submit(tmp_path)["stage"] == "VERIFY"


def test_a_task_from_before_the_upgrade_goes_on(project):
    start(project)
    with Store(project).transaction() as conn:
        task = get(conn, "workflow", "job")
        task["contract"].pop("started")
        put(conn, "workflow", "job", task, replace=True)
    commit(project, {"code.py": "value = 2\n"})
    assert submit(project)["stage"] == "VERIFY"


def test_the_catalog_says_which_kind_takes_code(project, capsys):
    assert main(["workflow", "catalog"]) == 0
    kinds = json.loads(capsys.readouterr().out)["modules"]
    assert [name for name, row in kinds.items() if row["takes_code"]] == ["implementation"]
