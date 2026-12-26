"""The owner approves a plan before work is submitted, and small jobs skip the separate reviewer."""

# ruff: noqa: F811 - pytest finds the imported fixtures by name

import json
import subprocess

import pytest
from test_agent_notes import HANDOFF, PASS, team  # noqa: F401

from aek import plan_yes, workflow
from aek.cli import main
from aek.core import Error, get, put

WORK = {"summary": "Done"}


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                          check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()


def commit(root, files, message="change"):
    for name, content in files.items():
        path = root / name
        if content is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", message)
    return git(root, "rev-parse", "HEAD")


TESTS = "def test_a():\n    assert True\n\n\ndef test_b():\n    assert True\n"


@pytest.fixture
def repo(project):
    root, store = project
    git(root, "init", "-q", "-b", "main")
    commit(root, {"src/app.py": "A = 1\n", "tests/test_app.py": TESTS, "logo.png": b"\x89PNG\0\1", "docs/a.md": "a\n"})
    git(root, "switch", "-q", "-c", "task/one")
    return root, store


def step(repo, event, data, key="job", **more):
    root, store = repo
    with store.transaction() as conn:
        return workflow.advance(conn, root, key, event, data, **more)


def task(repo, key="job"):
    with repo[1].transaction(write=False) as conn:
        return get(conn, "workflow", key)


def yes(repo, key="job", *, reviewer=False):
    root, store = repo
    with store.transaction() as conn:
        shown = plan_yes.approve(root, conn, "sample", key, reviewer=reviewer)
        return plan_yes.approve(root, conn, "sample", key, reviewer=reviewer, approver="Aditya", approval=shown["digest"])


def plan(repo, *steps, key="job", mark="one"):
    if task(repo, key) is None:
        with repo[1].transaction() as conn:
            workflow.create(conn, key, "Change A", ["A is 2"], {}, project="sample")
        step(repo, "understand", {"scope": "app"}, key)
    step(repo, "diagnose", {"observation": "o", "hypothesis": mark, "experiment": mark, "result": mark,
                            "evidence": mark}, key)
    return step(repo, "plan", {"steps": list(steps), "revision_reason": mark}, key)


def small(repo, *steps, key="job", **more):
    with repo[1].transaction() as conn:
        return workflow.create_small(conn, repo[0], key, "Change A", ["A is 2"], list(steps or ["Set A"]), {},
                                     project="sample", **more)


def verify(repo, passed=True, **more):
    return step(repo, "verify", {"results": {"A is 2": {"passed": passed, "evidence": "ran it"}}}, **more)


ACCEPT = {"disposition": "accepted", "reviewer": "me", "evidence": "read it"}


# The plan yes


def test_work_is_not_submitted_without_a_yes(repo):
    plan(repo, "Set A")
    with pytest.raises(Error, match="has not approved this plan.*aek workflow approve job"):
        step(repo, "execute", WORK)
    assert task(repo)["stage"] == "EXECUTE" and task(repo)["attempt"] == 0
    yes(repo)
    assert step(repo, "execute", WORK)["stage"] == "VERIFY"


def test_a_preview_approves_nothing_and_a_wrong_digest_is_refused(repo):
    plan(repo, "Set A")
    root, store = repo
    with store.transaction() as conn:
        shown = plan_yes.approve(root, conn, "sample", "job")
        assert shown["state"] == "preview" and shown["plan"] == {"steps": ["Set A"]} and shown["criteria"] == ["A is 2"]
        assert shown["size"] == "normal" and shown["reviewer"] == "separate verifier"
        with pytest.raises(Error, match="fresh preview"):
            plan_yes.approve(root, conn, "sample", "job", approver="Aditya", approval="0" * 64)
        with pytest.raises(Error, match="Approver"):
            plan_yes.approve(root, conn, "sample", "job", approval=shown["digest"])
    with pytest.raises(Error, match="has not approved"):
        step(repo, "execute", WORK)


def test_a_changed_step_needs_a_new_yes_and_the_same_steps_do_not(repo):
    plan(repo, "Set A", "Test A")
    old = yes(repo)
    step(repo, "rediagnose", {"reason": "again"})
    plan(repo, "Set A", "Test A", mark="two")
    assert step(repo, "execute", WORK)["stage"] == "VERIFY"
    verify(repo, passed=False)
    plan(repo, "Set A", "Skip the test", mark="three")
    with pytest.raises(Error, match="changed since the owner approved it"):
        step(repo, "execute", WORK)
    with repo[1].transaction() as conn, pytest.raises(Error, match="fresh preview"):
        plan_yes.approve(repo[0], conn, "sample", "job", approver="Aditya", approval=old["approval"])
    assert yes(repo)["history"][0]["plan"] == {"steps": ["Set A", "Test A"]}
    step(repo, "execute", WORK)


def test_the_order_of_steps_and_other_criteria_count_as_a_change(repo):
    plan(repo, "Set A", "Test A")
    yes(repo)
    step(repo, "rediagnose", {"reason": "again"})
    plan(repo, "Test A", "Set A", mark="two")
    with pytest.raises(Error, match="changed"):
        step(repo, "execute", WORK)
    yes(repo)
    with repo[1].transaction() as conn:
        put(conn, "workflow", "job", task_with(conn, criteria=["A is 3"]), replace=True)
    with pytest.raises(Error, match="changed"):
        step(repo, "execute", WORK)


def task_with(conn, **changes):
    return get(conn, "workflow", "job") | changes


def test_a_plan_can_only_be_approved_once_there_is_one(repo):
    with repo[1].transaction() as conn:
        workflow.create(conn, "job", "Change A", ["A is 2"], {}, project="sample")
        with pytest.raises(Error, match="Plan the work first"):
            plan_yes.approve(repo[0], conn, "sample", "job")


def test_a_changed_openspec_plan_needs_a_new_yes(repo):
    root, store = repo
    base = root / "openspec/changes/big"
    (base / "specs/app").mkdir(parents=True)
    for name in ("proposal", "design", "tasks"):
        (base / f"{name}.md").write_text(f"# {name}\n")
    (base / "specs/app/spec.md").write_text("# spec\n")
    with store.transaction() as conn:
        workflow.approve_plan(conn, root, "big", "Aditya")
        workflow.create(conn, "job", "Change A", ["A is 2"], {}, "big", project="sample")
    step(repo, "understand", {"scope": "app"})
    plan(repo)
    yes(repo)
    (base / "design.md").write_text("# another design\n")
    with store.transaction() as conn:
        with pytest.raises(Error, match="OpenSpec plan changed"):
            plan_yes.approve(root, conn, "sample", "job")
        workflow.approve_plan(conn, root, "big", "Aditya")
    step(repo, "rediagnose", {"reason": "new design"})
    plan(repo, mark="two")
    with pytest.raises(Error, match="changed since the owner approved it"):
        step(repo, "execute", WORK)


def test_the_builder_cannot_hand_over_work_without_a_yes(team):
    team.join("lead", "builder-1", "verifier")
    team.step("rediagnose", {"reason": "other steps"}, "--as", team.who["lead"])
    team.diagnose(["Another way"], "--as", team.who["lead"], mark="two", approve=False)
    team.commit("builder-1", 2)
    text = team.no("builder-1", "note", "send", "handoff", "--to", "verifier", "--commit", "HEAD",
                   "--as", team.who["builder-1"], text=HANDOFF)
    assert "changed since the owner approved it" in text
    assert team.task()["stage"] == "EXECUTE"


def test_the_command_line_and_the_resume_view(repo, capsys):
    root, _ = repo

    def call(*args):
        code = main(["--root", str(root), "workflow", *args])
        out, err = capsys.readouterr()
        return code, json.loads(out) if code == 0 else err

    code, result = call("start", "job", "--small", "--objective", "Change A", "--criterion", "A is 2", "--step", "Set A")
    assert code == 0 and result["stage"] == "EXECUTE"
    assert "The owner has not approved this plan" in str(call("context", "job", "--resume")[1]["checks_to_resolve"])
    shown = call("approve", "job")[1]
    assert (shown["size"], shown["reviewer"]) == ("small", "the owner reads the change")
    asked = call("approve", "job", "--reviewer")[1]
    assert asked["reviewer"] == "separate verifier" and asked["digest"] != shown["digest"]
    assert call("approve", "job", "--approve", shown["digest"], "--approved-by", "Aditya")[0] == 0
    assert "has not approved" not in str(call("context", "job", "--resume")[1]["checks_to_resolve"])
    assert call("start", "two", "--objective", "x", "--criterion", "y", "--step", "z")[0] == 2


# Small jobs


def test_a_small_job_goes_straight_to_the_yes_and_needs_no_verifier(repo):
    assert small(repo)["stage"] == "EXECUTE"
    with pytest.raises(Error, match="has not approved"):
        step(repo, "execute", WORK)
    yes(repo)
    code = commit(repo[0], {"src/app.py": "A = 2\n", "tests/test_app.py": TESTS + "\n\ndef test_c():\n    assert 1\n"})
    evidence = step(repo, "execute", WORK)["history"][-1]["evidence"]
    assert evidence["commit"] == code
    assert evidence["needs_verifier"] == [] and evidence["changed_lines"] == 6
    assert verify(repo)["stage"] == "REVIEW"
    assert step(repo, "review", ACCEPT)["stage"] == "RECORD"


@pytest.mark.parametrize("change", [
    {"steps": []}, {"steps": ["a", "b", "c", "d"]}, {"criteria": ["a", "b"]}, {"data": {"risk": 2}},
    {"data": {"complexity": 3}},
])
def test_a_small_job_has_one_criterion_and_up_to_three_steps(repo, change):
    values = {"criteria": ["A is 2"], "steps": ["Set A"], "data": {}} | change
    with repo[1].transaction() as conn, pytest.raises(Error, match="small job"):
        workflow.create_small(conn, repo[0], "job", "Change A", values["criteria"], values["steps"], values["data"],
                              project="sample")
    assert task(repo) is None


def test_a_failed_small_job_goes_back_to_diagnosis_and_can_grow(repo):
    small(repo)
    yes(repo)
    commit(repo[0], {"src/app.py": "A = 3\n"})
    step(repo, "execute", WORK)
    assert verify(repo, passed=False)["stage"] == "DIAGNOSE_OR_RESEARCH"
    plan(repo, "a", "b", "c", "d", mark="two")
    with pytest.raises(Error, match="changed"):
        step(repo, "execute", WORK)
    grown = yes(repo)
    assert (grown["size"], grown["reviewer"]) == ("normal", "separate verifier")


BIG = "".join(f"B{number} = 1\n" for number in range(101))
CASES = {
    "too big": ({"src/app.py": "A = 1\n" + BIG}, "101 changed lines"),
    "removed test": ({"tests/test_app.py": TESTS[:30]}, "existing test"),
    "weakened test": ({"tests/test_app.py": TESTS.replace("assert True", "pass", 1)}, "existing test"),
    "deleted test": ({"tests/test_app.py": None}, "existing test"),
    "skipped test": ({"tests/test_new.py": "import pytest\npytestmark = pytest.mark.skip\n"}, "skip"),
    "binary": ({"logo.png": b"\x89PNG\0\2"}, "not text"),
    "hidden binary": ({".gitattributes": "*.bin diff\n", "a.bin": b"a\0b\n"}, "not text"),
    "long line": ({"src/app.py": "A = '" + "x" * 5000 + "'\n"}, "very long line"),
    "dependency": ({"requirements-dev.txt": "evil\n"}, "dependencies"),
    "lock file": ({"web/yarn.lock": "a\n"}, "dependencies"),
    "aek settings": ({".aek/merge.toml": "small_lines = 900\n"}, "settings"),
    "claude settings": ({".Claude/hooks.json": "{}\n"}, "settings"),
    "workflow": ({".github/workflows/ci.yml": "on: push\n"}, "settings"),
    "test steering": ({"tests/conftest.py": "A = 1\n"}, "steer"),
    "replaced module": ({"pytest.py": "A = 1\n"}, "steer"),
}


@pytest.mark.parametrize("name", CASES)
def test_these_changes_need_a_verifier_even_in_a_small_job(repo, name):
    files, reason = CASES[name]
    small(repo)
    yes(repo)
    commit(repo[0], files)
    result = step(repo, "execute", WORK)
    assert any(reason in row for row in result["history"][-1]["evidence"]["needs_verifier"])
    with pytest.raises(Error, match=f"(?s)needs a separate verifier.*{reason}"):
        verify(repo)
    assert task(repo)["stage"] == "VERIFY"
    assert verify(repo, verifier=True)["stage"] == "REVIEW"
    with pytest.raises(Error, match="needs a separate verifier"):
        step(repo, "review", ACCEPT)
    assert step(repo, "review", ACCEPT, verifier=True)["stage"] == "RECORD"


def test_the_limit_is_exactly_one_hundred_lines_and_a_rename_counts_twice(repo):
    root = repo[0]
    exact = commit(root, {"src/new.py": BIG.replace("B0 = 1\n", "")})
    assert plan_yes.measure(root, exact) == {"changed_lines": 100, "needs_verifier": []}
    git(root, "switch", "-q", "main")
    commit(root, {"src/sixty.py": BIG[:7 * 10] + "".join(f"C{n} = 1\n" for n in range(50))})
    git(root, "switch", "-q", "-c", "task/two")
    git(root, "mv", "src/sixty.py", "src/moved.py")
    assert plan_yes.measure(root, commit(root, {}))["changed_lines"] == 120


def test_submodules_links_and_new_permissions_need_a_verifier(repo):
    root = repo[0]
    head = git(root, "rev-parse", "HEAD")
    git(root, "update-index", "--add", "--cacheinfo", f"160000,{head},lib")
    git(root, "commit", "-qm", "submodule")
    blob = git(root, "rev-parse", "HEAD:src/app.py")
    git(root, "update-index", "--add", "--cacheinfo", f"120000,{blob},link")
    git(root, "update-index", "--chmod=+x", "src/app.py")
    git(root, "commit", "-qm", "link")
    reasons = plan_yes.measure(root, git(root, "rev-parse", "HEAD"))["needs_verifier"]
    assert any("ordinary file" in row and row.endswith(": lib, link, src/app.py") for row in reasons)


def test_the_owners_settings_come_from_main_and_not_from_the_branch(repo):
    root = repo[0]
    git(root, "switch", "-q", "main")
    commit(root, {".aek/merge.toml": 'small_lines = 3\nverifier_paths = ["src/login", "*.sql"]\n'})
    git(root, "switch", "-q", "-c", "task/two")
    assert plan_yes.measure(root, commit(root, {"a.txt": "1\n2\n3\n"}))["needs_verifier"] == []
    code = commit(root, {"a.txt": "1\n2\n3\n4\n", "SRC/Login/check.py": "A\n", "db/new.sql": "A\n"})
    reasons = " ".join(plan_yes.measure(root, code)["needs_verifier"])
    assert "6 changed lines" in reasons and "SRC/Login/check.py" in reasons and "db/new.sql" in reasons
    loosened = commit(root, {".aek/merge.toml": "small_lines = 1000\n"})
    assert "more than 3" in " ".join(plan_yes.measure(root, loosened)["needs_verifier"])


@pytest.mark.parametrize("text", [
    "small_lines = -1\n", "small_lines = true\n", "small_lines = 'x'\n", "other = 1\n", "not toml", "verifier_paths = 'a'\n",
    "verifier_paths = ['']\n",
])
def test_unreadable_settings_mean_a_verifier(repo, text):
    root = repo[0]
    git(root, "switch", "-q", "main")
    commit(root, {".aek/merge.toml": text})
    git(root, "switch", "-q", "-c", "task/two")
    assert "merge.toml" in " ".join(plan_yes.measure(root, commit(root, {"a.txt": "1\n"}))["needs_verifier"])


def test_work_that_cannot_be_compared_with_main_needs_a_verifier(repo):
    root = repo[0]
    git(root, "switch", "-q", "main")
    assert "already on main" in " ".join(plan_yes.measure(root, commit(root, {"a.txt": "1\n"}))["needs_verifier"])
    git(root, "switch", "-q", "--orphan", "alone")
    assert "share no history" in " ".join(plan_yes.measure(root, commit(root, {"b.txt": "1\n"}))["needs_verifier"])


def test_the_owner_can_ask_for_a_reviewer_and_it_stays(repo):
    small(repo)
    assert yes(repo, reviewer=True)["reviewer"] == "separate verifier"
    assert yes(repo)["reviewer"] == "separate verifier"
    commit(repo[0], {"src/app.py": "A = 2\n"})
    step(repo, "execute", WORK)
    with pytest.raises(Error, match="the owner asked for one"):
        verify(repo)


def test_uncommitted_work_and_later_commits_are_not_passed_off_as_small(repo):
    small(repo)
    yes(repo)
    (repo[0] / "src/app.py").write_text(BIG * 2)
    with pytest.raises(Error, match="Commit the change"):
        step(repo, "execute", WORK)
    commit(repo[0], {"src/app.py": "A = 2\n"})
    step(repo, "execute", WORK)
    commit(repo[0], {"src/app.py": BIG})
    with pytest.raises(Error, match="changed after it was submitted"):
        verify(repo)


def test_a_small_job_that_outgrew_the_limit_can_still_get_its_verifier(team):
    git(team.root, "switch", "-q", "-c", "task/small")
    team.ok("lead", "workflow", "start", "small", "--small", "--objective", "Parse", "--criterion", "Minutes over 59",
            "--step", "Parse minutes")
    team.approve_test("small")
    team.approve_plan("small")
    code = commit(team.root, {"src/duration.py": "VALUE = 2\n" + BIG})
    team.ok("lead", "workflow", "step", "small", "execute", "--data", "-", text=json.dumps(WORK))
    results = json.dumps({"results": {"Minutes over 59": {"passed": True, "evidence": "ran"}}})
    row = team.ok("lead", "check", "run", "small")
    team.no("lead", "workflow", "step", "small", "verify", "--data", "-", text=results, match="needs a separate verifier")
    lead = team.ok("lead", "agent", "join", "small", "--seat", "lead")["you"]
    verifier = team.ok("verifier", "agent", "join", "small", "--seat", "verifier")["you"]
    number = team.ok("lead", "note", "send", "handoff", "--to", "verifier", "--commit", "HEAD", "--as", lead,
                     text=HANDOFF)["id"]
    team.ok("verifier", "note", "read", number, "--as", verifier)
    team.ok("verifier", "note", "done", number, "--outcome", "accepted", "--as", verifier)
    team.view(code)
    review = team.ok("verifier", "note", "send", "review", "--verdict", "pass", "--check", row["id"], "--as", verifier,
                     text=PASS.replace("**2:** passed, 90m gives 5400\n", ""))
    assert review["stage"] == "RECORD"
