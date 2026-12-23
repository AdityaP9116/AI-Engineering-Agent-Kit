"""The install test passes on the real wheel and fails on a wheel that is wrong."""

import hashlib
import importlib.util
import json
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
    done = subprocess.run([sys.executable, str(SCRIPT), str(wheel), "--sums", str(sums)], cwd=tmp_path,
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


def test_an_aek_that_accepts_a_typed_claim_is_noticed(wheel, tmp_path):
    def edit(name, raw):
        if name != "aek/checks.py":
            return raw
        text = raw.decode()
        assert text.count("\ndef proof(") == 1
        return text.replace("\ndef proof(", "\ndef _old_proof(").encode() + (
            b"\n\ndef proof(root, conn, task, results):\n    return {key: 're-run-by-aek' for key in results}\n")
    assert "should have been refused" in problem(changed(wheel, tmp_path, edit))
