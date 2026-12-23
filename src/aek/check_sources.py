"""Know which files decide what a test does, and where its code comes from."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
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
STEERING_FOLDERS = ("*.dist-info", "*.egg-info", ".cargo", ".config", ".mvn")
# Python modules that a file of the same name would replace, next to the standard library.
TOOLS = {
    "pytest", "_pytest", "py", "pluggy", "iniconfig", "packaging", "pygments", "exceptiongroup", "tomli", "colorama",
    "coverage", "xdist", "execnet", "hypothesis", "nose", "nose2", "tox", "nox", "setuptools", "pkg_resources",
    "_distutils_hack", "sitecustomize", "usercustomize", "attr", "attrs",
}
REPLACEABLE = (set(sys.stdlib_module_names) | TOOLS) - {"test"}
MODULE = re.compile(r"([^.]+)(?:\.[\w-]+)*\.(?:py|pyc|so|pyd)")
# Folders whose modules are not the project's own code, or have names that other packages use too.
BORROWED = {"vendor", "_vendor", "vendored", "third_party", "third-party", "external", "node_modules", "site-packages",
            "test", "tests", "testing", "example", "examples", "docs", "doc", "benchmarks"}
PYTEST_SETTINGS = ("pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "tox.ini", "setup.cfg", "pyproject.toml")
LINK = "120000"


def tree(root, commit):
    """Every file in a commit as {path: "mode type id"}."""
    rows = git(root, "ls-tree", "-r", "-z", "--full-tree", commit, timeout=60, limit=200_000_000).split("\0")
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


def _import_folders(files, command, env):
    """Folders Python can import from by a plain name: those that are not packages, and those the test names."""
    packages = {PurePosixPath(path).parent for path in files if re.fullmatch(r"__init__\.\w+", PurePosixPath(path).name)}
    named = {PurePosixPath(".")}
    for part in command[1:]:
        path = PurePosixPath(part.split("::")[0].replace("\\", "/").removeprefix("{copy}/"))
        named |= {path, path.parent}
    for part in re.split(r"[;:]", env.get("PYTHONPATH", "")):
        if part.startswith("{copy}"):
            named.add(PurePosixPath(part.removeprefix("{copy}").strip("/\\").replace("\\", "/") or "."))
    return lambda folder: folder in named or folder not in packages


def steering(files, command, env):
    """The files in a commit that can change what a test runs or counts, apart from the code under test."""
    importable = _import_folders(files, command, env)
    found = {}
    for path, entry in files.items():
        *folders, name = path.casefold().split("/")
        module, folder = _module(path, entry)
        if (any(fnmatchcase(name, pattern) for pattern in STEERING)
                or any(fnmatchcase(part, pattern) for part in folders for pattern in STEERING_FOLDERS)
                or (module and module.casefold() in REPLACEABLE and importable(folder))):
            found[path] = entry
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


def project_modules(files):
    """Every dotted name under which the commit's own Python code could be imported."""
    names = set()
    for path, entry in files.items():
        module, folder = _module(path, entry)
        parts = [*folder.parts, module or ""]
        if not module or BORROWED & {part.casefold() for part in parts}:
            continue
        dotted = [".".join(parts[start:]) for start in range(len(parts))]
        names |= {name for name in dotted if name.partition(".")[0] not in REPLACEABLE | {"setup", "conftest"}}
    return names


class Watch:
    """Follow the Python programs a test starts, also through make, a script or uv."""

    def __init__(self, scratch, copy, files):
        self.names = project_modules(files)
        self.folder, self.temporary = scratch / "watch", scratch / "tmp"
        self.folder.mkdir()
        self.temporary.mkdir()
        shutil.copyfile(Path(__file__).with_name("check_watch.py"), self.folder / "sitecustomize.py")
        (self.folder / "watch.json").write_text(
            json.dumps({"names": sorted(self.names), "inside": [str(copy), str(self.temporary)]}), encoding="utf-8")
        if self.names:
            for place in copy.parents:
                for name in PYTEST_SETTINGS:
                    if (place / name).exists():
                        raise Error(f"{place / name} would change how the test runs, and it is not in the commit. "
                                    "Move it away, or set TMPDIR to another folder")

    def environment(self, inherited, chosen):
        """Read the watcher first, and keep what the test itself installs or writes inside the run's folder."""
        if not self.names:
            return inherited | chosen
        path = os.pathsep.join(part for part in (str(self.folder), chosen.get("PYTHONPATH")) if part)
        temporary = {name: str(self.temporary) for name in ("TMPDIR", "TEMP", "TMP")}
        return inherited | temporary | chosen | {"PYTHONPATH": path}

    def require_inside(self, program, passed):
        """Refuse a run that loaded the project's code from anywhere but the commit."""
        report = self.folder / "loaded.jsonl"
        rows = [json.loads(row) for row in report.read_text(encoding="utf-8").splitlines()] if report.is_file() else []
        outside = [(name, path) for kind, name, path in rows if kind == "outside"]
        if outside:
            name, path = outside[0]
            raise Error(f"The test loaded {name} from {path}, outside the clean copy, so it did not test this commit. "
                        "Use a command that installs from the copy, such as uv run, or set PYTHONPATH in env")
        if self.names and passed and not rows and _is_python(program):
            raise Error("AEK could not see where this Python loads the project from. Remove options such as -I and -E "
                        "from the command")


def _is_python(program):
    if re.match(r"(python|pypy|pytest|py(\.exe)?$)", program.name.casefold()):
        return True
    try:
        with program.open("rb") as handle:
            first = handle.readline(500)
    except OSError:
        return False
    return first.startswith(b"#!") and b"python" in first
