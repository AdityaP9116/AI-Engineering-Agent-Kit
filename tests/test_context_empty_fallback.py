"""Smoke tests for bounded advice after an empty native source search."""

import json
import subprocess

import pytest

from aek import intelligence_source as source
from aek.cli import main
from aek.core import Error
from aek.installation import init


@pytest.fixture
def checkout(tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init", "-q")
    init(tmp_path)
    (tmp_path / "worker.py").write_text("def process_request():\n    return 'ready'\n", encoding="utf-8")
    git("add", "--", "worker.py")
    git("-c", "user.email=test@example.com", "-c", "user.name=Fixture", "-c", "commit.gpgsign=false",
        "commit", "-qm", "fixture")
    return tmp_path


def retrieve(root, capsys, *options, fail=None):
    code = main(["--root", str(root), "context", "retrieve", *options])
    output = capsys.readouterr()
    if fail:
        assert code != 0 and fail in output.err
        assert "Retry with --path" not in output.out + output.err
        return None
    assert code == 0, output.err
    return json.loads(output.out)


def test_empty_broad_source_suggests_a_single_bounded_retry(checkout, capsys, monkeypatch):
    baseline = source.native
    calls = []

    def count(*args, **kwargs):
        calls.append((args, kwargs))
        return baseline(*args, **kwargs)

    monkeypatch.setattr(source, "native", count)
    empty = retrieve(checkout, capsys, "how is the request dispatched?", "--intent", "source",
                     "--budget", "1200", "--receipt", "bounded")
    assert empty["items"] == []
    assert empty["route"]["local_source"] == "no-local-match"
    advice = empty["route"]["fallback"]
    assert "--path" in advice and "--intent symbol --backend native" in advice
    assert "worker.py" not in advice and "://" not in advice
    assert len(calls) == empty["metrics"]["retrieval_operations"] == 1
    assert empty["metrics"]["external_operations"] == 0
    assert empty["remaining_estimate"] == 1200 - empty["metrics"]["selected_tokens_estimate"]

    scoped = retrieve(checkout, capsys, "process_request", "--intent", "symbol", "--backend", "native",
                      "--path", "worker.py", "--budget", "1200", "--receipt", "bounded")
    assert len(calls) == 2 and "fallback" not in scoped["route"]
    assert scoped["items"][0]["source"] == "worker.py"
    assert scoped["items"][0]["location"]["line"] == 1
    assert scoped["remaining_estimate"] == empty["remaining_estimate"] - scoped["metrics"]["selected_tokens_estimate"]


def test_scope_and_budget_are_not_broad_no_match(checkout, capsys):
    scoped = retrieve(checkout, capsys, "absent lexical phrase", "--intent", "source", "--path", "worker.py")
    assert not scoped["items"] and "fallback" not in scoped["route"]
    limited = retrieve(checkout, capsys, "process_request", "--intent", "source", "--budget", "100")
    assert not limited["items"]
    assert limited["route"].get("truncated") or limited["omitted"]["budget"] or (
        "budget" in limited["route"]["reason"].casefold()
    )
    assert "local_source" not in limited["route"] and "fallback" not in limited["route"]


def test_unreadable_scope_is_not_no_match(checkout, capsys, monkeypatch):
    def unreadable(*args, **kwargs):
        raise OSError("Synthetic unreadable source")

    monkeypatch.setattr(source, "read", unreadable)
    result = retrieve(checkout, capsys, "not in source", "--intent", "source")
    assert not result["items"] and result["route"]["files_skipped"] > 0
    assert "local_source" not in result["route"] and "fallback" not in result["route"]


def test_backend_failure_stays_a_failure(checkout, capsys, monkeypatch):
    def failed(*args, **kwargs):
        raise Error("Synthetic native retrieval failure")

    monkeypatch.setattr(source, "native", failed)
    retrieve(checkout, capsys, "not in source", "--intent", "source", fail="Synthetic native retrieval failure")
