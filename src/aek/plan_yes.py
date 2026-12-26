"""The owner's yes to a plan, and which changes are small enough to go without a separate reviewer.

The yes covers what the plan says, not when it was made. A job's size is measured on its real change
against main. Every doubt about that change means it needs a verifier.
"""

from __future__ import annotations

import posixpath
import re
import tomllib
import unicodedata
from fnmatch import fnmatchcase

from aek import check_sources, checks
from aek.core import Error, get, line, now, put, require_public_text
from aek.environment_registry import git
from aek.workspace import digest

YES = "plan-yes"
SETTINGS = ".aek/merge.toml"
SMALL_LINES, SMALL_STEPS = 100, 3
LONG_LINE, MAX_PATCH, SHOWN = 1_000, 5_000_000, 5
VERIFIER, OWNER = "separate verifier", "the owner reads the change"
SCOPE = ("files", "constraints", "non_goals", "deliverables", "verification")

# Names are compared in lower case. A folder name counts at any depth.
OWN_FOLDERS = {".aek", ".claude", ".github", ".codex", ".agents", ".husky", ".gitlab", ".circleci", ".vscode", ".cursor",
               ".devcontainer", ".gemini", ".opencode"}
OWN_FILES = {"agents.md", "agents.override.md", "claude.md", "claude.local.md", "gemini.md", ".cursorrules",
             "opencode.json", ".mcp.json", ".gitattributes", ".gitmodules", ".gitlab-ci.yml", ".travis.yml",
             "bitbucket-pipelines.yml", ".pre-commit-config.yaml", "jenkinsfile", "azure-pipelines.yml"}
DEPENDENCIES = (
    "*.lock", "*.lockb", "*lock.json", "*lock.yaml", "*lock.yml", "*.lockfile", "requirements*.txt", "requirements*.in",
    "constraints*.txt", "pyproject.toml", "setup.py", "setup.cfg", "pipfile", "environment*.y*ml", "package.json",
    "pnpm-workspace.yaml", ".npmrc", ".yarnrc*", "go.mod", "go.sum", "go.work*", "cargo.toml", "gemfile", "*.gemspec",
    "pom.xml", "*.gradle", "*.gradle.kts", "libs.versions.toml", "composer.json", "*.csproj", "*.fsproj", "*.props",
    "packages.config", "package.swift", "podfile", "pubspec.yaml", "mix.exs", "conanfile.*", "vcpkg.json", "dockerfile*",
    "npm-shrinkwrap.json", "bower.json", "*.resolved", ".terraform.lock.hcl", "flake.nix", "build.sbt", "deps.edn",
    "module.bazel", "workspace", "workspace.bazel", ".pnp.*", "poetry.toml", "cartfile",
)
TEST_FOLDERS = {"test", "tests", "__tests__", "testing", "spec", "e2e", "cypress"}
TEST_FILES = ("test_*", "test-*", "*_test.*", "*_tests.*", "*.test.*", "*.tests.*", "*.spec.*", "*_spec.*",
              "*test.java", "*tests.java", "*test.kt", "*tests.cs", "*test.cs", "*test.php", "*tests.swift", "test.*",
              "tests.*", "*.cy.*")
SKIPS = re.compile(r"skip|xfail|expected_?failure|\b(xit|xtest|xdescribe|fit|fdescribe)\b|[.@]todo\b|\.only\b|\bfixme\b"
                   r"|[@\[(]\s*(ignore|disabled)|collect_ignore|__test__|^\+\s*return\s*;?\s*$", re.IGNORECASE)


# The yes


def _content(task, asked):
    """Everything a yes covers."""
    contract = task.get("contract")
    small = bool(task.get("small_job"))
    plan = {name: task["plan"][name] for name in ("steps", "change", "fingerprint") if name in task["plan"]}
    return {
        "objective": task["objective"], "criteria": task["criteria"], "plan": plan,
        "module": contract["modules"][contract["index"]] if contract else None,
        "scope": {name: contract[name] for name in SCOPE if name in contract} if contract else {},
        "size": "small" if small else "normal", "reviewer": VERIFIER if asked or not small else OWNER,
    }


def approve(root, conn, project, key, *, reviewer=False, approver=None, approval=None):
    """Preview the plan, or store the owner's yes when the preview digest is approved."""
    task = checks._task(conn, project, key)
    if task["stage"] == "COMPLETE":
        raise Error("This task is already complete")
    if not task.get("plan") or checks._binding(task) is None:
        raise Error("Plan the work first. There is no current plan to approve")
    if not checks._plan_applies(root, conn, task):
        raise Error("The OpenSpec plan changed after it was planned here. Return to diagnosis and plan again")
    previous, test = get(conn, YES, key), get(conn, checks.TEST, key)
    if reviewer and not (previous and previous["asked_for_reviewer"]) and task["stage"] in {"RECORD", "MODULE_COMPLETE"}:
        raise Error("This work was already reviewed, so it is too late to ask for a reviewer")
    # Once the owner has asked for a reviewer, no later preview drops it.
    asked = bool(reviewer or (previous and previous["asked_for_reviewer"]))
    content = _content(task, asked)
    preview = {"id": key, **content, "asked_for_reviewer": asked, "replaces": previous["approval"] if previous else None,
               "approved_test": test and {name: test[name] for name in ("command", "expect", "criteria", "approval")}}
    require_public_text(preview, "Plan")
    token = digest(preview)
    if approval is None:
        flag = " --reviewer" if reviewer else ""
        return preview | {"state": "preview", "digest": token,
                          "to_approve": f"aek workflow approve {key}{flag} --approve {token} --approved-by NAME"}
    if approval != token:
        raise Error("Approve the digest from a fresh preview of this exact plan, with the same --reviewer flag")
    history = previous["history"] + [{
        name: previous[name] for name in ("approval", *content, "approved_by", "approved_at")}] if previous else []
    return put(conn, YES, key, preview | {
        "approval": token, "approved_by": line(approver, "Approver"), "approved_at": now(), "history": history,
    }, replace=True)


def problem(conn, task):
    """Why the current plan has no yes, or None."""
    given = get(conn, YES, task["id"])
    show = f"Run aek workflow approve {task['id']}, show the owner what it prints, and wait for their answer"
    if not given:
        return f"The owner has not approved this plan. {show}"
    content = _content(task, given["asked_for_reviewer"])
    changed = [name for name in content if given[name] != content[name]]
    return f"The {', '.join(changed)} changed since the owner approved it. {show}" if changed else None


def require(conn, task):
    if found := problem(conn, task):
        raise Error(found)


# The size of a change


def _main(root):
    """The newest main known here, as (name, commit): GitHub's when there is one, otherwise the local branch."""
    named = git(root, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD", accepted=(0, 1, 128)).strip()
    for ref in (named, *(f"refs/{place}/{name}" for place in ("remotes/origin", "heads") for name in ("main", "master"))):
        if ref and (tip := git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", accepted=(0, 1, 128)).strip()):
            return ref, tip
    return None, None


def _plain(path):
    """One spelling for paths that name the same file."""
    return unicodedata.normalize("NFC", posixpath.normpath(path.replace("\\", "/"))).strip("/").casefold()


def settings(root, tip):
    """Read the owner's limits from main, so that a branch can't loosen its own check."""
    cfg = {"small_lines": SMALL_LINES, "verifier_paths": [], "branch": None, "github": True, "style": "merge",
           "message_suffix": "", "test": None, "protect": False}
    if not git(root, "ls-tree", "--full-tree", tip, "--", SETTINGS):
        return cfg
    try:
        data = tomllib.loads(git(root, "cat-file", "blob", f"{tip}:{SETTINGS}"))
    except (Error, ValueError):
        raise Error(f"{SETTINGS} on main can't be read") from None
    if unknown := sorted(set(data) - set(cfg)):
        raise Error(f"{SETTINGS} on main has an unknown setting: {unknown[0]}. It accepts {', '.join(cfg)}")
    cfg |= data
    lines, paths = cfg["small_lines"], cfg["verifier_paths"]
    if type(lines) is not int or not 0 <= lines <= 10_000:
        raise Error(f"small_lines in {SETTINGS} on main must be a whole number from 0 to 10000")
    if not isinstance(paths, list) or any(not isinstance(path, str) or not path.strip() for path in paths):
        raise Error(f"verifier_paths in {SETTINGS} on main must be a list of paths")
    paths = [_plain(path.strip()) for path in paths]
    if any(path in {"", ".", ".."} or path.startswith("../") for path in paths):
        raise Error(f"verifier_paths in {SETTINGS} on main must name paths inside the project. Use * for all of it")
    branch, suffix = cfg["branch"], cfg["message_suffix"]
    if branch is not None and (not isinstance(branch, str) or not re.fullmatch(r"\w[\w./-]{0,199}", branch)):
        raise Error(f"branch in {SETTINGS} on main must be a branch name")
    if any(type(cfg[name]) is not bool for name in ("github", "protect")) or cfg["style"] not in ("merge", "squash"):
        raise Error(f"In {SETTINGS} on main, github and protect are true or false, and style is merge or squash")
    if not isinstance(suffix, str) or len(suffix) > 100 or not (suffix.isprintable() or not suffix):
        raise Error(f"message_suffix in {SETTINGS} on main must be one line of at most 100 characters")
    if cfg["test"] is not None:
        cfg["test"] = checks.project_test(cfg["test"], f"[test] in {SETTINGS} on main")
    return cfg | {"verifier_paths": [path.replace("[", "[[]") for path in paths]}


def main_branch(root):
    """Main as (name, commit, settings). The settings on it can name another branch, or keep GitHub out."""
    name, tip = _main(root)
    if tip is None:
        return None, None, None
    cfg = settings(root, tip)
    if cfg["branch"] or not cfg["github"]:
        branch = cfg["branch"] or short(name)
        for place in ("remotes/origin", "heads") if cfg["github"] else ("heads",):
            name = f"refs/{place}/{branch}"
            if tip := git(root, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}", accepted=(0, 1, 128)).strip():
                return name, tip, settings(root, tip)
        raise Error(f"{SETTINGS} names the branch {branch}, and it is not here")
    return name, tip, cfg


def short(ref):
    return ref.removeprefix("refs/remotes/origin/").removeprefix("refs/heads/")


def _matches(name, patterns):
    return any(fnmatchcase(name, pattern) for pattern in patterns)


def _is_test(path):
    *folders, name = path.casefold().split("/")
    return _matches(name, TEST_FILES) or not TEST_FOLDERS.isdisjoint(folders)


def _steers(path):
    *folders, name = path.casefold().split("/")
    module = check_sources.MODULE.fullmatch(name)
    return (_matches(name, check_sources.STEERING)
            or any(_matches(part, check_sources.STEERING_FOLDERS) for part in folders)
            or bool(module and len(folders) < 2 and module[1] in check_sources.REPLACEABLE
                    and (not folders or folders[0] in {"src", *TEST_FOLDERS})))


def _always(path, listed):
    """The rule that sends every change of this path to a verifier."""
    low = path.casefold()
    *folders, name = low.split("/")
    if any(fnmatchcase(_plain(path), pattern) for rule in listed for pattern in (rule, f"{rule}/*")):
        return "the owner listed"
    if not OWN_FOLDERS.isdisjoint(folders) or name in OWN_FILES:
        return "settings"
    if _matches(name, DEPENDENCIES) or ("requirements" in folders and name.endswith((".txt", ".in"))):
        return "dependencies"
    return "files that steer tests" if _steers(path) else None


def changes(root, base, commit):
    """Every changed file: old mode, new mode, added and removed lines. A rename is a removal and an addition."""
    call = ("-r", "-z", "--no-renames", "--no-ext-diff", "--no-textconv", "--ignore-submodules=none")
    raw = git(root, "diff-tree", *call, "--raw", base, commit, limit=MAX_PATCH, errors="surrogateescape").split("\0")
    modes = {path: row[1:].split()[:2] for row, path in zip(raw[::2], raw[1::2], strict=False)}
    counts = git(root, "diff-tree", *call, "--numstat", base, commit, limit=MAX_PATCH, timeout=60,
                 errors="surrogateescape").split("\0")
    lines = {path: (added, removed) for added, removed, path in (row.split("\t", 2) for row in counts if row)}
    return {path: (*modes[path], *lines.get(path, ("-", "-"))) for path in modes}


def _patch(root, base, commit, path):
    """The changed lines of one file, whatever its attributes call it."""
    text = git(root, "--literal-pathspecs", "diff-tree", "-r", "-p", "-U0", "--text", "--no-renames", "--no-ext-diff",
               "--no-textconv", base, commit, "--", path, limit=MAX_PATCH, timeout=60, errors="surrogateescape")
    return [row for row in text.partition("\n@@")[2].split("\n")[1:] if row[:1] in {"+", "-"}]


def reasons(root, base, commit, limit, listed):
    changed = changes(root, base, commit)
    total = sum(int(count) for row in changed.values() for count in row[2:] if count != "-")
    found = {}

    def add(reason, path):
        found.setdefault(reason, []).append(path.encode("utf-8", "backslashreplace").decode())

    for path, (old, new, added, removed) in changed.items():
        if rule := _always(path, listed):
            add(f"It changes {rule}", path)
        if (new not in {"100644", "000000"} and new != old or old not in {"000000", new} and new != "000000"
                or not {"120000", "160000"}.isdisjoint({old, new})):
            add("It adds or changes something that is not an ordinary file, or its permissions", path)
        if "-" in {added, removed}:
            if "160000" not in {old, new}:
                add("It changes a file that is not text", path)
            continue
        if _is_test(path) and old != "000000" and (int(removed) or new == "000000"):
            add("It changes or removes lines of an existing test", path)
        if total > limit:
            continue  # the size alone settles it, so the lines are not read
        rows = _patch(root, base, commit, path)
        if any("\0" in row or any("\udc80" <= char <= "\udcff" for char in row) for row in rows):
            add("It changes a file that is not text", path)
        if any(len(row) > LONG_LINE for row in rows):
            add("It has a very long line", path)
        if _is_test(path) and any(row[0] == "+" and SKIPS.search(row) for row in rows):
            add("It may skip a test", path)
    why = [f"{reason}: {', '.join(paths[:SHOWN])}" + (f" and {len(paths) - SHOWN} more" if len(paths) > SHOWN else "")
               for reason, paths in found.items()]
    if total > limit or not limit:
        why.insert(0, f"It has {total} changed lines, more than {limit}")
    return total, why


def measure(root, commit):
    """Count a commit's changes against main, and say why they need a verifier. No reason means small."""
    total = name = None
    try:
        name, tip, cfg = main_branch(root)
        if tip is None:
            raise Error("There is no main branch to compare it with")
        base = git(root, "merge-base", tip, commit, accepted=(0, 1)).strip()
        if not base:
            raise Error("It and main share no history")
        if base == git(root, "rev-parse", f"{commit}^{{commit}}").strip():
            raise Error("It is already on main, so there is no change to measure. Build small jobs on a branch")
        total, why = reasons(root, base, commit, cfg["small_lines"], cfg["verifier_paths"])
    except Error as exc:
        why = [str(exc)]
    return {"changed_lines": total, "needs_verifier": why, "measured": f"{commit[:12]} against {name or 'nothing'}"}


def require_verifier(root, conn, task):
    """Refuse to pass work without a verifier when the owner asked for one, or a small job's change calls for one."""
    given, why = get(conn, YES, task["id"]), []
    if given and given["asked_for_reviewer"]:
        why.append("the owner asked for one")
    elif task.get("small_job") is False:
        why.append(f"It started as a small job, and its plan now has more than {SMALL_STEPS} steps")
    elif task.get("small_job"):
        why += _outgrown(root, conn, task)
    if why:
        how = (f"Join with aek agent join {task['id']} --seat lead and hand it to a verifier" if task["stage"] == "VERIFY"
               else "Record the review as changes-required, plan and submit again, and hand it to a verifier")
        raise Error(f"This job needs a separate verifier. {'. '.join(why)}. {how}")


def _outgrown(root, conn, task):
    here, code = checks.version(root), checks.submitted_commit(task)
    if not here["clean"] or here["commit"] != code:
        raise Error("The code changed after it was submitted. Record rediagnose, then plan and submit it again"
                    if checks.gate(conn, task) else
                    f"The code changed after it was submitted. Check out {(code or 'the submitted commit')[:12]} with "
                    "nothing uncommitted, or record the failure and submit the new code")
    return measure(root, code)["needs_verifier"]
