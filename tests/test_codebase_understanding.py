import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import aek
from aek.installation import init


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def run(root, *args):
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(Path(aek.__file__).resolve().parents[1])}
    return subprocess.run(
        [sys.executable, "-m", "aek", "--root", str(root), *args],
        cwd=root.parent, env=env, capture_output=True, text=True, check=False, timeout=30,
    )


def snapshot(root):
    return {
        path.relative_to(root): (
            ("link", os.readlink(path)) if path.is_symlink() else None if path.is_dir()
            else (path.stat().st_mtime_ns, path.read_bytes())
        )
        for path in root.rglob("*")
    }


@pytest.fixture
def bakery(tmp_path):
    root = tmp_path / "bakery"
    root.mkdir()
    git(root, "init", "-q")
    files = {
        "recipe.py": '"""Convert portions to grams."""\nfrom units import GRAMS\n\ndef recipe(n):\n'
                     '    if n < 0:\n        raise ValueError("negative portions")\n    return n * GRAMS\n',
        "units.py": "GRAMS = 60\n",
        "test_recipe.py": "from recipe import recipe\n\ndef test_batch():\n    assert recipe(2) == 120\n",
        "openspec/changes/portions/design.md": "# Portions\nKeep units in recipe.py so batch math is shared.\n",
        ".gitignore": "ignored.py\n",
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(root, "add", ".")
    git(root, "-c", "user.email=fixture@example.test", "-c", "user.name=Fixture",
        "-c", "commit.gpgsign=false", "commit", "-qm", "Share batch math")
    return root


def test_cli_reading_path_and_fallback_without_initialization(bakery):
    before = snapshot(bakery)
    result = run(bakery, "intelligence", "understand", "recipe.py", "--change", "portions")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    opening, intent, relationships = data["reading_path"]
    assert opening["evidence"][0] == {
        "path": "recipe.py", "line": 1, "text": '"""Convert portions to grams."""',
        "sha256": hashlib.sha256((bakery / "recipe.py").read_bytes()).hexdigest(),
    }
    assert intent["openspec"][0]["relationship"] == "path mention"
    assert intent["openspec"][0]["line"] == 2
    assert intent["commits"][0]["commit"] == data["checkout"]["revision"]
    assert intent["commits"][0]["subject"] == "Share batch math"
    assert relationships["source_imports"][0]["statement"] == "from units import GRAMS"
    assert relationships["source_imports"][0]["line"] == 2
    assert any(row["path"] == "test_recipe.py" and row["match"] == "lexical"
               for row in relationships["lexical_candidates"])
    assert "optional_guidance" not in data
    assert "digest" in data["check"]["procedure"] and "rejected input" in data["exercise"]
    assert snapshot(bakery) == before
    assert not (bakery / ".aek").exists()


def test_cli_local_decision_scope_and_no_writes(bakery):
    init(bakery, key="bakery")
    details = {
        "kind": "decision", "title": "Share batch math", "summary": "Keep one conversion rule.",
        "status": "validated", "approved_by": "Fixture", "alternatives": "Repeat batch math",
        "reversal_conditions": "Different portion units", "sources": ["git:recipe.py#L4"],
    }
    (bakery / "decision.json").write_text(json.dumps(details), encoding="utf-8")
    recorded = run(bakery, "knowledge", "add", "portions", "--data", "decision.json")
    assert recorded.returncode == 0, recorded.stderr
    config = bakery / ".aek/project.toml"
    with config.open("a", encoding="utf-8") as handle:
        handle.write('\n[intelligence]\ngraphify = true\nserena = true\nnotion = true\n'
                     'exclude = ["units.py", "out_of_scope.py"]\n')
    for name in ("ignored.py", "out_of_scope.py"):
        (bakery / name).write_text("from recipe import recipe\n", encoding="utf-8")
    outside = bakery.parent / "outside.py"
    outside.write_text("from recipe import recipe\n", encoding="utf-8")
    try:
        (bakery / "linked.py").symlink_to(outside)
    except OSError:
        pass
    before = snapshot(bakery)
    result = run(bakery, "intelligence", "understand", "recipe.py", "--line", "4",
                 "--change", "missing", "--decision", "portions", "--optional-guidance")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    opening, intent, relationships = data["reading_path"]
    assert opening["evidence"][0]["line"] == 4
    assert intent["decision"]["reference"] == "aek:knowledge/portions"
    assert intent["decision"]["sources"] == ["git:recipe.py#L4"]
    assert not intent["openspec"] and "No eligible" in intent["limits"][1]
    assert {row["path"] for row in relationships["lexical_candidates"]} == {"test_recipe.py"}
    assert relationships["source_imports"]  # A declaration can name an excluded file without reading it.
    assert "fallback" in data["navigation"] and data["optional_guidance"]
    for path in ("units.py", "ignored.py", "linked.py", "../outside.py"):
        denied = run(bakery, "intelligence", "understand", path)
        assert denied.returncode == 2 and not denied.stdout
    assert snapshot(bakery) == before


def test_cli_missing_knowledge_and_partial_clone_fallback(bakery):
    git(bakery, "config", "remote.fixture.promisor", "true")
    before = snapshot(bakery)
    result = run(bakery, "intelligence", "understand", "recipe.py", "--decision", "missing")
    assert result.returncode == 0, result.stderr
    intent = json.loads(result.stdout)["reading_path"][1]
    assert intent["commits"] == [] and "partial clone" in intent["limits"][2]
    assert intent["decision"] is None and "unavailable" in intent["limits"][0]
    assert snapshot(bakery) == before
