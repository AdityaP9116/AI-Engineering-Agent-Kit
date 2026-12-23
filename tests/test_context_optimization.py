import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest

from aek import context_artifacts as artifacts
from aek import context_docs as docs
from aek import context_selection as selection
from aek import intelligence, knowledge
from aek.cli import main, parser, run
from aek.core import Error, Store, get, put, records, settings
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


def test_scientific_orientation_does_not_select_unrelated_future_task(checkout, capsys):
    from aek import research, workflow, workflow_modules

    cfg = settings(checkout)
    with Store(checkout).transaction() as conn:
        phase = research.new_phase(conn, "baseline", {"objective": "Review kernel", "questions": ["Which path?"]})
        research.add_item(conn, phase["id"], "source", "kernel", {
            "title": "Kernel", "reference": "git:kernel.py", "method": "Review", "limitations": "Fixture",
        })
        historical = workflow.create(conn, "past-review", "Kernel review", ["Evidence"], {})
        put(conn, "workflow", historical["id"], historical | {"stage": "COMPLETE", "research": {"phase": "baseline"}},
            replace=True)
        workflow.create(conn, "active", "Active research", ["Evidence"], {})
        workflow.create(conn, "unfinished", "Unfinished prerequisite", ["Evidence"], {})
        contract = workflow_modules.create_contract(
            checkout, conn, cfg["project"]["id"], "research", None, {"dependencies": ["unfinished"]},
        )
        workflow.create(conn, "future", "Newly registered future work", ["Evidence"], {}, contract=contract)
    phase_read = call(checkout, capsys, "retrieve", "kernel", "--phase", "baseline", "--budget", "1200")
    assert phase_read["orientation"]["workflow"]["id"] == "past-review"
    assert phase_read["orientation"]["phase"] == "baseline"
    implicit = call(checkout, capsys, "retrieve", "--level", "0", "--budget", "1200")["orientation"]
    assert "workflow" not in implicit and implicit["task_selection"]["state"] == "multiple"
    assert implicit["task_selection"]["candidates"] == ["active", "unfinished"]
    explicit = call(checkout, capsys, "retrieve", "--workflow", "future", "--level", "0",
                    "--budget", "1200")["orientation"]
    assert explicit["task_selection"]["state"] == "dependency-blocked"
    assert explicit["snapshot"]["project"] == cfg["project"]["id"]


def test_missing_local_charter_has_explicit_fallback_without_remote_access(checkout, capsys, monkeypatch):
    monkeypatch.setattr(intelligence, "_notion", lambda *_: pytest.fail("Unexpected remote lookup"))
    result = call(checkout, capsys, "retrieve", "research charter", "--intent", "history", "--backend", "knowledge")
    assert result["route"]["local_knowledge"] == "no-local-match"
    assert "Notion" in result["route"]["fallback"]
    assert result["items"] == []


def test_task_utilization_opt_in_scopes_retrieval_and_expansion(checkout, capsys):
    from aek import workflow

    with Store(checkout).transaction() as conn:
        workflow.create(conn, "instrumented", "Review kernel", ["Evidence"], {})
        row = workflow.create(conn, "previous", "Prior review", ["Evidence"], {})
        put(conn, "workflow", "previous", row | {"stage": "COMPLETE"}, replace=True)
    args = ("retrieve", "kernel", "--backend", "native", "--path", "kernel.py", "--budget", "1600")
    first = call(checkout, capsys, *args, "--workflow", "instrumented", "--receipt", "earlier")
    assert "utilization" not in first
    with (checkout / ".aek/project.toml").open("a", encoding="utf-8") as config:
        config.write("\n[observability]\ntask_utilization = true\n")
    assert call(checkout, capsys, "expand", "earlier", first["items"][0]["id"])["source"] == "kernel.py"
    assert "utilization" not in call(checkout, capsys, *args)
    assert "utilization" not in call(checkout, capsys, *args, "--workflow", "previous")
    assert "utilization" not in call(checkout, capsys, *args, "--workflow", "instrumented", "--level", "0")
    call(checkout, capsys, *args, "--workflow", "instrumented")
    named = call(checkout, capsys, *args, "--workflow", "instrumented", "--receipt", "later")
    assert named["utilization"]["state"] == "recorded"
    expanded = call(checkout, capsys, "expand", "later", named["items"][0]["id"], "--radius", "2")
    assert expanded["utilization"]["state"] == "recorded"
    report = call(checkout, capsys, "report", "--workflow", "instrumented")
    activity = report["task_utilization"]
    assert activity["operations"] == {"retrieve": 2, "expand": 1}
    assert activity["receipts"] == ["later"]
    assert activity["repeated_evidence_deliveries"] == len(named["items"])
    assert activity["native_session"] is None and activity["reported_provider_tokens"] is None
    assert call(checkout, capsys, "report", "--workflow", "instrumented") == report
    assert call(checkout, capsys, "purge", "utilization")["deleted"] == 3
    after = call(checkout, capsys, "report", "--workflow", "instrumented")
    assert after["local_receipts"] == report["local_receipts"]
    assert after["task_utilization"]["operations"] == {}


def test_utilization_failure_does_not_create_successful_activity_or_corrupt_receipt(checkout, capsys, monkeypatch):
    from aek import task_utilization, workflow

    row = {"kind": "knowledge", "title": "Fixture evidence", "summary": "Review the kernel"}
    with Store(checkout).transaction() as conn:
        workflow.create(conn, "inspect", "Review kernel", ["Evidence"], {})
        knowledge.knowledge(conn, "fixture", row)
    with (checkout / ".aek/project.toml").open("a", encoding="utf-8") as config:
        config.write("\n[observability]\ntask_utilization = true\n")
    call(checkout, capsys, "retrieve", "fixture", "--intent", "failure", "--workflow", "inspect",
         "--receipt", "failed", fail="Supply an approved existing")
    original = task_utilization.record

    def interrupt(conn, cfg, observation):
        original(conn, cfg, observation)
        raise Error("Fixture journal interruption")

    monkeypatch.setattr(task_utilization, "record", interrupt)
    completed = call(checkout, capsys, "retrieve", "fixture", "--intent", "history", "--workflow", "inspect",
                     "--receipt", "completed")
    assert completed["utilization"]["state"] == "recording-failed"
    report = call(checkout, capsys, "report", "--workflow", "inspect")
    assert report["task_utilization"]["outcomes"] == {"failed": 1}
    assert [receipt["id"] for receipt in report["local_receipts"]] == ["completed"]


def test_compact_uses_exact_selected_evidence_and_full_budget(checkout, capsys):
    args = ("retrieve", "kernel", "--backend", "native", "--path", "kernel.py", "--budget", "1200")
    full = call(checkout, capsys, *args)
    brief = call(checkout, capsys, *args, "--representation", "compact", "--receipt", "compact")
    assert full["omitted"] == brief["omitted"]
    assert full["remaining_estimate"] == brief["remaining_estimate"]
    assert brief["representation"]["rendered"]["selected_bytes"] < full["metrics"]["selected_bytes"]
    for left, right in zip(full["items"], brief["items"], strict=True):
        fields = ("id", "location", "source", "source_sha256", "revision_or_version", "freshness",
                  "trust", "type", "excerpt", "expansion")
        assert all(left.get(field) == right.get(field) for field in fields)
    item = brief["items"][0]["id"]
    assert call(checkout, capsys, "expand", "compact", item)["source"] == "kernel.py"
    (checkout / "kernel.py").write_text("def kernel(value): return value", encoding="utf-8")
    call(checkout, capsys, "expand", "compact", item, fail="Original bytes changed")


def test_utilization_replay_concurrency_and_retention(checkout, monkeypatch):
    from aek import task_utilization, workflow

    cfg, store = settings(checkout), Store(checkout)
    with store.transaction() as conn:
        workflow.create(conn, "review", "Review kernel", ["Evidence"], {})
    row = task_utilization.observation(checkout, cfg, "fixture", "review", "retrieve",
                                       "completed", None, "native", {"items_selected": 1}, 0.25)
    barrier = Barrier(2)

    def write():
        barrier.wait(timeout=10)
        return task_utilization.write(store, cfg, row)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(write) for _ in range(2)]
        assert sorted(future.result(timeout=15) for future in futures) == ["recorded", "reused"]
    with store.transaction() as conn:
        put(conn, task_utilization.KIND, "expired", row | {"id": "expired", "at": "2000-01-01"}, replace=True)
        monkeypatch.setattr(task_utilization, "MAX_OBSERVATIONS", 1)
        recent = row | {"id": "recent", "at": "2099-01-01"}
        assert task_utilization.record(conn, cfg, recent) == "recorded"
        assert [record["id"] for record in records(conn, task_utilization.KIND)] == ["recent"]
        assert task_utilization.report(checkout, cfg, conn, "review")["operations"] == {"retrieve": 1}


def test_phase_orientation_distinguishes_a_consumer_from_the_producer(checkout, capsys):
    from aek import research, workflow, workflow_modules

    project = settings(checkout)["project"]["id"]
    with Store(checkout).transaction() as conn:
        research.new_phase(conn, "study", {"objective": "Review kernel", "questions": ["Which path?"]})
        pin = {"ref": "phase:study"}
        for task, module in (("producer", "research"), ("consumer", "planning")):
            contract = workflow_modules.create_contract(checkout, conn, project, module, None, {})
            if task == "producer":
                contract["completed"] = [{"module": module, "outputs": [pin]}]
            else:
                contract["inputs"] = [pin]
            row = workflow.create(conn, task, "Review kernel", ["Evidence"], {}, contract=contract)
            put(conn, "workflow", task, row | {"stage": "COMPLETE"}, replace=True)
    args = ("retrieve", "kernel", "--phase", "study", "--budget", "1200")
    orientation = call(checkout, capsys, *args)["orientation"]
    assert orientation["workflow"]["id"] == "producer"
    assert orientation["task_selection"]["phase_link"] == "produced"
    explicit = call(checkout, capsys, *args, "--workflow", "consumer")["orientation"]
    assert explicit["task_selection"]["phase_link"] == "consumes"
    with Store(checkout).transaction() as conn:
        producer = get(conn, "workflow", "producer")
        producer["contract"]["completed"] = []
        put(conn, "workflow", "producer", producer, replace=True)
    consumer_only = call(checkout, capsys, *args)["orientation"]
    assert "workflow" not in consumer_only
    assert consumer_only["task_selection"]["state"] == "related-only"


@pytest.mark.parametrize("submitted", [False, True])
def test_orientation_marks_changed_artifact_evidence(checkout, capsys, submitted):
    from aek import workflow, workflow_modules

    project = settings(checkout)["project"]["id"]
    with Store(checkout).transaction() as conn:
        artifact = knowledge.knowledge(conn, "report", {
            "kind": "knowledge", "title": "Report", "summary": "Original evidence",
        })
        contract = workflow_modules.create_contract(
            checkout, conn, project, "verification", None,
            {} if submitted else {"inputs": ["knowledge:report"]},
        )
        row = workflow.create(conn, "review", "Review kernel", ["Evidence"], {}, contract=contract)
        if submitted:
            contract["submission"] = {"outputs": [workflow_modules.artifact(checkout, conn, "knowledge:report")]}
            put(conn, "workflow", "review", row | {"stage": "VERIFY", "contract": contract}, replace=True)
        put(conn, "knowledge", "report", artifact | {"summary": "Revised evidence"}, replace=True)
    args = ("retrieve", "--level", "0", "--budget", "1200")
    explicit = call(checkout, capsys, *args, "--workflow", "review")["orientation"]
    assert explicit["task_selection"]["state"] == "evidence-stale"
    implicit = call(checkout, capsys, *args)["orientation"]
    assert "workflow" not in implicit
    assert implicit["task_selection"]["counts"] == {"evidence-stale": 1}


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


@pytest.mark.parametrize("exhausted", [False, True])
def test_empty_expansions_share_receipt_operation_ceiling(checkout, capsys, exhausted):
    args = ("retrieve", "kernel", "--path", "kernel.py", "--receipt", "tracked", "--budget", "800", "--limit", "1")
    focused = call(checkout, capsys, *args)
    key = focused["items"][0]["id"]
    expand = ("expand", "tracked", key, "--radius", "8")
    if not exhausted:
        assert call(checkout, capsys, *expand)["lines"]
    with Store(checkout).transaction() as conn:
        row = get(conn, selection.RECEIPT, "tracked")
        row["operations"] = 61
        if exhausted:
            row["used"] = row["budget"]
        expected_spent = row["used"]
        put(conn, selection.RECEIPT, "tracked", row, replace=True)
    for _ in range(3):
        result = call(checkout, capsys, *expand)
        assert not result["lines"] and result["selected_tokens_estimate"] == 0
        assert result["remaining_estimate"] == 800 - expected_spent
    call(checkout, capsys, *expand, fail="operation limit")
    call(checkout, capsys, *args, fail="operation limit")
    stored, = call(checkout, capsys, "report")["local_receipts"]
    assert stored["operations"] == 64 and stored["used"] == expected_spent


def test_concurrent_expansions_share_the_last_operation(checkout, capsys):
    result = call(checkout, capsys, "retrieve", "kernel", "--path", "kernel.py", "--receipt", "race", "--limit", "1")
    key = result["items"][0]["id"]
    with Store(checkout).transaction() as conn:
        tracked = get(conn, selection.RECEIPT, "race")
        tracked["operations"] = 63
        put(conn, selection.RECEIPT, "race", tracked, replace=True)

    barrier = Barrier(2)

    def expand():
        args = parser().parse_args(["--root", str(checkout), "context", "expand", "race", key])
        barrier.wait(timeout=15)
        try:
            return run(args)
        except Error as exc:
            return str(exc)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(expand) for _ in range(2)]
        outcomes = [job.result(timeout=20) for job in futures]
    winner, = [result for result in outcomes if isinstance(result, dict)]
    rejected, = [result for result in outcomes if isinstance(result, str)]
    assert winner["lines"] and "operation limit" in rejected
    with Store(checkout).transaction(write=False) as conn:
        stored = get(conn, selection.RECEIPT, "race")
    assert stored["operations"] == 64
    assert stored["used"] == tracked["used"] + winner["selected_tokens_estimate"]


def test_concurrent_external_receipt_and_request_approval(checkout, capsys, monkeypatch):
    base = ("retrieve", "kernel", "--library", "sample", "--version", "2.0.0", "--library-id", "/example/sample",
            "--official-url", "https://example.org/docs", "--request-id", "concurrent-doc")
    receipt_args = ("--receipt", "shared", "--budget", "900")
    preview = call(checkout, capsys, *base)
    digest = preview["route"]["preview"]["approval_digest"]
    approved = (*base, "--approved-digest", digest)
    focus = call(checkout, capsys, "retrieve", "kernel", "--path", "kernel.py", "--limit", "1", *receipt_args)
    item = focus["items"][0]["id"]
    monkeypatch.setenv("CONTEXT7_API_KEY", "fixture-key-value-12345")
    with Store(checkout).transaction() as conn:
        tracked = get(conn, selection.RECEIPT, "shared")
        tracked["operations"] = 63
        put(conn, selection.RECEIPT, "shared", tracked, replace=True)

    dispatched, complete = Event(), Event()

    def fetch(request, _key):
        assert request["approval_digest"] == digest
        assert not dispatched.is_set()
        dispatched.set()
        assert complete.wait(timeout=15)
        return {"codeSnippets": [], "infoSnippets": [
            {"pageId": "https://example.org/docs/k", "content": "kernel accepts integers", "rank": 1},
        ]}, 100

    monkeypatch.setattr(docs, "fetch", fetch)
    args = parser().parse_args(["--root", str(checkout), "context", *approved, *receipt_args])
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(run, args)
        try:
            assert dispatched.wait(timeout=15)
            call(checkout, capsys, "expand", "shared", item, fail="external retrieval in progress")
            call(checkout, capsys, *approved, *receipt_args, fail="external retrieval in progress")
            call(checkout, capsys, *approved, "--receipt", "shared", "--budget", "901", fail="scope or budget changed")
            call(checkout, capsys, *approved, "--receipt", "second", fail="already exists")
        finally:
            complete.set()
        result = pending.result(timeout=15)
    assert result["items"] and result["metrics"]["external_requests"] == 1
    call(checkout, capsys, *approved, *receipt_args, fail="operation limit")
    call(checkout, capsys, "expand", "shared", item, fail="operation limit")
    with Store(checkout).transaction(write=False) as conn:
        final = get(conn, selection.RECEIPT, "shared")
        assert get(conn, selection.RECEIPT, "second") is None
    assert final["operations"] == 64 and final["requests"] == 1 and "external_reservation" not in final
    assert final["used"] == tracked["used"] + result["metrics"]["selected_tokens_estimate"] <= 900


def test_notion_dispatch_requires_receipt_reservation(checkout, capsys, monkeypatch):
    calls = []

    def read_notion(*_):
        with Store(checkout).transaction(write=False) as conn:
            row = get(conn, selection.RECEIPT, "notion")
        assert row["requests"] == 1 and row["external_reservation"]
        calls.append(True)
        return [], {}

    monkeypatch.setattr(intelligence, "_ready_notion", lambda *_: True)
    monkeypatch.setattr(intelligence, "_notion", read_notion)
    args = ("retrieve", "kernel", "--backend", "notion", "--receipt", "notion")
    call(checkout, capsys, *args)
    assert not calls
    approved = call(checkout, capsys, *args, "--allow-notion")
    assert approved["metrics"]["external_operations"] == 1
    call(checkout, capsys, *args, "--allow-notion", fail="already authorized")
    assert calls == [True]


def test_stale_approval_attempt_cannot_dispatch_after_local_expansion(checkout, capsys, monkeypatch):
    base = ("retrieve", "kernel", "--library", "sample", "--version", "2.0.0", "--library-id", "/example/sample",
            "--official-url", "https://example.org/docs", "--request-id", "stale-doc")
    approval = call(checkout, capsys, *base)["route"]["preview"]["approval_digest"]
    with_receipt = ("--receipt", "shared", "--budget", "900")
    focus = call(checkout, capsys, "retrieve", "kernel", "--path", "kernel.py", "--limit", "1", *with_receipt)
    item = focus["items"][0]["id"]
    monkeypatch.setenv("CONTEXT7_API_KEY", "fixture-key-value-12345")
    monkeypatch.setattr(docs, "fetch", lambda *_: pytest.fail("Stale receipt attempted to dispatch"))
    started, resume = Event(), Event()
    retrieve = docs.retrieve

    def pause_before_reserve(root, cfg, args, reserve):
        assert args.approved_digest == approval
        started.set()
        assert resume.wait(timeout=15)
        return retrieve(root, cfg, args, reserve)

    monkeypatch.setattr(docs, "retrieve", pause_before_reserve)
    args = parser().parse_args(["--root", str(checkout), "context", *base, "--approved-digest", approval, *with_receipt])
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(run, args)
        try:
            assert started.wait(timeout=15)
            assert call(checkout, capsys, "expand", "shared", item)["lines"]
        finally:
            resume.set()
        with pytest.raises(Error, match="Receipt changed"):
            pending.result(timeout=15)
    with Store(checkout).transaction(write=False) as conn:
        assert get(conn, "context7-request", "stale-doc") is None
        tracked = get(conn, selection.RECEIPT, "shared")
    assert tracked["requests"] == 0 and tracked["operations"] == 2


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
    paths = adapter_files(cfg["project"] | {"providers": ["codex", "claude"], "skills": ["context-optimization"]})
    targets = [paths[f"{folder}/skills/aek-context-optimization/SKILL.md"] for folder in (".agents", ".claude")]
    assert targets[0] == targets[1] and "context expand" in targets[0]
