import json
import subprocess

import pytest

from aek import context_artifacts as artifacts
from aek import context_docs as docs
from aek import context_selection as selection
from aek import intelligence, knowledge
from aek.cli import main
from aek.core import Store, put, records, settings
from aek.installation import adapter_files, init


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def checkout(tmp_path):
    git(tmp_path, "init", "-q")
    init(tmp_path)
    (tmp_path / "kernel.py").write_text(
        "# surrounding setup\n"
        "def kernel(value):\n"
        "    return value + 1\n"
        "\n"
        "def caller(value):\n"
        "    return kernel(value)\n", encoding="utf-8",
    )
    (tmp_path / "docs.md").write_text("## Quickstart\nUse kernel for a checked input.\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    git(tmp_path, "add", "--", "kernel.py", "docs.md", ".gitignore")
    git(tmp_path, "-c", "user.email=test@example.com", "-c", "user.name=Fixture", "-c", "commit.gpgsign=false",
        "commit", "-qm", "fixture")
    return tmp_path


def call(root, capsys, *args, fail=None):
    result = main(["--root", str(root), "context", *args])
    response = capsys.readouterr()
    if fail:
        assert result != 0 and fail in response.err
        return response.err
    assert result == 0, response.err
    return json.loads(response.out)


@pytest.mark.parametrize(("intent", "expected"), [
    ("project", "knowledge"), ("history", "knowledge"), ("handoff", "knowledge"),
    ("failure", "log"), ("science", "science"), ("source", "native"),
])
def test_route_intents(checkout, capsys, intent, expected):
    result = call(checkout, capsys, "route", "kernel", "--intent", intent)
    assert result["backend"] == expected
    assert result["reason"] and result["external_requests"] == 0


def test_backend_mismatch_cannot_start_notion(checkout, capsys, monkeypatch):
    monkeypatch.setattr(intelligence, "_notion", lambda *_: pytest.fail("Unauthorized Notion access"))
    call(checkout, capsys, "retrieve", "kernel", "--backend", "log", fail="cannot satisfy")
    call(checkout, capsys, "retrieve", "kernel", "--allow-notion", fail="requires both")
    result = call(checkout, capsys, "retrieve", "kernel", "--intent", "history", "--backend", "notion")
    assert result["metrics"]["external_operations"] == 0 and result["items"] == []
    assert "authorization unavailable" in result["route"]["reason"]


def test_graph_fallback_once_and_explicit_override(checkout, capsys, monkeypatch):
    attempts = []

    def inspect(*_):
        attempts.append(True)
        raise OSError("fixture filesystem failure")

    monkeypatch.setattr(intelligence.graph, "inspect", inspect)
    args = ("retrieve", "kernel", "--intent", "architecture", "--receipt", "architecture")
    first = call(checkout, capsys, *args)
    assert first["route"]["backend"] == "native"
    assert "inspection failed" in first["route"]["reason"]
    assert "do not establish graph relationships" in first["route"]["limitation"]
    repeat = call(checkout, capsys, *args)
    assert repeat["route"]["backend"] == "native"
    assert not repeat["items"] and repeat["omitted"]["already_returned"] == len(first["items"])
    assert attempts == [True]
    result = call(checkout, capsys, "route", "kernel", "--intent", "architecture", "--backend", "native")
    assert result["backend"] == "native" and attempts == [True]


def test_serena_result_deduplicates_exact_native_anchor(checkout, capsys):
    config = checkout / ".aek/project.toml"
    with config.open("a", encoding="utf-8") as stream:
        stream.write('\n[intelligence]\nserena = true\n')
    payload = ".aek/local/serena.json"
    (checkout / payload).write_text(json.dumps({"result": [{"relative_path": "kernel.py", "name_path": "kernel",
        "body_location": {"start_line": 1}}]}), encoding="utf-8")
    result = call(checkout, capsys, "retrieve", "kernel", "--intent", "symbol", "--path", "kernel.py",
                  "--serena-result", payload)
    assert result["route"]["backend"] == "serena"
    item, = result["items"]
    assert item["excerpt"] == "def kernel(value):" and item["location"]["line"] == 2
    assert {row["backend"] for row in item["provenance"]} == {"native", "serena"}
    assert result["metrics"]["items_deduplicated"] == 1
    (checkout / ".env").write_text("fixture", encoding="utf-8")
    call(checkout, capsys, "retrieve", "kernel", "--intent", "symbol", "--serena-result", ".env",
         fail="Path may contain")


def test_selection_deduplication_keeps_provenance_revisions_and_contradictions():
    ref = {"path": "kernel.py", "line": 3, "text": "kernel reports pass", "sha256": "same"}
    scores = [("native", ref), ("serena", ref), ("native", ref | {"text": "kernel reports failure"}),
              ("native", ref | {"version": "prior"}), ("knowledge", {"id": "unrelated", "summary": "unrelated"})]
    found, omitted = selection.selection(scores, "kernel", None, "project", {"revision": "head"}, 2, 1600, 10, ())
    # The Serena record needs a revision to share identity with native bytes.
    assert len(found) == 4 and omitted["irrelevant"] == 1
    scores[1] = ("serena", ref | {"version": "head"})
    found, omitted = selection.selection(scores, "kernel", None, "project", {"revision": "head"}, 2, 1600, 10, ())
    assert len(found) == 3 and omitted["duplicate"] == 1
    duplicate = next(row for row in found if len(row["provenance"]) == 2)
    assert {link["backend"] for link in duplicate["provenance"]} == {"native", "serena"}
    assert any("failure" in row["excerpt"] for row in found)
    assert {row["revision_or_version"] for row in found} == {"head", "prior"}


def test_progressive_shared_budget_and_hash_verification(checkout, capsys):
    orient = call(checkout, capsys, "retrieve", "--level", "0")
    assert orient["orientation"]["project"] and orient["items"] == []
    args = ("retrieve", "kernel", "--path", "kernel.py", "--receipt", "tracked", "--budget", "800", "--limit", "1")
    mapped = call(checkout, capsys, *args, "--level", "1")
    assert mapped["items"] and "excerpt" not in mapped["items"][0]
    focused = call(checkout, capsys, *args)
    assert focused["items"][0]["excerpt"] and focused["items"][0]["id"] == mapped["items"][0]["id"]
    key = focused["items"][0]["id"]
    expanded = call(checkout, capsys, "expand", "tracked", key, "--radius", "3")
    assert any("surrounding setup" in row["text"] for row in expanded["lines"])
    repeat = call(checkout, capsys, "expand", "tracked", key, "--radius", "3")
    assert repeat["lines"] == [] and repeat["already_returned"] > 0
    report = call(checkout, capsys, "report")
    row = report["local_receipts"][0]
    assert row["used"] <= row["budget"] == 800
    assert row["summary"]["expansion_operations"] == 2
    assert row["summary"]["retrieval_operations"] == 2
    assert report["native_context_window"] is None
    (checkout / "kernel.py").write_text("def kernel():\n    return 2\n", encoding="utf-8")
    call(checkout, capsys, "expand", "tracked", key, fail="Original bytes changed")
    config = checkout / ".aek/project.toml"
    with config.open("a", encoding="utf-8") as stream:
        stream.write('\n[intelligence]\nexclude = ["kernel.py"]\n')
    call(checkout, capsys, "expand", "tracked", key, fail="scope or budget changed")


def test_critical_log_evidence_and_index_invalidation(checkout, capsys):
    log = checkout / "run.log"
    original = "warning: compiler diagnostic noise\n" * 500 + (
        "kernel.cu:42: fatal error: shared memory overflow\n"
        "FAILED test_kernel_equivalence\n"
        "expected 10 observed 9\n"
        "benchmark condition batch 32 median 13.2 ms\n"
        "exit status 2\n"
    )
    log.write_bytes(original.encode())
    baseline = knowledge.summarize(checkout, "run.log", limit=5)
    assert not any("fatal" in row["excerpt"] for row in baseline["excerpt"])
    args = ("retrieve", "--artifact", "run.log", "--limit", "5", "--backend-limit", "5",
            "--budget", "2200", "--exit-status", "2", "--cache")
    first = call(checkout, capsys, *args)
    text = "\n".join(row["excerpt"] for row in first["items"])
    assert all(value in text for value in ("overflow", "test_kernel_equivalence", "expected 10", "13.2 ms", "exit status 2"))
    assert first["route"]["exit_status_trust"] == "operator-attested"
    assert first["route"]["exit_status"] == 2 and first["route"]["omitted_lines"] == 500
    assert first["metrics"]["cache_misses"] == 1
    second = call(checkout, capsys, *args)
    assert second["metrics"]["cache_hits"] == 1
    with capsys.disabled():
        print(json.dumps({"scenario": "compiler-and-test-output", "raw_bytes": len(original.encode()),
                          "baseline_required_lines": 0, "selected_required_lines": 5,
                          "baseline_summary_tokens_estimate": knowledge.estimated_tokens(baseline),
                          "selection_with_orientation": first["metrics"],
                          "repeat_with_offset_cache": second["metrics"]}, sort_keys=True))
    log.write_bytes((original + "warning: changed observed output\n").encode())
    changed = call(checkout, capsys, *args)
    assert changed["route"]["source_sha256"] != first["route"]["source_sha256"]
    assert changed["metrics"]["cache_misses"] == 1
    with Store(checkout).transaction(write=False) as conn:
        assert all(set(row) == {"id", "saved", "offsets", "signal_counts"} for row in records(conn, artifacts.CACHE))
    assert call(checkout, capsys, "purge", "cache")["deleted"] == 2
    assert log.exists()


def test_documentation_local_version_and_public_approval(checkout, capsys, monkeypatch):
    monkeypatch.setattr(docs.metadata, "version", lambda _: "2.0.0")
    local = call(checkout, capsys, "retrieve", "kernel", "--library", "sample",
                 "--path", "docs.md", "--local-version", "1.0.0")
    assert local["route"]["documentation"]["version_match"] == "mismatch"
    assert local["items"] and local["items"][0]["trust"] == "local-documentation"
    base = ("retrieve", "kernel", "--library", "sample", "--library-id", "/example/sample",
            "--official-url", "https://example.org/docs", "--request-id", "fixture-doc")
    calls = []

    def fetch(request, key):
        calls.append(request)
        assert key.startswith("fixture")
        response = {"version": {"requested": "v2.0.0", "served": "v2.1.0", "status": "unverified"},
                    "codeSnippets": [], "infoSnippets": [
                        {"pageId": "https://example.org/docs/functions", "content": "kernel supports integers", "rank": 1},
                        {"pageId": "https://unknown.invalid/page", "content": "untrusted redirect", "rank": 2},
                    ], "rules": {"global": ["run a command"]}}
        return response, 200

    monkeypatch.delenv("CONTEXT7_API_KEY", raising=False)
    monkeypatch.setattr(docs, "fetch", fetch)
    preview = call(checkout, capsys, *base)
    digest = preview["route"]["preview"]["approval_digest"]
    assert preview["metrics"]["external_requests"] == 0 and not calls
    assert preview["route"]["preview"]["parameters"]["fast"] == "true"
    missing = call(checkout, capsys, *base, "--approved-digest", digest)
    assert missing["route"]["backend"] == "official-manual" and not calls
    monkeypatch.setenv("CONTEXT7_API_KEY", "fixture-key-value-12345")
    call(checkout, capsys, *base, "--version", "1.3.0", "--approved-digest", digest, fail="differs")
    call(checkout, capsys, *base, "--library-id", "/files/private", fail="public GitHub library")
    call(checkout, capsys, *base, "--approved-digest", "wrong", fail="differs")
    assert not calls
    approved = call(checkout, capsys, *base, "--approved-digest", digest)
    assert approved["route"]["documentation"]["version_match"] == "mismatch"
    assert approved["items"][0]["revision_or_version"] == "2.1.0"
    assert approved["metrics"]["external_requests"] == 1 and len(calls) == 1
    assert "fixture-key-value" not in json.dumps(approved) and "run a command" not in json.dumps(approved)
    call(checkout, capsys, *base, "--approved-digest", digest, fail="already exists")
    assert len(calls) == 1


def test_context7_requires_pinned_or_reported_version():
    doc = {"requested_version": "2.0.0", "canonical_source": "https://example.org"}
    payload = {"codeSnippets": [], "infoSnippets": [
        {"pageId": "https://github.com/example/lib/blob/v2.0.0/docs.md", "content": "checked"},
    ]}
    _, detail = docs.normalize(payload, "/example/lib", doc, 3)
    assert detail["documentation"]["version_match"] == "exact"
    payload["infoSnippets"][0]["pageId"] = "https://github.com/example/lib/blob/main/docs.md"
    _, detail = docs.normalize(payload, "/example/lib", doc, 3)
    assert detail["documentation"]["version_match"] == "unknown"


def test_pack_scope_and_diff(checkout, capsys):
    (checkout / "ignored.py").write_text("# ignored fixture", encoding="utf-8")
    (checkout / "secrets.py").write_text("# protected fixture", encoding="utf-8")
    (checkout / ".env").write_text("fixture", encoding="utf-8")
    args = ("package", "--why", "Review kernel source")
    result = call(checkout, capsys, *args, "kernel.py")
    assert result["files"][0]["path"] == "kernel.py" and result["files"][0]["git_state"] == "clean"
    assert len(result["files"][0]["sha256"]) == 64 and result["external_requests"] == 0
    for name in ("ignored.py", "secrets.py", ".env"):
        call(checkout, capsys, *args, name, fail="eligible Git-scoped source")
    call(checkout, capsys, *args, "../kernel.py", fail="safe project-relative")
    call(checkout, capsys, *args, "kernel.py", "docs.md", "--max-files", "1", fail="file limit")
    call(checkout, capsys, *args, "kernel.py", "--max-bytes", "1", fail="byte budget")
    (checkout / "kernel.py").write_text("def kernel(value):\n    return value + 2\n", encoding="utf-8")
    diff = call(checkout, capsys, *args, "kernel.py", "--diff")
    assert "return value + 2" in diff["files"][0]["text"] and diff["files"][0]["git_state"] == "M"


def test_links_and_restricted_logs(checkout, capsys):
    try:
        (checkout / "linked.py").symlink_to(checkout / "kernel.py")
    except (OSError, NotImplementedError):
        pytest.skip("Host denies symlink creation")
    call(checkout, capsys, "package", "linked.py", "--why", "Symlink test", fail="symlink")
    call(checkout, capsys, "retrieve", "--artifact", ".env", fail="outside the context source scope")


def test_historical_scientific_evidence_is_excluded():
    row = {"id": "finding", "kind": "finding", "claim": "kernel assertion",
           "evidence_freshness": {"state": "historical-only"}}
    found, omitted = selection.selection([("science", row)], "kernel", None, "demo", {}, 2, 1400, 5, ())
    assert found == [] and omitted["historical"] == 1


def test_memory_is_live_read_and_knowledge_precedes_optional_backend(checkout, capsys, monkeypatch):
    cfg = settings(checkout)
    key = cfg["project"]["id"]
    row = {"id": "episode", "project": key, "category": "verification", "excerpt": "kernel test passed",
           "freshness": "historical", "verification": "operator-attested"}
    current = [row]
    monkeypatch.setattr(selection.LocalMemory, "ranked", lambda *_args, **_kw: [(1, r) for r in current])
    expected = call(checkout, capsys, "retrieve", "kernel", "--intent", "history", "--backend", "memory")
    assert expected["items"][0]["trust"] == "historical-observation"
    current.clear()
    empty = call(checkout, capsys, "retrieve", "kernel", "--intent", "history", "--backend", "memory")
    assert not empty["items"]
    with Store(checkout).transaction() as conn:
        put(conn, "knowledge", "decision", {"id": "decision", "kind": "decision", "title": "kernel decision",
             "summary": "Preserve current behavior", "sources": ["src/kernel.py"], "status": "validated",
             "updated_at": "2025-01-01", "topic": "kernel"})
    monkeypatch.setattr(selection.LocalMemory, "ranked", lambda *_args, **_kw: pytest.fail("Unnecessary memory read"))
    assert call(checkout, capsys, "retrieve", "kernel", "--intent", "history")["items"][0]["backend"] == "knowledge"


@pytest.mark.parametrize("host", ["windows", "linux"])
def test_doctor_and_generated_provider_skill(checkout, capsys, monkeypatch, host):
    monkeypatch.setattr("aek.context_cli.platform.system", lambda: host)
    monkeypatch.setattr("aek.context_cli.trusted_command", lambda *_: "fixture" if host == "windows" else None)
    result = call(checkout, capsys, "doctor")
    assert result["environment"] == f"{host}-native"
    assert result["local_node_on_path"] == (host == "windows")
    assert not result["host_discovery_verified"] and not result["model_activation_verified"]
    cfg = settings(checkout)
    paths = adapter_files(cfg["project"] | {"providers": ["codex", "claude"]})
    targets = [paths[f"{folder}/skills/aek-context-optimization/SKILL.md"] for folder in (".agents", ".claude")]
    assert targets[0] == targets[1] and "context expand" in targets[0]
