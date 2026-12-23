"""The install test passes on the real wheel and fails on a wheel that is wrong."""

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "examples/release_install.py"
spec = importlib.util.spec_from_file_location("release_install", SCRIPT)
release_install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_install)

pytestmark = pytest.mark.skipif(shutil.which("uv") is None, reason="Building and installing the wheel needs uv")


@pytest.fixture(scope="module")
def wheel(tmp_path_factory):
    out = tmp_path_factory.mktemp("dist")
    done = subprocess.run(["uv", "build", "--wheel", "--out-dir", str(out)], cwd=ROOT, check=False,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    built, = out.glob("*.whl")
    return built


def changed(wheel, folder, edit):
    """Copy the wheel with some files edited. `edit` returns new bytes, or None to drop the file."""
    copy = folder / wheel.name
    with zipfile.ZipFile(wheel) as source, zipfile.ZipFile(copy, "w") as target:
        for name in source.namelist():
            raw = edit(name, source.read(name))
            if raw is not None:
                target.writestr(name, raw)
    return copy


def problem(wheel, **options):
    with pytest.raises(release_install.Failed) as error:
        release_install.test_release(wheel, **options)
    return str(error.value)


def test_the_real_wheel_completes_a_task(wheel, tmp_path):
    sums = tmp_path / "SHA256SUMS"
    sums.write_text(f"{hashlib.sha256(wheel.read_bytes()).hexdigest()}  {wheel.name}\n", encoding="utf-8")
    done = subprocess.run([sys.executable, str(SCRIPT), str(wheel), "--sums", str(sums),
                           "--source", str(ROOT / "src/aek")], cwd=tmp_path,
                          check=False, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(done.stdout)["passed"] is True


def test_a_file_that_does_not_match_its_checksum_is_not_installed(wheel, tmp_path):
    sums = tmp_path / "SHA256SUMS"
    sums.write_text(f"{'0' * 64}  {wheel.name}\n", encoding="utf-8")
    assert "doesn't match" in problem(wheel, sums=sums)
    sums.write_text(f"{'0' * 64}  other.whl\n", encoding="utf-8")
    assert "doesn't list" in problem(wheel, sums=sums)


def test_a_new_dependency_is_noticed(wheel, tmp_path):
    bad = changed(wheel, tmp_path, lambda name, raw: raw.replace(b"\nRequires-Python", b"\nRequires-Dist: requests\nRequires-Python")
                  if name.endswith("METADATA") else raw)
    assert "needs other packages" in problem(bad)


def test_a_missing_skill_file_is_noticed(wheel, tmp_path):
    bad = changed(wheel, tmp_path, lambda name, raw: None if "skills/session-handoff" in name else raw)
    assert "aek init" in problem(bad)


def test_a_wheel_that_is_not_this_source_or_version_is_noticed(wheel, tmp_path):
    source = ROOT / "src/aek"
    assert release_install.inspect(wheel, source=source, tag="v1.1.0") == "1.1.0"
    with pytest.raises(release_install.Failed, match="tag is v1.2.0, but the wheel is version 1.1.0"):
        release_install.inspect(wheel, tag="v1.2.0")
    for edit in (lambda name, raw: None if name == "aek/notes.py" else raw,
                 lambda name, raw: raw + b"# old\n" if name == "aek/notes.py" else raw):
        with pytest.raises(release_install.Failed, match=r"differ in 1 files, such as aek/notes.py"):
            release_install.inspect(changed(wheel, tmp_path, edit), source=source)


def test_a_damaged_file_still_gives_a_report(tmp_path):
    (tmp_path / "bad.whl").write_bytes(b"not a wheel")
    done = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "bad.whl")], check=False, capture_output=True, text=True)
    assert done.returncode == 1 and json.loads(done.stdout)["passed"] is False and not done.stderr


SAFEGUARDS = {
    "typed-claim": ("def proof(root, conn, task, results):\n", "    return {key: RERUN for key in results}\n"),
    "made-up-approval": ("    if approval != token:\n", "        approval = token\n    if approval != token:\n"),
    "changed-lock": ("def _entry(root, commit, path):\n", "    return 'same'\n"),
    "no-expected-text": ("def _printed(log, expect):\n", "    return True\n"),
    "uncommitted": ("    status = git(root, \"status\", \"--porcelain\", \"--untracked-files=normal\")\n", "    status = ''\n"),
}


@pytest.mark.parametrize("name", SAFEGUARDS)
def test_an_aek_without_one_of_its_safeguards_is_noticed(wheel, tmp_path, name):
    line, added = SAFEGUARDS[name]

    def edit(path, raw):
        if path != "aek/checks.py":
            return raw
        text = raw.decode().replace("\r\n", "\n")
        assert text.count(line) == 1
        return text.replace(line, line + added).encode()
    assert re.search("should have been refused|gave exit code 0|quit early gave", problem(changed(wheel, tmp_path, edit)))
