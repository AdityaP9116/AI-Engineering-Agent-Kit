"""Synthetic CLI checks for the opt-in parent reviewer gate."""

import json
import os
import platform
import subprocess
import sys
from pathlib import Path

import pytest

from aek import environment_registry, installation
from aek.core import now


@pytest.fixture
def cli_checkout(tmp_path):
    root = tmp_path / "synthetic"
    root.mkdir()

    def git(*args):
        result = subprocess.run(
            ["git", "-C", str(root), "-c", "user.name=AEK Fixture",
             "-c", "user.email=fixture@example.invalid", *args],
            capture_output=True, text=True, check=True,
        )
        return result.stdout.strip()

    git("init", "-q")
    (root / "source.txt").write_bytes(b"synthetic source\n")
    git("add", "--", "source.txt")
    git("commit", "-qm", "Frozen synthetic source")
    installation.init(root, key="parallel-fixture", mode="deep-research")
    repo = environment_registry.repository(root, "parallel-fixture")

    def cli(*args, data=None, error=None):
        if data is not None:
            args = (*args, "--data", "-")
        result = subprocess.run(
            [sys.executable, "-m", "aek", "--root", str(root), *args],
            text=True, capture_output=True, input=json.dumps(data) if data is not None else None,
            env=os.environ | {"PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
            check=False,
        )
        if error:
            assert result.returncode == 2 and error in result.stderr, result
            return None
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    cli("environments", "register", "local", "--observed", data={
        "schema": 1, "id": "local", "execution_host": "local",
        "os": platform.system().lower(), "kind": environment_registry.active_kind(),
        "os_version": "Fixture", "architecture": "x86_64", "resource_group": "test",
        "provenance": "local-probe", "verified_at": now(), "repository": repo,
        "tools": {name: {"state": "callable", "path": f"/fixture/{name}", "version": "1.0", "reason": None}
                  for name in ("git", "codex")},
        "integrations": {}, "cpu_count": 8, "memory_total_mib": 4096,
        "memory_available_mib": 4096, "credentials": {"notion_rest": False}, "gpus": [],
    })
    return cli, git


def diagnose(cli, task, revision="initial"):
    cli("workflow", "step", task, "diagnose", data={
        "observation": "Fixture", "hypothesis": f"Source review {revision}",
        "experiment": f"Read source {revision}", "result": "The source is synthetic",
        "evidence": f"Frozen source {revision}",
    })


def start(cli, task, names=None, error=None):
    cli("workflow", "start", task, "--objective", "Inspect a synthetic source", "--criterion", "checked")
    cli("workflow", "step", task, "understand", data={"scope": "One local source"})
    diagnose(cli, task)
    plan = {"steps": ["Inspect the frozen source"]}
    if names is not None:
        plan["required_review_assignments"] = names
    cli("workflow", "step", task, "plan", data=plan, error=error)


def ready(cli, task):
    cli("workflow", "step", task, "execute", data={"summary": "Inspected the source"})
    return cli("workflow", "step", task, "verify", data={
        "results": {"checked": {"passed": True, "evidence": "Read the fixture"}},
    })


def supply(cli, task, name, head, *, retry=False):
    request = {
        "task_id": task, "primary": "fixture-primary", "provider": "codex",
        "target": "local", "objective": "Inspect the frozen synthetic source", "base": head,
        "scope": [], "requirements": {"write": False, "tools": ["git"]},
        "sources": ["git:source.txt"], "context_budget": 1800,
        "acceptance": ["found text"], "verification": ["Read source"],
        "deliverables": ["Text report"], "review": ["Check named source"],
    }
    receipt = name
    if retry:
        row = cli("delegate", "status", name)
        receipt = f"{name}-retry-{row['review_retry']['generation']}"
    else:
        approval = cli("delegate", "plan", name, data=request)["digest"]
        cli("delegate", "plan", name, "--approve", approval, data=request)
    selected = cli("context", "retrieve", "synthetic", "--intent", "source", "--backend", "native",
                   "--path", "source.txt", "--workflow", task, "--receipt", receipt, "--review-evidence",
                   "--budget", "1800", *("--review-retry", name) if retry else ())
    payload = {"receipt": receipt, "budget": 1400, "items": selected["items"]}
    draft = cli("delegate", "review-packet", name, data=payload)
    cli("delegate", "review-packet", name, "--approve", draft["digest"], "--supplied", "Fixture delivery",
        data=payload)
    cli("delegate", "step", name, "confirm", data={"evidence": "Fixture acknowledgement"})
    return draft


def return_packet(cli, name, head, draft, *, passed=True, error=None):
    cli("delegate", "step", name, "return", data={
        "commit": head, "behavior": "Examined the committed fixture", "tests": ["Read fixture"],
        "packet": draft["packet"], "criteria": {"found text": {"passed": passed, "evidence": "Source inspection"}},
    }, error=error)


def finish(cli, name, head, draft, *, passed=True):
    return_packet(cli, name, head, draft, passed=passed)
    cli("delegate", "step", name, "verify", data={
        "reviewer": "Fixture verifier", "evidence": "Checked source", "packet_digest": draft["digest"],
    }, error=None if passed else "Resolve failed acceptance criteria")


def review(cli, task="parent", packets=None, *, error=None, **extra):
    evidence = {
        "disposition": "accepted", "reviewer": "Fixture verifier", "evidence": "Checked source", **extra,
    }
    if packets is not None:
        evidence["review_packets"] = packets
    return cli("workflow", "step", task, "review", data=evidence, error=error)


def close(cli, *, error=None):
    return cli("workflow", "step", "parent", "record",
               data={"handoff": "parent-end", "summary": "Ready to hand off"}, error=error)


def test_parallel_parent_reverse_returns_and_recheck_at_close(cli_checkout):
    cli, git = cli_checkout
    head = git("rev-parse", "HEAD")
    start(cli, "parent", ["first", "second"])
    one, two = [supply(cli, "parent", name, head) for name in ("first", "second")]
    ready(cli, "parent")
    review(cli, error="Supply review_packets")
    review(cli, packets={"first": one["digest"]}, error="Missing required review packets: second")
    review(cli, packets={"first": one["digest"], "second": two["digest"], "extra": "unused"},
           error="match exactly")
    review(cli, review_assignment="first", packet_digest=one["digest"], error="Use review_packets")
    finish(cli, "second", head, two)
    packets = {"second": two["digest"], "first": one["digest"]}
    review(cli, packets=packets, error="first is not verified (execution-confirmed)")
    finish(cli, "first", head, one)
    review(cli, packets={"first": two["digest"], "second": one["digest"]}, error="supplied digest")
    accepted = review(cli, packets=packets)
    assert accepted["stage"] == "RECORD"
    assert accepted["history"][-1]["evidence"]["review_packets"] == [
        {"assignment": "first", "packet_digest": one["digest"]},
        {"assignment": "second", "packet_digest": two["digest"]},
    ]
    cli("handoff", "create", "parent-end", data={
        "task_id": "parent", "objective": "Record review", "next_action": "None",
    })
    git("commit", "--allow-empty", "-qm", "Stale approved revision")
    close(cli, error="approved checkout and source revision")
    assert cli("workflow", "show", "parent")["stage"] == "RECORD"
    git("checkout", "--detach", head)
    assert close(cli)["stage"] == "COMPLETE"


def test_parallel_parent_blocks_cancelled_failed_and_wrong_task(cli_checkout):
    cli, git = cli_checkout
    head = git("rev-parse", "HEAD")
    start(cli, "parent", ["first", "second"])
    start(cli, "other")
    one = supply(cli, "parent", "first", head)
    two = supply(cli, "other", "second", head)
    finish(cli, "first", head, one, passed=False)
    finish(cli, "second", head, two)
    ready(cli, "parent")
    packets = {"first": one["digest"], "second": two["digest"]}
    review(cli, packets=packets, error="first is not verified (results-returned)")
    retry(cli, "first")
    one = supply(cli, "parent", "first", head, retry=True)
    finish(cli, "first", head, one)
    review(cli, packets=packets | {"first": one["digest"]}, error="second does not belong to this workflow")
    cli("workflow", "step", "parent", "rediagnose", data={"reason": "Replace the invalid reviewer set"})
    diagnose(cli, "parent", revision="replacement")
    new_plan = {"steps": ["Run required replacement reviews"], "revision_reason": "Invalid reviewer set"}
    cli("workflow", "step", "parent", "plan", data=new_plan, error="must name 2–16")
    cli("workflow", "step", "parent", "plan", data=new_plan | {"required_review_assignments": ["third", "fourth"]})
    third = supply(cli, "parent", "third", head)
    cli("delegate", "step", "third", "cancel", data={"reason": "Synthetic cancellation"})
    ready(cli, "parent")
    review(cli, packets={"third": third["digest"], "fourth": "none"}, error="third is not verified (cancelled)")
    assert cli("workflow", "show", "parent")["stage"] == "REVIEW"


def test_review_plan_validation_and_legacy_unaffected(cli_checkout):
    cli, _ = cli_checkout
    start(cli, "invalid", ["same", "same"], error="distinct required review assignments")
    start(cli, "parent")
    ready(cli, "parent")
    review(cli, packets={"extra": "unused"}, error="require an accepted review with required assignments")
    assert review(cli)["stage"] == "RECORD"


def test_parallel_parent_rejects_stale_attempt_even_if_git_and_plan_payload_match(cli_checkout):
    cli, git = cli_checkout
    head = git("rev-parse", "HEAD")
    names = ["first", "second"]
    start(cli, "parent", names)
    one, two = [supply(cli, "parent", name, head) for name in names]
    finish(cli, "first", head, one)
    finish(cli, "second", head, two, passed=False)
    request = {"reason": "Recover only the second reviewer"}
    preview = cli("delegate", "retry-review", "second", data=request)
    cli("workflow", "step", "parent", "rediagnose", data={"reason": "Restart the review attempt"})
    diagnose(cli, "parent", revision="retry")
    cli("workflow", "step", "parent", "plan", data={
        "steps": ["Inspect the frozen source"], "required_review_assignments": names,
    })
    ready(cli, "parent")
    cli("delegate", "retry-review", "second", "--approve", preview["digest"], data=request,
        error="current plan, base and inputs")
    review(cli, packets={"first": one["digest"], "second": "unused"}, error="review attempt")
    assert cli("workflow", "show", "parent")["stage"] == "REVIEW"


def retry(cli, name):
    request = {"reason": "Recover just this reviewer"}
    preview = cli("delegate", "retry-review", name, data=request)
    assert preview["state"] == "review-retry-preview"
    cli("delegate", "retry-review", name, "--approve", "invalid", data=request, error="current preview digest")
    result = cli("delegate", "retry-review", name, "--approve", preview["digest"], data=request)
    assert result["state"] == "approved"
    cli("delegate", "retry-review", name, "--approve", preview["digest"], data=request,
        error="Retry only a failed or cancelled")
    return result


@pytest.mark.parametrize("terminal", ["failed", "cancelled"])
def test_partial_review_recovers_only_one_worker_after_process_restart(cli_checkout, terminal):
    # Every command starts a fresh CLI process and reopens the same SQLite store.
    cli, git = cli_checkout
    head = git("rev-parse", "HEAD")
    start(cli, "parent", ["first", "second"])
    one, two = [supply(cli, "parent", name, head) for name in ("first", "second")]
    finish(cli, "first", head, one)
    sibling = cli("delegate", "status", "first")
    ready(cli, "parent")
    if terminal == "failed":
        finish(cli, "second", head, two, passed=False)
        cli("delegate", "step", "second", "revise", data={"evidence": "Do not reuse prior packet"},
            error="retry-review")
    else:
        cli("delegate", "step", "second", "cancel", data={"reason": "Synthetic cancellation"})
    packets = {"first": one["digest"], "second": two["digest"]}
    review(cli, packets=packets, error="second is not verified")
    close(cli, error="Event record cannot run in REVIEW")
    cli("delegate", "retry-review", "first", data={"reason": "Verified sibling"},
        error="Retry only a failed or cancelled")
    assert retry(cli, "second")["review_retry"]["generation"] == 2
    assert cli("delegate", "status", "first") == sibling
    cli("delegate", "handoff", "second", error="fresh reviewer packet")
    prior_packet = two["packet"]
    same_inputs = {name: prior_packet[name] for name in ("receipt", "budget", "items")}
    rotated = cli("delegate", "review-packet", "second", data=same_inputs)
    assert rotated["digest"] != two["digest"]  # Even when receipt and all items are identical.
    assert rotated["packet"]["binding"] == prior_packet["binding"] | {"review_generation": 2}
    cli("delegate", "review-packet", "second", "--approve", two["digest"], "--supplied", "Old delivery",
        data=same_inputs, error="current reviewer packet digest")
    cli("context", "retrieve", "synthetic", "--intent", "source", "--backend", "native",
        "--path", "outside.txt", "--workflow", "parent", "--receipt", "not-approved", "--review-evidence",
        "--review-retry", "second", error="approved source path")
    newer = supply(cli, "parent", "second", head, retry=True)
    assert cli("context", "show", "handoff", "second")["id"] == "second"
    assert newer["digest"] != two["digest"] and newer["packet"]["binding"]["review_generation"] == 2
    return_packet(cli, "second", head, two, error="differs from the supplied digest")
    assert cli("delegate", "status", "second")["state"] == "execution-confirmed"
    finish(cli, "second", head, newer)
    return_packet(cli, "second", head, newer, error="Cannot return an assignment in state verified")
    assert cli("delegate", "status", "first") == sibling
    review(cli, packets=packets, error="differs from the supplied digest")
    review(cli, packets={"second": newer["digest"]}, error="Missing required review packets: first")
    assert review(cli, packets=packets | {"second": newer["digest"]})["stage"] == "RECORD"
    cli("handoff", "create", "parent-end", data={
        "task_id": "parent", "objective": "Record review", "next_action": "None",
    })
    assert close(cli)["stage"] == "COMPLETE"


def test_retry_preview_rejects_changed_base_before_approval(cli_checkout):
    cli, git = cli_checkout
    head = git("rev-parse", "HEAD")
    start(cli, "parent", ["first", "second"])
    one, two = [supply(cli, "parent", name, head) for name in ("first", "second")]
    finish(cli, "first", head, one)
    finish(cli, "second", head, two, passed=False)
    ready(cli, "parent")
    request = {"reason": "Recover second worker"}
    preview = cli("delegate", "retry-review", "second", data=request)
    git("commit", "--allow-empty", "-qm", "Different source base")
    cli("delegate", "retry-review", "second", "--approve", preview["digest"], data=request,
        error="approved checkout and source revision")
    review(cli, packets={"first": one["digest"], "second": two["digest"]},
           error="approved checkout and source revision")
    assert cli("delegate", "status", "second")["state"] == "results-returned"


def test_retry_and_sibling_review_reject_changed_pinned_input(cli_checkout, tmp_path):
    from aek.core import Store, put, required

    cli, git = cli_checkout
    head = git("rev-parse", "HEAD")
    cli("knowledge", "add", "input", data={"kind": "knowledge", "title": "Input", "summary": "Approved"})
    cli("workflow", "start", "parent", "--module", "verification",
        "--objective", "Inspect a synthetic source", "--criterion", "checked",
        data={"contract": {"inputs": ["knowledge:input"]}})
    cli("workflow", "step", "parent", "understand", data={"scope": "One local source"})
    diagnose(cli, "parent")
    cli("workflow", "step", "parent", "plan", data={
        "steps": ["Inspect the frozen source"], "required_review_assignments": ["first", "second"],
    })
    one, two = [supply(cli, "parent", name, head) for name in ("first", "second")]
    finish(cli, "first", head, one)
    finish(cli, "second", head, two, passed=False)
    cli("knowledge", "add", "output", data={"kind": "knowledge", "title": "Output", "summary": "Inspected"})
    cli("workflow", "step", "parent", "submit", data={"summary": "Inspected", "outputs": ["knowledge:output"]})
    cli("workflow", "step", "parent", "verify", data={
        "results": {"checked": {"passed": True, "evidence": "Read the fixture"}},
    })
    request = {"reason": "Recover second worker"}
    preview = cli("delegate", "retry-review", "second", data=request)
    # No public command edits an existing immutable knowledge artifact. Simulate drift in the private fixture.
    with Store(tmp_path / "synthetic").transaction() as conn:
        row = required(conn, "knowledge", "input")
        put(conn, "knowledge", "input", row | {"status": "superseded"}, replace=True)
    cli("delegate", "retry-review", "second", "--approve", preview["digest"], data=request, error="superseded")
    review(cli, packets={"first": one["digest"], "second": two["digest"]}, error="superseded")
    assert cli("delegate", "status", "first")["state"] == "verified"
    assert cli("delegate", "status", "second")["state"] == "results-returned"
