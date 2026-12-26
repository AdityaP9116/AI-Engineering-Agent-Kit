"""Install an AEK release file on a clean set-up and complete one task with it.

Everything happens in a temporary folder with its own home, tools and project, so the test sees only
the file it is given. It needs Git, uv and this Python, and no network.

    python examples/release_install.py dist/ai_engineering_agent_kit-1.1.0-py3-none-any.whl
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from email import message_from_bytes
from pathlib import Path
from tempfile import TemporaryDirectory

PACKAGE = "ai-engineering-agent-kit"
BROKEN = "def seconds(text):\n    return int(text[:-1])\n"
FIXED = "def seconds(text):\n    return int(text[:-1]) * {'s': 1, 'm': 60}[text[-1]]\n"
TEST = "from duration import seconds\nassert seconds('9s') == 9\nassert seconds('90m') == 5400\nprint('2 cases passed')\n"
QUITS = "raise SystemExit(0)\n"  # the test then ends without an error and without testing anything
CRITERION = "90m is 5400 seconds"
SKILLS = ("project-context", "engineering-workflow", "systematic-debugging", "codebase-intelligence", "session-handoff")
BLOCKED_BY_WINDOWS = 4551  # Smart App Control and similar policies refuse unsigned launchers


class Failed(Exception):
    pass


def check(condition, message):
    if not condition:
        raise Failed(message)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contents(folder: Path) -> dict[str, bytes]:
    """The package's files, with line endings as Git stores them."""
    return {f"aek/{path.relative_to(folder).as_posix()}": path.read_bytes().replace(b"\r\n", b"\n")
            for path in folder.rglob("*") if path.is_file() and "__pycache__" not in path.parts}


def inspect(wheel: Path, sums: Path | None = None, source: Path | None = None, tag: str | None = None) -> str:
    """Check the file itself before anything is installed, and return its version."""
    check(wheel.is_file() and wheel.suffix == ".whl", f"No wheel at {wheel}")
    if sums is not None:
        rows = [row.split() for row in sums.read_text(encoding="utf-8").splitlines() if row.strip()]
        listed = {row[-1].lstrip("*"): row[0].lower() for row in rows if len(row) == 2}
        check(wheel.name in listed, f"{sums.name} doesn't list {wheel.name}")
        check(listed[wheel.name] == digest(wheel), f"{wheel.name} doesn't match its line in {sums.name}")
    with zipfile.ZipFile(wheel) as archive:
        check(archive.testzip() is None, "The wheel is damaged")
        names = [name for name in archive.namelist() if name.endswith(".dist-info/METADATA")]
        check(len(names) == 1, "The wheel has no single METADATA file")
        metadata = message_from_bytes(archive.read(names[0]))
        packed = {name: archive.read(name).replace(b"\r\n", b"\n") for name in archive.namelist()
                  if ".dist-info/" not in name and not name.endswith("/")}
    if source is not None:
        wanted = contents(source)
        check(wanted, f"No package files in {source}")
        wrong = sorted(name for name in wanted.keys() | packed.keys() if wanted.get(name) != packed.get(name))
        check(not wrong, f"The wheel and {source.name} differ in {len(wrong)} files, such as {', '.join(wrong[:3])}")
    check(tag is None or tag.removeprefix("v") == metadata["Version"],
          f"The tag is {tag}, but the wheel is version {metadata['Version']}")
    check(metadata["Name"] == PACKAGE, f"This is {metadata['Name']}, not {PACKAGE}")
    check(not [row for row in metadata.get_all("Requires-Dist", []) if "extra ==" not in row],
          "The wheel needs other packages, but AEK promises none")
    return metadata["Version"]


class Machine:
    """A clean home, tool folder and project."""

    def __init__(self, base: Path):
        self.base, self.project = base, base / "my project"
        self.tools, self.bin, self.home = base / "tools", base / "bin", base / "home"
        for folder in (self.project, self.home, base / "temp"):
            folder.mkdir()
        self.uv, git = shutil.which("uv"), shutil.which("git")
        check(self.uv and git, "Install uv and Git first")
        keep = {"SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL"}
        self.env = {name: value for name, value in os.environ.items() if name.upper() in keep} | {
            "HOME": str(self.home), "USERPROFILE": str(self.home), "APPDATA": str(self.home / "roaming"),
            "LOCALAPPDATA": str(self.home / "local"), "TEMP": str(base / "temp"), "TMP": str(base / "temp"),
            "TMPDIR": str(base / "temp"), "PATH": os.pathsep.join((str(self.bin), str(Path(git).parent), os.defpath)),
            "UV_TOOL_DIR": str(self.tools), "UV_TOOL_BIN_DIR": str(self.bin), "UV_CACHE_DIR": str(base / "cache"),
            "UV_NO_CONFIG": "1", "GIT_CONFIG_NOSYSTEM": "1", "PYTHONUTF8": "1",
        }
        scripts = "Scripts/python.exe" if os.name == "nt" else "bin/python"
        self.python = self.tools / PACKAGE / scripts
        self.launcher = self.bin / ("aek.exe" if os.name == "nt" else "aek")

    def run(self, *command, data=None):
        return subprocess.run([str(part) for part in command], cwd=self.project, env=self.env, check=False,
                              input=json.dumps(data) if data is not None else None, capture_output=True,
                              text=True, encoding="utf-8", timeout=300)

    def must(self, *command):
        done = self.run(*command)
        check(done.returncode == 0, f"{Path(command[0]).name} {command[1]} failed: {(done.stderr or done.stdout).strip()}")
        return done.stdout.strip()

    def install(self, wheel: Path, version: str) -> str:
        """Install with the documented command and return how the launcher behaved."""
        self.must(self.uv, "tool", "install", "--offline", "--force", "--python", sys.executable, wheel)
        where = json.loads(self.must(self.python, "-c", (
            "import importlib.metadata as m, json, aek; "
            f"print(json.dumps([aek.__file__, m.version('{PACKAGE}'), len(list(m.distributions()))]))")))
        check(Path(where[0]).resolve().is_relative_to(self.tools.resolve()), f"AEK was loaded from {where[0]}")
        check(where[1] == version, f"The file says {version}, but {where[1]} was installed")
        check(where[2] == 1, "Other packages were installed with AEK")
        try:
            shown = self.must(self.launcher, "--version")
        except OSError as exc:
            if getattr(exc, "winerror", None) != BLOCKED_BY_WINDOWS:
                raise Failed(f"The aek command doesn't start: {exc}") from None
            return "blocked by this computer's app policy, so the rest used python -m aek"
        check(version in shown, f"aek --version prints {shown!r}, not {version}")
        return "works"

    def aek(self, *arguments, data=None, refused=None, status=0):
        """Run one command. `refused` is text the refusal must contain."""
        more = ("--data", "-") if data is not None else ()
        done = self.run(self.python, "-m", "aek", *arguments, *more, data=data)
        name = " ".join(arguments[:3])
        if refused is not None:
            check(done.returncode != 0 and refused in done.stderr,
                  f"aek {name} should have been refused with {refused!r}, but gave: {(done.stderr or done.stdout).strip()}")
            return None
        check(done.returncode == status and done.stdout, f"aek {name} gave exit code {done.returncode}: {(done.stderr or done.stdout).strip()}")
        return json.loads(done.stdout)

    def git(self, *arguments):
        return self.must("git", "-c", "user.name=Release test", "-c", "user.email=release@example.invalid", *arguments)

    def commit(self, code: str):
        (self.project / "duration.py").write_text(code, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "change")


def start_project(machine: Machine):
    machine.git("init", "-q")
    (machine.project / "check_duration.py").write_text(TEST, encoding="utf-8")
    machine.commit(BROKEN)
    preview = machine.aek("init", "--id", "release-test", "--no-central", "--dry-run")
    machine.aek("init", "--id", "release-test", "--no-central", "--approve-init", preview["digest"])
    machine.commit(BROKEN + "\n")


def plan_task(machine: Machine, task: str):
    machine.aek("workflow", "start", task, "--objective", "Read minutes", "--criterion", CRITERION)
    machine.aek("workflow", "step", task, "understand", data={"scope": "duration.py"})
    machine.aek("workflow", "step", task, "diagnose", data={
        "observation": "90m gives 90", "hypothesis": "The unit is ignored", "experiment": "Run 90m",
        "result": "90", "evidence": "git:check_duration.py",
    })
    machine.aek("workflow", "step", task, "plan", data={"steps": ["Multiply by the unit"]})


def approve_plan(machine: Machine, task: str):
    preview = machine.aek("workflow", "approve", task)
    machine.aek("workflow", "approve", task, "--approve", preview["digest"], "--approved-by", "Release test")


def finish_task(machine: Machine, task: str):
    machine.aek("workflow", "step", task, "review", data={
        "disposition": "accepted", "findings": [], "reviewer": "Release test", "evidence": "git:duration.py"})
    machine.aek("handoff", "create", f"{task}-done", data={
        "task_id": task, "objective": "Read minutes", "next_action": "Nothing left", "completed": ["Minutes are read"]})
    done = machine.aek("workflow", "step", task, "record", data={"handoff": f"{task}-done", "summary": "Finished"})
    check(done["stage"] == "COMPLETE", f"The task stopped at {done['stage']}")


def claim(machine: Machine, task: str, **expected):
    return machine.aek("workflow", "step", task, "verify", data={"results": {
        CRITERION: {"passed": True, "evidence": "Tests passed"}}}, **expected)


def complete_a_task(machine: Machine):
    task = "minutes"
    plan_task(machine, task)
    test = {"command": [str(machine.python), "check_duration.py"], "expect": "2 cases passed",
            "locked": ["check_duration.py"]}
    preview = machine.aek("check", "set", task, data=test)
    approve = ("check", "set", task, "--approved-by", "Release test", "--approve")
    machine.aek(*approve, "0" * 64, data=test, refused="fresh preview")
    machine.aek(*approve, preview["digest"], data=test)

    locked = machine.project / "check_duration.py"
    locked.write_text("print('2 cases passed')\n", encoding="utf-8")
    submit = {"summary": "Fixed, and the tests passed"}
    machine.aek("workflow", "step", task, "execute", data=submit, refused="has not approved this plan")
    approve_plan(machine, task)
    machine.aek("workflow", "step", task, "execute", data=submit, refused="Commit the change before submitting")
    machine.commit(BROKEN)
    machine.aek("check", "run", task, refused="differs from the approved version")
    locked.write_text(TEST, encoding="utf-8")
    machine.commit(QUITS)
    run = machine.aek("check", "run", task, status=1)
    check(run["outcome"] == "expected-output-missing", f"A test that quit early gave {run['outcome']}")
    machine.commit(BROKEN)
    machine.aek("workflow", "step", task, "execute", data=submit)

    claim(machine, task, refused="Run aek check run")
    run = machine.aek("check", "run", task, status=1)
    check(run["outcome"] == "failed", f"The broken code gave {run['outcome']}")
    claim(machine, task, refused="did not pass")
    machine.commit(FIXED)
    claim(machine, task, refused="commit changed")
    machine.aek("workflow", "step", task, "rediagnose", data={"reason": "AEK's own run failed"})
    machine.aek("workflow", "step", task, "diagnose", data={
        "observation": "AEK's run failed on 90m", "hypothesis": "The first fix dropped the unit",
        "experiment": "Read the fix", "result": "It never multiplies", "evidence": "git:duration.py",
    })
    machine.aek("workflow", "step", task, "plan", data={
        "steps": ["Multiply by the unit"], "revision_reason": "The first attempt failed its test"})
    machine.aek("workflow", "step", task, "execute", data={"summary": "Multiply by the unit"})
    run = machine.aek("check", "run", task)
    check(run["outcome"] == "passed", f"The fixed code gave {run['outcome']}: {run['output']['tail']}")
    (machine.project / "duration.py").write_text(BROKEN, encoding="utf-8")
    claim(machine, task, refused="Uncommitted changes")
    (machine.project / "duration.py").write_text(FIXED, encoding="utf-8")
    proof = claim(machine, task)["history"][-1]["evidence"]["proof"]
    check("re-run-by-aek" in json.dumps(proof), f"The proof level is {proof}")

    resumed = machine.aek("workflow", "context", task, "--resume")
    check("REVIEW" in json.dumps(resumed), "The task doesn't resume at its review")
    finish_task(machine, task)


def old_record(machine: Machine):
    """Finish one task and leave another open with the earlier release."""
    start_project(machine)
    plan_task(machine, "old-done")
    machine.commit(FIXED)
    machine.aek("workflow", "step", "old-done", "execute", data={"summary": "Fixed"})
    claim(machine, "old-done")
    finish_task(machine, "old-done")
    plan_task(machine, "old-open")
    machine.commit(BROKEN)


def open_old_record(machine: Machine):
    stages = {row["id"]: row["stage"] for row in machine.aek("workflow", "list")}
    check(stages == {"old-done": "COMPLETE", "old-open": "EXECUTE"}, f"The earlier tasks now read {stages}")
    machine.aek("workflow", "context", "old-open", "--resume")
    preview = machine.aek("upgrade")
    machine.aek("upgrade", "--approve", preview["digest"])
    machine.aek("init", "--no-central")
    approve_plan(machine, "old-open")
    machine.aek("workflow", "step", "old-open", "execute", data={"summary": "Continued after the upgrade"})
    claim(machine, "old-open")
    finish_task(machine, "old-open")
    machine.commit(BROKEN + "\n")


def project_is_set_up(machine: Machine, launcher: str):
    check(machine.aek("validate")["valid"], "aek validate finds a problem")
    if launcher == "works":
        check(json.loads(machine.must(machine.launcher, "validate"))["valid"], "The aek command finds a problem")
    for name in SKILLS:
        check((machine.project / f".claude/skills/aek-{name}/SKILL.md").is_file(), f"The {name} skill is missing")
    rules = json.loads((machine.project / ".claude/settings.json").read_text(encoding="utf-8"))["permissions"]["ask"]
    check(any("--approve" in rule for rule in rules), "Claude Code isn't told to ask before a test is approved")


def test_release(wheel: Path, sums: Path | None = None, previous: Path | None = None, source: Path | None = None,
                 tag: str | None = None) -> dict:
    version = inspect(wheel, sums, source, tag)
    report = {"file": wheel.name, "sha256": digest(wheel), "version": version, "system": sys.platform,
              "python": sys.version.split()[0]}
    with TemporaryDirectory(prefix="aek-release-", ignore_cleanup_errors=True) as directory:
        machine = Machine(Path(directory).resolve())
        if previous is not None:
            earlier = inspect(previous)
            check(earlier != version, "Give an earlier release to upgrade from")
            machine.install(previous, earlier)
            old_record(machine)
            report["aek_command"] = machine.install(wheel, version)
            open_old_record(machine)
            report["upgraded_from"] = earlier
        else:
            report["aek_command"] = machine.install(wheel, version)
            start_project(machine)
        project_is_set_up(machine, report["aek_command"])
        complete_a_task(machine)
        machine.must(machine.uv, "tool", "uninstall", PACKAGE)
        check(not machine.launcher.exists(), "Uninstalling left the aek command behind")
    return report | {"passed": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--sums", type=Path, help="SHA256SUMS file that must list the wheel")
    parser.add_argument("--source", type=Path, help="Package folder that the wheel must match, such as src/aek")
    parser.add_argument("--tag", help="Release tag that must match the wheel's version, such as v1.1.0")
    parser.add_argument("--previous", type=Path, help="Earlier release to set the project up with first")
    args = parser.parse_args()
    try:
        report = test_release(args.wheel.resolve(), args.sums, args.previous and args.previous.resolve(),
                              args.source and args.source.resolve(), args.tag or None)
    except (Failed, subprocess.SubprocessError, OSError, ValueError, LookupError, TypeError, zipfile.BadZipFile) as exc:
        problem = str(exc) if isinstance(exc, Failed) else f"{type(exc).__name__}: {exc}"
        print(json.dumps({"file": args.wheel.name, "passed": False, "problem": problem}, indent=2))
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
