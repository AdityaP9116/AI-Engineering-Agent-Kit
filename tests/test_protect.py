"""aek merge protect: a Git hook refuses every move of main that didn't go through aek merge."""

# ruff: noqa: F401, F811 - pytest finds the imported fixtures by name

import json
import os
import shutil
import subprocess
from types import SimpleNamespace

import pytest
from test_agent_notes import TASK, git, team
from test_merge import mate_pushes, shared, work

from aek import protect
from aek.approval_rule import RULES
from aek.cli import main
from aek.installation import init

HOOK = "reference-transaction"


class Repo:
    def __init__(self, root, capsys, branch="main"):
        self.root, self.branch, self.capsys = root, branch, capsys
        root.mkdir()
        git(root, "init", "-q", "-b", branch)
        git(root, "config", "user.name", "t")
        git(root, "config", "user.email", "t@example.com")
        init(root, key="sample")
        self.commit("a.txt", "one\n")
        self.commit("a.txt", "two\n")
        git(root, "switch", "-q", "-c", "side", "HEAD~1")
        self.commit("b.txt", "side\n")
        git(root, "switch", "-q", branch)
        self.before = self.tip()

    def commit(self, name, text):
        (self.root / name).write_text(text)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", f"change {name}")

    def tip(self, name=None):
        return git(self.root, "rev-parse", f"refs/heads/{name or self.branch}")

    def aek(self, *args):
        code = main(["--root", str(self.root), *args])
        said = self.capsys.readouterr()
        return code, json.loads(said.out) if code in (0, 1) and said.out else said.err

    def protect(self, *args):
        code, said = self.aek("merge", "protect", *args)
        assert code == 0, said
        return said

    def run(self, *args, root=None, text=None):
        """A Git command as a person types it, so hooks run."""
        done = subprocess.run(["git", *args], cwd=root or self.root, capture_output=True, check=False,
                              input=text.encode() if text else None,  # as bytes, or Windows would change the line ends
                              env=os.environ | {"GIT_EDITOR": "true", "GIT_SEQUENCE_EDITOR": "true"})
        return done.returncode, (done.stdout + done.stderr).decode().replace("\r\n", "\n")


@pytest.fixture
def repo(tmp_path, capsys):
    return Repo(tmp_path / "repo", capsys)


def patch(repo):
    return repo.run("format-patch", "-1", "side", "--stdout")[1]


WAYS = {
    "commit": [["commit", "--allow-empty", "-m", "x"]],
    "commit --no-verify": [["commit", "--no-verify", "--allow-empty", "-m", "x"]],
    "amend": [["commit", "--amend", "-m", "x"]],
    "merge commit": [["merge", "--no-edit", "side"]],
    "merge squash": [["merge", "--squash", "side"], ["commit", "-m", "x"]],
    "fast-forward": [["switch", "-q", "-c", "ahead"], ["commit", "-q", "--allow-empty", "-m", "x"], ["switch", "-q", "main"],
                     ["merge", "--ff-only", "ahead"]],
    "cherry-pick": [["cherry-pick", "side"]],
    "revert": [["revert", "--no-edit", "HEAD"]],
    "rebase": [["rebase", "side"]],
    "am": [["am"]],
    "reset": [["reset", "--hard", "HEAD~1"]],
    "soft reset": [["reset", "--soft", "side"]],
    "branch -f": [["switch", "-q", "side"], ["branch", "-f", "main", "side"]],
    "branch -D": [["switch", "-q", "side"], ["branch", "-D", "main"]],
    "branch -D when packed": [["pack-refs", "--all"], ["switch", "-q", "side"], ["branch", "-D", "main"]],
    "branch -m": [["branch", "-m", "main", "other"]],
    "branch -M": [["switch", "-q", "side"], ["branch", "-M", "side", "main"]],
    "switch -C": [["switch", "-C", "main", "side"]],
    "checkout -B": [["checkout", "-B", "main", "side"]],
    "update-ref": [["update-ref", "refs/heads/main", "side"]],
    "update-ref -d": [["update-ref", "-d", "refs/heads/main"]],
    "update-ref -d when packed": [["pack-refs", "--all"], ["update-ref", "-d", "refs/heads/main", "main"]],
    "update-ref --stdin": [["update-ref", "--stdin"]],
    "push to itself": [["switch", "-q", "side"], ["push", ".", "+side:main"]],
    "fetch from itself": [["switch", "-q", "side"], ["fetch", ".", "+side:main"]],
    "pull from elsewhere": [["pull", "--no-rebase", "--no-edit", ".", "side"]],
}


@pytest.mark.parametrize("way", WAYS)
def test_git_cannot_move_main(repo, way):
    repo.protect()
    text = {"am": patch(repo), "update-ref --stdin": "update refs/heads/main refs/heads/side\n"}.get(way)
    *first, last = WAYS[way]
    for args in first:
        assert repo.run(*args)[0] == 0, args
    code, said = repo.run(*last, text=text)
    assert code != 0 and repo.tip() == repo.before, said
    assert 'main only moves through "aek merge"' in said


@pytest.mark.parametrize("way", [way for way in WAYS if "packed" not in way])
def test_the_same_commands_do_move_main_without_the_hook(repo, way):
    """Or the test above would prove nothing."""
    text = {"am": patch(repo), "update-ref --stdin": "update refs/heads/main refs/heads/side\n"}.get(way)
    for args in WAYS[way]:
        code, said = repo.run(*args, text=text)
        assert code == 0, said
    assert repo.run("rev-parse", "--verify", "-q", "refs/heads/main")[1].strip() != repo.before


def test_other_work_goes_on(repo):
    repo.protect()
    for args in (["switch", "-q", "side"], ["commit", "-q", "--allow-empty", "-m", "x"], ["rebase", "main"], ["tag", "v1"],
                 ["branch", "-m", "side", "renamed"], ["branch", "main2"], ["branch", "-D", "main2"], ["merge", "main"],
                 ["update-ref", "refs/heads/main", "main"], ["pack-refs", "--all"], ["gc", "-q", "--prune=now"],
                 ["switch", "-q", "main"], ["stash", "list"], ["reset", "--hard", "HEAD"]):
        code, said = repo.run(*args)
        assert code == 0, (args, said)
    assert repo.tip() == repo.before
    code, said = repo.run("commit", "--allow-empty", "-m", "x")
    assert code and repo.tip() == repo.before, "also after packing"


def test_a_worktree_is_covered(repo, tmp_path):
    repo.protect()
    assert repo.run("switch", "-q", "side")[0] == 0
    assert repo.run("worktree", "add", "-q", str(tmp_path / "copy"), "main")[0] == 0
    assert repo.run("commit", "--allow-empty", "-m", "x", root=tmp_path / "copy")[0] != 0
    assert repo.run("switch", "-q", "-c", "new", root=tmp_path / "copy")[0] == 0
    assert repo.run("commit", "-q", "--allow-empty", "-m", "x", root=tmp_path / "copy")[0] == 0
    assert repo.tip() == repo.before


@pytest.mark.parametrize("branch", ["master", "release/1.0+x", "Trunk"])
def test_it_uses_the_projects_own_branch(tmp_path, capsys, branch):
    repo = Repo(tmp_path / "repo", capsys)
    git(repo.root, "branch", "-m", "main", branch)
    repo.branch = branch
    if branch != "master":
        git(repo.root, "init", "-q", "--bare", "-b", branch, str(tmp_path / "origin.git"))
        git(repo.root, "remote", "add", "origin", str(tmp_path / "origin.git"))
        git(repo.root, "push", "-q", "origin", branch)
        git(repo.root, "remote", "set-head", "origin", branch)
    assert repo.protect()["branch"] == branch
    code, said = repo.run("commit", "--allow-empty", "-m", "x")
    assert code and f'{branch} only moves through "aek merge"' in said and repo.tip() == repo.before
    assert repo.run("branch", "main", "side")[0] == 0, "main is an ordinary branch here"
    assert repo.run("branch", "releasex1x0+x", "side")[0] == 0


def test_the_name_is_compared_without_case(repo):
    repo.protect()
    assert repo.run("update-ref", "refs/heads/MAIN", "side")[0] != 0


def test_a_project_without_a_commit_is_refused(tmp_path, capsys):
    root = tmp_path / "new"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    init(root, key="sample")
    code = main(["--root", str(root), "merge", "protect"])
    assert code == 2 and "commit" in capsys.readouterr().err


# With GitHub


def test_catching_up_with_origin_works_and_nothing_else(shared):
    shared.card("protect", target=None)
    repo = SimpleNamespace(run=lambda *args: subprocess.run(["git", *args], cwd=shared.root, capture_output=True,
                                                                      encoding="utf-8", check=False))
    assert repo.run("switch", "-q", "main").returncode == 0
    theirs = mate_pushes(shared)
    done = repo.run("pull", "-q", "--ff-only")
    if done.returncode:  # no upstream is set
        assert repo.run("fetch", "-q", "origin").returncode == 0
        done = repo.run("merge", "--ff-only", "origin/main")
    assert done.returncode == 0 and shared.tip() == theirs, done.stderr
    assert repo.run("reset", "-q", "--hard", "HEAD~1").returncode != 0 and shared.tip() == theirs
    git(shared.root, "switch", "-q", "task/parse")
    git(shared.root, "commit", "-q", "--allow-empty", "-m", "mine")
    git(shared.root, "switch", "-q", "main")
    assert repo.run("merge", "--no-edit", "task/parse").returncode != 0 and shared.tip() == theirs


@pytest.mark.parametrize("kind", ["work", "shared"])
def test_aek_merge_itself_still_works(request, kind):
    work = request.getfixturevalue(kind)
    work.ready()
    work.card("protect", target=None)
    card = work.card()
    assert "warning" not in card
    assert work.yes(card)["state"] == "done" and work.tip() == card["result"]


# Installing it


def test_it_says_what_it_covers_and_can_run_twice(repo):
    first = repo.protect()
    assert first["covers"].startswith("This copy of the project") and "git push" in first["covers"]
    path = repo.root / ".git/hooks" / HOOK
    raw = path.read_bytes()
    assert b"\r" not in raw and (os.name == "nt" or os.access(path, os.X_OK))
    assert repo.protect()["since"] == first["since"] and path.read_bytes() == raw


def test_a_hook_that_is_already_there_is_never_replaced(repo):
    path = repo.root / ".git/hooks" / HOOK
    path.parent.mkdir(exist_ok=True)
    path.write_text("#!/bin/sh\nexit 0\n")
    code, said = repo.aek("merge", "protect")
    assert code == 2 and HOOK in said and path.read_text() == "#!/bin/sh\nexit 0\n"
    path.unlink()
    repo.protect()
    path.write_text(path.read_text() + "# mine\n")
    code, said = repo.aek("merge", "protect")
    assert code == 2 and "# mine" in path.read_text()
    code, said = repo.aek("merge", "protect", "--off")
    assert code == 2 and path.exists()


def test_another_hooks_folder_such_as_huskys_stops_it(repo):
    git(repo.root, "config", "core.hooksPath", ".husky/_")
    code, said = repo.aek("merge", "protect")
    assert code == 2 and "core.hooksPath" in said and ".husky/_" in said
    assert not (repo.root / ".git/hooks" / HOOK).exists()


def test_a_newer_hook_replaces_aeks_own_older_one(repo):
    repo.protect()
    path = repo.root / ".git/hooks" / HOOK
    path.write_bytes(protect.sealed("#!/bin/sh\n", "exit 0\n"))
    assert protect.problem(repo.root) and repo.protect()
    assert protect.problem(repo.root) is None and repo.run("commit", "--allow-empty", "-m", "x")[0] != 0


def test_it_can_be_turned_off(repo):
    since = repo.protect()["since"]
    repo.protect("--off")
    assert repo.run("commit", "-q", "--allow-empty", "-m", "x")[0] == 0
    assert protect.problem(repo.root) is None, "off on purpose needs no warning"
    assert repo.aek("merge", "history")[1]["since"] == since


# Warnings


def warned(repo):
    code, brief = repo.aek("context", "brief", "--level", "1")
    assert code == 0, brief
    code, valid = repo.aek("validate")
    return brief.get("merge_check", {}).get("warning"), valid["merge_check"]


def test_projects_that_never_turned_it_on_hear_nothing(repo):
    assert warned(repo) == (None, None)


@pytest.mark.parametrize("how", ["deleted", "husky", "changed", "not executable"])
def test_a_hook_that_git_would_not_run_is_reported(repo, how):
    repo.protect()
    assert warned(repo) == (None, None)
    path = repo.root / ".git/hooks" / HOOK
    if how == "deleted":
        path.unlink()
    elif how == "husky":
        git(repo.root, "config", "core.hooksPath", ".husky/_")
    elif how == "changed":
        path.write_text("#!/bin/sh\nexit 0\n")
    elif os.name == "nt":
        pytest.skip("Windows has no such permission")
    else:
        path.chmod(0o644)
    brief, valid = warned(repo)
    assert brief == valid and "aek merge protect" in brief


def test_a_fresh_clone_is_told_when_the_project_asks_for_it(repo, tmp_path, capsys):
    (repo.root / ".aek/merge.toml").write_text("protect = true\n")
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "ask for it")
    git(repo.root, "clone", "-q", str(repo.root), str(tmp_path / "clone"))
    assert main(["--root", str(tmp_path / "clone"), "init", "--no-central"]) == 0
    capsys.readouterr()
    copy = SimpleNamespace(root=tmp_path / "clone", aek=lambda *args: Repo.aek(copy, *args), capsys=capsys)
    assert all("aek merge protect" in said for said in warned(copy))


def test_the_merge_card_says_when_main_is_open(work):
    work.ready()
    assert "aek merge protect" in work.card()["warning"]


# What a refusal says


def test_a_refusal_says_how_to_go_on(repo):
    repo.protect()
    (repo.root / "a.txt").write_text("three\n")
    assert "git switch -c task/NAME" in repo.run("commit", "-am", "x")[1]
    assert repo.run("switch", "-q", "-c", "task/x")[0] == 0 and repo.run("commit", "-qam", "x")[0] == 0
    assert repo.run("switch", "-q", "main")[0] == 0
    for args, way_out in ((["rebase", "side"], "git rebase --abort"), (["am"], "git am --abort")):
        said = repo.run(*args, text=patch(repo))[1]
        assert way_out in said
        assert repo.run(*way_out.split()[1:])[0] == 0
        assert repo.tip() == repo.before and repo.run("status", "--porcelain")[1] == ""


@pytest.mark.parametrize("args", [["merge", "--no-edit", "side"], ["cherry-pick", "side"]])
def test_the_way_out_it_names_works_after_a_half_done_step(repo, args):
    repo.protect()
    said = repo.run(*args)[1]
    outs = [line.split(": ")[-1].strip() for line in said.splitlines() if line.startswith("aek:") and "--abort" in line]
    assert outs == [f"git {args[0]} --abort"], said
    assert repo.run(*outs[0].split()[1:])[0] == 0, said
    assert repo.tip() == repo.before and repo.run("status", "--porcelain")[1] == ""


def test_a_refused_revert_leaves_its_change_to_take_along(repo):
    repo.protect()
    assert "git switch -c task/NAME" in repo.run("revert", "--no-edit", "HEAD")[1]
    assert repo.run("switch", "-q", "-c", "task/x")[0] == 0 and repo.run("commit", "-qm", "x")[0] == 0


def test_a_branch_name_lost_by_a_refused_rename_can_be_restored(repo):
    side = repo.tip("side")
    repo.protect()
    repo.run("switch", "-q", "-c", "third")
    said = repo.run("branch", "-M", "side", "main")[1]
    assert f"git branch NAME {side}" in said
    if repo.run("rev-parse", "--verify", "-q", "refs/heads/side")[0]:
        assert repo.run("branch", "side", side)[0] == 0
    assert repo.tip("side") == side and repo.tip() == repo.before


# History


def test_history_starts_where_protection_began(repo):
    assert repo.aek("merge", "history")[1]["since"] is None
    assert repo.protect()["since"] == repo.before
    assert repo.run("-c", "core.hooksPath=/dev/null", "commit", "-q", "--allow-empty", "-m", "around it")[0] == 0
    history = repo.aek("merge", "history")[1]
    assert history["since"] == repo.before and [row["commit"] for row in history["not_through_aek"]] == [repo.tip()]
    brief = repo.aek("context", "brief", "--level", "1")[1]
    assert brief["merge_check"]["not_through_aek"] == 1
    assert repo.protect()["since"] == repo.before, "running it again hides nothing"
    assert repo.protect("--restart")["since"] == repo.tip()
    history = repo.aek("merge", "history")[1]
    assert history["not_through_aek"] == [] and history["restarts"] == 1


def test_history_lists_what_git_does_not_tell_the_hook(repo):
    """git branch -C writes the branch without asking any hook."""
    repo.protect()
    repo.run("switch", "-q", "side")
    assert repo.run("branch", "-C", "side", "main")[0] == 0 and repo.tip() != repo.before
    assert [row["commit"] for row in repo.aek("merge", "history")[1]["not_through_aek"]] == [repo.tip()]


def test_a_merge_through_aek_is_not_listed(work):
    work.ready()
    work.card("protect", target=None)
    work.yes(work.card())
    code = work.team.ok("lead", "context", "brief", "--level", "1")
    assert work.card("history", target=None)["not_through_aek"] == [] and "merge_check" not in code


def test_claude_code_asks_before_the_hook_is_turned_off():
    for shell in ("Bash", "PowerShell"):
        assert {f"{shell}(* {words}*)" for words in ("core.hooksPath", "merge protect *--off", "merge protect *--restart")} <= set(RULES)


# Found by a fresh reviewer


def cloned(repo, tmp_path, *args):
    """A copy of the project made from a bare origin, with protection on."""
    git(repo.root, "clone", "-q", "--bare", str(repo.root), str(tmp_path / "origin.git"))
    git(repo.root, "clone", "-q", *args, str(tmp_path / "origin.git"), str(tmp_path / "clone"))
    copy = object.__new__(Repo)
    copy.root, copy.branch, copy.capsys = tmp_path / "clone", "main", repo.capsys
    git(copy.root, "config", "user.name", "t")
    git(copy.root, "config", "user.email", "t@example.com")
    init(copy.root, key="sample")
    copy.protect()
    return copy


def test_a_project_without_git_keeps_its_brief(tmp_path, capsys):
    init(tmp_path, key="sample")
    assert main(["--root", str(tmp_path), "context", "brief", "--level", "1"]) == 0
    assert "merge_check" not in json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("text", ["protect = \n", 'branch = "trunk"\n'])
def test_settings_that_aek_cannot_use_are_reported_where_protection_is_on(repo, text):
    (repo.root / ".aek/merge.toml").write_text(text)
    repo.run("add", "-A")
    assert repo.protect()["on"]
    assert repo.run("-c", "core.hooksPath=/dev/null", "commit", "-qm", "settings")[0] == 0
    assert all("could not check main" in said for said in warned(repo))


@pytest.mark.parametrize("args", [["switch", "main"], ["branch", "main", "origin/main"], ["worktree", "add", "../x", "main"]])
def test_a_copy_without_a_local_main_can_create_it_from_origin(repo, tmp_path, args):
    copy = cloned(repo, tmp_path, "-b", "side")
    assert copy.run("branch", "main", "side")[0] != 0
    code, said = copy.run(*args)
    assert code == 0 and copy.tip() == repo.before, said


def test_a_refused_fetch_into_main_says_to_fetch_first(repo, tmp_path):
    copy = cloned(repo, tmp_path)
    git(repo.root, "remote", "add", "origin", str(tmp_path / "origin.git"))
    repo.commit("a.txt", "three\n")
    git(repo.root, "push", "-q", "origin", "main")
    assert copy.run("switch", "-q", "-c", "work")[0] == 0
    code, said = copy.run("fetch", "origin", "main:main")
    if code:
        assert "git fetch origin" in said
        assert copy.run("fetch", "-q", "origin")[0] == 0 and copy.run("fetch", "origin", "main:main")[0] == 0
    assert copy.tip() == repo.tip()


def test_a_refused_reset_says_that_files_changed_and_how_to_drop_it(repo):
    repo.protect()
    said = repo.run("reset", "--hard", "HEAD~1")[1]
    assert "git status" in said and "git reset --hard" in said
    assert repo.run("reset", "-q", "--hard")[0] == 0 and repo.run("status", "--porcelain")[1] == ""


def test_a_refused_rename_of_the_current_branch_names_it_and_nothing_else(repo):
    side = repo.tip("side")
    repo.protect()
    repo.run("switch", "-q", "side")
    said = repo.run("branch", "-M", "side", "main")[1]
    assert f"git branch side {side}" in said and "switch -c" not in said
    assert repo.run("branch", "side", side)[0] == 0 and repo.run("status", "--porcelain")[1] == ""
    assert repo.run("switch", "-q", "main")[0] == 0
    said = repo.run("commit", "--allow-empty", "-m", "real")[1]
    assert side not in said, "the leftovers of the rename say nothing about a later refusal"


def test_history_shows_that_main_went_back_behind_its_start(repo):
    repo.protect()
    assert repo.run("-c", "core.hooksPath=/dev/null", "reset", "-q", "--hard", "HEAD~1")[0] == 0
    history = repo.aek("merge", "history")[1]
    assert history["start_no_longer_on_main"] == [repo.before]
    assert repo.aek("context", "brief", "--level", "1")[1]["merge_check"]["no_longer_on_main"] == 1


def test_another_branch_name_keeps_the_start(repo):
    since = repo.protect()["since"]
    (repo.root / ".aek/merge.toml").write_text('branch = "trunk"\n')
    repo.run("add", "-A")
    assert repo.run("-c", "core.hooksPath=/dev/null", "commit", "-qm", "settings")[0] == 0
    assert repo.run("branch", "trunk")[0] == 0
    changed = repo.protect()
    assert (changed["branch"], changed["since"]) == ("trunk", since)
    assert repo.run("branch", "-f", "trunk", "side")[0] != 0
    assert len(repo.aek("merge", "history")[1]["not_through_aek"]) == 1


def test_a_main_that_is_ahead_of_origin_is_not_locked_in(repo, tmp_path):
    copy = cloned(repo, tmp_path)
    copy.protect("--off")
    copy.commit("a.txt", "mine\n")
    code, said = copy.aek("merge", "protect")
    assert code == 2 and "origin doesn't have" in said and protect.problem(copy.root) is None
    assert copy.run("reset", "-q", "--hard", "origin/main")[0] == 0 and copy.protect()["on"]


def test_the_usual_hooks_folder_may_be_named_in_the_settings(repo):
    git(repo.root, "config", "core.hooksPath", str(repo.root / ".git/hooks"))
    assert repo.protect()["on"] and protect.problem(repo.root) is None
    assert repo.run("commit", "--allow-empty", "-m", "x")[0] != 0


def test_a_hooks_folder_that_is_a_file_or_a_link_is_left_alone(repo, tmp_path):
    hooks = repo.root / ".git/hooks"
    if hooks.exists():
        shutil.rmtree(hooks)
    hooks.write_text("x")
    code, said = repo.aek("merge", "protect")
    assert code == 2 and "hooks" in said and "FileExistsError" not in said
    if os.name != "nt":
        hooks.unlink()
        (tmp_path / "shared").mkdir()
        hooks.symlink_to(tmp_path / "shared")
        assert repo.aek("merge", "protect")[0] == 2 and not list((tmp_path / "shared").iterdir())
