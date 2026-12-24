"""Know which files decide what a test does, and where its code comes from."""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import shutil
import sys
import tomllib
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

from aek.core import Error
from aek.environment_registry import git

# Files that test runners, build tools and Python read by name. Compared in lower case, in every folder.
STEERING = (
    "conftest.py", "pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "pyproject.toml", "tox.ini",
    "tox.toml", "setup.cfg", "setup.py", "noxfile.py", ".coveragerc", "uv.toml", "uv.lock", ".python-version",
    "pyvenv.cfg", "*.pth", "*.pyc", ".env",
    "makefile", "gnumakefile", "*.mk", "justfile", ".justfile", "taskfile.y*ml", "cmakelists.txt", "*.cmake",
    "package.json", ".npmrc", ".mocharc*", ".babelrc*", "babel.config.*", "jest.config.*", "jest.setup.*",
    "vitest.config.*", "vitest.workspace.*", "vite.config.*", "playwright.config.*", "karma.conf.*", "ava.config.*",
    "tsconfig*.json", "deno.json*", "bunfig.toml",
    "cargo.toml", "build.rs", "rust-toolchain*", "nextest.toml", "go.mod", "go.work",
    "pom.xml", "build.gradle*", "settings.gradle*", "gradle.properties",
    ".rspec", "rakefile", "gemfile", "phpunit.xml*",
)
STEERING_FOLDERS = ("node_modules", "*.dist-info", "*.egg-info", ".cargo", ".config", ".mvn")
# Python modules that a file of the same name would replace, next to the standard library.
TOOLS = {
    "pytest", "_pytest", "py", "pluggy", "iniconfig", "packaging", "pygments", "exceptiongroup", "tomli", "colorama",
    "coverage", "xdist", "execnet", "hypothesis", "nose", "nose2", "tox", "nox", "setuptools", "pkg_resources",
    "_distutils_hack", "sitecustomize", "usercustomize", "attr", "attrs",
}
REPLACEABLE = (set(sys.stdlib_module_names) | TOOLS) - {"test"}
NOT_OWN = REPLACEABLE | {"setup", "conftest", "__main__"}
MODULE = re.compile(r"([^.]+)(?:\.[\w-]+)*\.(?:pyw?|pyc|so|pyd)")
# Folders whose modules are not the project's own code, or have names that other packages use too.
BORROWED = {"vendor", "_vendor", "vendored", "third_party", "third-party", "external", "node_modules", "site-packages",
            "test", "tests", "testing", "example", "examples", "docs", "doc", "benchmarks"}
PYTEST_SETTINGS = ("pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "tox.ini", "setup.cfg", "pyproject.toml")
LINK = "120000"
LAUNCHERS = re.compile(r"(g|n)?make|(ba|da|z|k|fi)?sh|env|just|task|cmd|powershell|pwsh")


def tree(root, commit):
    """Every file in a commit as {path: "mode type id"}."""
    rows = git(root, "ls-tree", "-r", "-z", "--full-tree", commit, timeout=60, limit=200_000_000,
               errors="surrogateescape").split("\0")
    return {path: entry for entry, _, path in (row.partition("\t") for row in rows if row)}


def _module(path, entry):
    """The importable name of a file, and the folder that holds it. A package counts as its folder."""
    place = PurePosixPath(path)
    found = MODULE.fullmatch(place.name)
    name = found[1] if found else place.name if entry.startswith(LINK) else None
    if name == "__init__":
        place = place.parent
        name = place.name
    return name, place.parent


def _packages(files):
    return {PurePosixPath(path).parent for path in files if re.fullmatch(r"__init__\.\w+", PurePosixPath(path).name)}


def _named(text):
    return PurePosixPath(text.split("::")[0].replace("\\", "/").removeprefix("{copy}").strip("/") or ".")


def _follow(root, commit, path, files):
    """The entry of a file, and of what it points to when it is a link."""
    entry = files[path]
    for _ in range(8):
        if not entry.rpartition(" -> ")[2].startswith(LINK):
            return entry
        target = git(root, "cat-file", "blob", entry.rpartition(" ")[2], errors="surrogateescape")
        path = posixpath.normpath(posixpath.join(posixpath.dirname(path), target))
        if path.startswith(("/", "../")) or path in {".", ".."}:
            break
        found = git(root, "ls-tree", "--full-tree", commit, "--", path).partition("\t")[0]
        if not found:
            break
        entry += f" -> {found}"
    raise Error(f"A file that steers the tests is a link that AEK cannot follow inside the commit: {path}")


def steering(root, commit, files, test, approved=None):
    """The files in a commit that can change what a test runs or counts, apart from the code under test.

    A folder that was no package at approval stays a place to import from, so adding __init__.py hides nothing.
    """
    command, env = test["command"], test["env"]
    packages, before = _packages(files), approved or files
    old_packages = _packages(before)
    old_folders = {folder for path in before for folder in PurePosixPath(path).parents} - old_packages
    tests = [_named(part) for part in (*command[1:], *test["locked"])]
    named = {PurePosixPath("."), *(_named(part) for part in re.split(r"[;:]", env.get("PYTHONPATH", "")))}
    named |= {place for path in tests[:len(command) - 1] for place in (path, path.parent)}
    around = {folder for path in tests if path in old_folders | old_packages or str(path) in before
              for folder in path.parents}

    def importable(folder):
        return folder in named or folder in old_folders or folder not in packages

    found = {}
    for path, entry in files.items():
        *folders, name = path.casefold().split("/")
        module, folder = _module(path, entry)
        if (any(fnmatchcase(name, pattern) for pattern in STEERING)
                or any(fnmatchcase(part, pattern) for part in folders for pattern in STEERING_FOLDERS)
                or (name.startswith("__init__.") and PurePosixPath(path).parent in around)
                or (module and module.casefold() in REPLACEABLE and importable(folder))):
            shown = path.encode("utf-8", "backslashreplace").decode()
            found[shown] = _follow(root, commit, path, files) if entry.startswith(LINK) else entry
    return found


def steering_changes(before, after):
    """Say what happened to each steering file since approval."""
    return [f"{path} ({'added' if path not in before else 'removed' if path not in after else 'changed'})"
            for path in sorted(before.keys() | after.keys()) if before.get(path) != after.get(path)]


def not_locked(files, command, locked):
    """Files and folders the command names that a later commit could still change."""
    named = [part.split("::")[0].replace("\\", "/").removeprefix("./").rstrip("/") for part in command]
    return sorted({
        name for name in named if name and any(path == name or path.startswith(f"{name}/") for path in files)
        and not any(name == path or name.startswith(f"{path}/") for path in (row.rstrip("/") for row in locked))
    })


def exact_bytes(copy, files):
    """Confirm that the copy holds Git's own bytes, because settings can make Git rewrite files."""
    for path, entry in files.items():
        mode, kind, name = entry.split()
        if kind != "blob":
            continue
        file = copy / path
        try:
            data = os.fsencode(os.readlink(file)) if mode == LINK and file.is_symlink() else file.read_bytes()
        except OSError:
            data = None
        if data is None or hashlib.new("sha1" if len(name) == 40 else "sha256",
                                       b"blob %d\0" % len(data) + data).hexdigest() != name:
            raise Error(f"Git could not copy {path} exactly as it is in the commit")


def _declared(copy):
    """Package names that the project's settings give to its folders."""
    try:
        data = tomllib.loads((copy / "pyproject.toml").read_text(encoding="utf-8"))
        names = {data.get("project", {}).get("name", ""), *data["tool"]["setuptools"]["package-dir"]}
    except KeyError:
        names = {data.get("project", {}).get("name", "")}
    except (OSError, ValueError, AttributeError, TypeError):
        return set()
    return {re.sub(r"[-.]+", "_", name) if "-" in name else name for name in names if isinstance(name, str) and name}


def added_modules(files, approved):
    """Python files that the commit has and the approved one did not, and links that are new or changed, as {path: name}."""
    found = {path: _module(path, entry)[0] for path, entry in files.items()
             if path not in approved or (entry.startswith(LINK) and entry != approved[path])}
    return {path: name for path, name in found.items() if name}


def changed_packages(files, approved):
    """Names of the folders whose __init__.py came or went. It decides which of several such folders Python loads."""
    return {folder.name for folder in _packages(files) ^ _packages(approved)}


def _plain(files, approved):
    """Names that a plain import could find at approval in the project's folders without __init__.py, and still can."""
    packages = _packages(approved)
    found = (_module(path, entry) for path, entry in files.items()
             if path in approved and BORROWED.isdisjoint(path.casefold().split("/")[:-1]))
    return {name for name, folder in found if name and folder not in packages}


def new_names(files, approved):
    """Names that an added file could give to a plain import, unless the module only moved.

    A folder with __init__.py can still be a place to import from, for example beside the script that Python runs.
    """
    return set(added_modules(files, approved).values()) - (_plain(approved, approved) - _plain(files, approved))


def stand_ins(files, approved):
    """Added files with the name of a module that was there at approval, in a folder without __init__.py, and still is.

    The watch refuses one that a plain import loads, even if the test looks for the other module only after that.
    """
    kept = _plain(files, approved) - NOT_OWN
    return [path for path, name in added_modules(files, approved).items() if name in kept]


def project_modules(files):
    """Every dotted name under which the commit's own Python code could be imported."""
    names, packages = set(), _packages(files)
    for path, entry in files.items():
        module, folder = _module(path, entry)
        parts = [*folder.parts, module or ""]
        if not module or BORROWED & {part.casefold() for part in parts}:
            continue
        dotted = [".".join(parts[start:]) for start in range(len(parts))
                  if PurePosixPath(*parts[:start]) not in packages]
        names |= {name for name in dotted if name.partition(".")[0] not in NOT_OWN}
    return names


class Watch:
    """Follow the Python programs a test starts, also through make, a script or uv."""

    def __init__(self, scratch, copy, files, approved):
        self.names = project_modules(files) | (_declared(copy) - NOT_OWN)
        added, new = added_modules(files, approved), new_names(files, approved)
        links = any(files[path].startswith(LINK) and (copy / path).is_dir() for path in added)
        changed = changed_packages(files, approved)
        self.watching = bool(self.names or added)
        self.folder, self.temporary = scratch / "watch", scratch / "tmp"
        self.folder.mkdir()
        self.temporary.mkdir()
        shutil.copyfile(Path(__file__).with_name("check_watch.py"), self.folder / "sitecustomize.py")
        (self.folder / "watch.json").write_text(
            json.dumps({"names": sorted(self.names), "new": sorted(new),
                        "stand_ins": [str(copy / path) for path in stand_ins(files, approved)],
                        "added": [str(copy / path) for path in added],
                        "added_names": None if links else sorted(set(added.values())),
                        "changed": sorted(changed), "borrowed": sorted(BORROWED - {"site-packages"}),
                        "inside": [str(copy), str(self.temporary)]}), encoding="utf-8")
        if self.watching:
            for place in copy.parents:
                for name in PYTEST_SETTINGS:
                    if (place / name).exists():
                        raise Error(f"{place / name} would change how the test runs, and it is not in the commit. "
                                    "Move it away, or set TMPDIR to another folder")

    def environment(self, inherited, chosen):
        """Read the watcher first, and keep what the test itself installs or writes inside the run's folder."""
        if not self.watching:
            return inherited | chosen
        path = os.pathsep.join(part for part in (str(self.folder), chosen.get("PYTHONPATH")) if part)
        temporary = {name: str(self.temporary) for name in ("TMPDIR", "TEMP", "TMP")}
        return inherited | temporary | chosen | {"PYTHONPATH": path}

    def require_inside(self, program, passed, uses_python=True):
        """Refuse a run that loaded the project's code from anywhere but the commit."""
        report = self.folder / "loaded.jsonl"
        rows = [json.loads(row) for row in report.read_text(encoding="utf-8").splitlines()] if report.is_file() else []
        outside = [(name, path) for kind, name, path in rows if kind == "outside"]
        if outside:
            name, path = outside[0]
            raise Error(f"The test loaded {name} from {path}, outside the clean copy, so it did not test this commit. "
                        "Use a command that installs from the copy, such as uv run, or set PYTHONPATH in env")
        replaced = [(name, path) for kind, name, path in rows if kind == "replaces"]
        if replaced:
            name, path = replaced[0]
            raise Error(f"{Path(path).as_posix()} replaces the installed {name}, and it was added since approval. "
                        "Rename it, or have the test approved again")
        if loaded := [(name, path) for kind, name, path in rows if kind == "stand-in"]:
            name, path = loaded[0]
            raise Error(f"{Path(path).as_posix()} stands in for another {name} in this commit, so the test did not "
                        "load that one. Remove or rename one of them, or have the test approved again")
        launcher = LAUNCHERS.fullmatch(program.stem.casefold()) or program.is_relative_to(self.folder.parent)
        if self.names and passed and not rows and (_is_python(program) or launcher and uses_python):
            raise Error("AEK could not see where the test loads the project from. Python must run without options such as "
                        "-I and -E, and a script or Makefile must add to PYTHONPATH and not replace it. If the test "
                        "runs none of the project's Python code, have it approved again with \"uses_python\": false")


PYTHON = re.compile(r"(python|pypy|pytest|py(\.exe)?$)")


def starts_python(command):
    """Whether the program that a command names, directly or after env, is Python."""
    names = [part.replace("\\", "/").rpartition("/")[2].casefold() for part in command]
    if names[0] in {"env", "env.exe"}:  # Its options can come first, and one can hold the whole command.
        return any(PYTHON.match(word.rpartition("/")[2]) for name in names[1:] for word in name.split())
    return bool(PYTHON.match(names[0]))


def _is_python(program):
    if PYTHON.match(program.name.casefold()):
        return True
    try:
        with program.open("rb") as handle:
            first = handle.readline(500)
    except OSError:
        return False
    return first.startswith(b"#!") and b"python" in first
