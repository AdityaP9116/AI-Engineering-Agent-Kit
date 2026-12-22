"""Software execution policy exercised through the local CLI, without a native host."""

import json
import platform
import subprocess
from io import BytesIO, TextIOWrapper

import pytest

from aek import cli
from aek import environment_registry as env
from aek.core import now


@pytest.fixture
def checkout(tmp_path, capsys, monkeypatch):
    root = tmp_path.resolve()

    def aek(*args, data=None, error=None):
        payload = []
        if data is not None:
            contents = json.dumps(data).encode()
            monkeypatch.setattr("sys.stdin", TextIOWrapper(BytesIO(contents)))
            payload = ["--data", "-"]
        code = cli.main(["--root", str(root), *args, *payload])
        out = capsys.readouterr()
        if error:
            assert code == 2 and error in out.err, out
            return None
        assert code == 0, out
        return json.loads(out.out)

    def git(*args):
        subprocess.run(
            ["git", "-C", str(root), "-c", "user.name=Fixture",
             "-c", "user.email=fixture@example.invalid", *args],
            capture_output=True, check=True, timeout=20,
        )

    git("init", "-q")
    aek("init", "--no-central", "--id", "development-fixture", "--provider", "codex", "--provider", "claude",
        "--no-notion-mcp")
    (root / "code.py").write_bytes(b"value = 1\n")
    spec = root.joinpath("openspec/changes/sample")
    spec.joinpath("specs/fixture").mkdir(parents=True)
    for path in ("proposal.md", "design.md", "tasks.md", "specs/fixture/spec.md"):
        spec.joinpath(path).write_bytes(b"Approved synthetic shape\n")
    git("add", ".")
    git("commit", "-qm", "Approved fixture")
    aek("openspec", "approve", "sample", "--approved-by", "fixture")
    return aek, root


def open_plan(aek, task="implement", selector=("--module", "implementation")):
    return aek("workflow", "start", task, *selector, "--change", "sample",
               "--objective", "Update fixture", "--criterion", "value correct",
               data={"contract": {"files": ["code.py"]}})


def requirements(aek, task="implement", *, reopen=False):
    if not reopen:
        aek("workflow", "step", task, "understand", data={"scope": "One reviewed fixture"})
    aek("workflow", "step", task, "diagnose", data={
        "observation": "Baseline was one", "hypothesis": "Use the approved small change",
        "experiment": "Read pinned baseline", "result": "Confirmed source", "evidence": "git:code.py",
    })


def plan(aek, discipline=None, *, task="implement", error=None):
    data = {"steps": ["Follow reviewed scope"]}
    if discipline is not None:
        data["execution_discipline"] = discipline
    return aek("workflow", "step", task, "plan", data=data, error=error)


def output(aek, root):
    (root / "code.py").write_bytes(b"value = 2\n")
    aek("knowledge", "add", "evidence", data={"kind": "knowledge", "title": "Result", "summary": "Fixture"})
    return {"summary": "Implemented approved fixture", "outputs": ["knowledge:evidence"]}


def observe(aek, root, *, state="configured"):
    observation = {
        "schema": 1, "id": "test-host", "execution_host": "test-host",
        "os": platform.system().lower(), "kind": env.active_kind(), "os_version": "Synthetic",
        "architecture": "x86_64", "resource_group": "local-fixture",
        "provenance": "local-probe", "verified_at": now(),
        "repository": env.repository(root, "development-fixture"),
        "tools": {}, "integrations": {"superpowers": state}, "cpu_count": 4,
        "memory_total_mib": 4096, "memory_available_mib": 2048, "credentials": {}, "gpus": [],
    }
    aek("environments", "register", "test-host", "--observed", data=observation)


def register(aek):
    aek("skills", "register", "superpowers", data={
        "name": "superpowers", "source_type": "plugin", "description": "Engineering",
        "upstream": "https://github.com/obra/superpowers", "providers": ["codex", "claude"],
    })


def note(aek, provider="codex", evidence="Synthetic native skill listing", state="discoverable"):
    return aek("skills", "verify", "superpowers", data={
        "provider": provider, "environment": "test-host", "state": state, "evidence": evidence,
        "revision": "fixture-revision",
    })


def test_offline_implementation_is_explicit_and_keeps_openspec_approval(checkout):
    aek, root = checkout
    open_plan(aek)
    requirements(aek)
    catalog = aek("workflow", "catalog")["modules"]["implementation"]
    assert "superpowers" not in catalog["optional_integrations"]
    assert catalog["execution_discipline"]["fallback"] == "degraded-offline"
    status = aek("workflow", "context", "implement")["software_execution_discipline"]
    assert status["required_for_task"] and status["default"] == "degraded-offline"
    plan(aek, error="explicit execution_discipline")
    plan(aek, {"lane": "native-superpowers"}, error="requires current provider-specific discovery")
    plan(aek, {"lane": "degraded-offline"}, error="degraded-offline reason")
    context = plan(aek, {"lane": "degraded-offline", "reason": "No native model is running"})
    assert context["plan"]["change"] == "sample"
    assert context["plan"]["execution_discipline"]["lane"] == "degraded-offline"
    evidence = output(aek, root)
    aek("workflow", "step", "implement", "execute", data=evidence, error="execution discipline evidence")
    task = aek("workflow", "step", "implement", "execute", data=evidence | {
        "discipline_evidence": "Synthetic failing baseline and targeted check",
    })
    assert task["stage"] == "VERIFY"
    assert task["contract"]["submission"]["execution_discipline"] == {
        "lane": "degraded-offline", "evidence": "Synthetic failing baseline and targeted check",
        "provenance": "operator-attested", "independent_verification": "not-performed",
    }


def test_native_discovery_is_provider_and_environment_specific_not_use_proof(checkout):
    aek, root = checkout
    observe(aek, root)
    register(aek)
    status = aek("integrations", "--project", "--environment", "test-host")["software_execution_discipline"]
    assert status["default"] == "degraded-offline"
    assert all(row["reason"] == "provider-specific-discovery-not-recorded" for row in status["hosts"])
    observed = note(aek)
    status = aek("integrations", "--project", "--environment", "test-host")["software_execution_discipline"]
    assert {row["provider"]: row["lane"] for row in status["hosts"]} == {
        "codex": "native-superpowers", "claude": "degraded-offline",
    }
    assert status["independent_verification"] == "not-performed"
    open_plan(aek)
    requirements(aek)
    native = {"lane": "native-superpowers", "provider": "codex", "environment": "test-host"}
    plan(aek, native | {"provider": "claude"}, error="current provider-specific discovery")
    plan(aek, native | {"environment": "different-host"}, error="current checkout")
    plan(aek, {"lane": "degraded-offline", "reason": "Bypass"}, error="use the native lane")
    plan(aek, native | {"lane": "degraded-offline", "reason": "Bypass"}, error="use the native lane")
    selected = plan(aek, native)["plan"]["execution_discipline"]
    assert selected["observation"] == observed["id"]
    evidence = output(aek, root) | {"discipline_evidence": "Synthetic operator trace reference"}
    task = aek("workflow", "step", "implement", "execute", data=evidence)
    discipline = task["contract"]["submission"]["execution_discipline"]
    assert discipline["lane"] == "native-superpowers"
    assert discipline["provenance"] == "operator-attested"
    assert discipline["independent_verification"] == "not-performed"


def test_newer_blocked_observation_invalidates_native_plan(checkout):
    aek, root = checkout
    observe(aek, root)
    register(aek)
    note(aek)
    open_plan(aek)
    requirements(aek)
    plan(aek, {"lane": "native-superpowers", "provider": "codex", "environment": "test-host"})
    note(aek, evidence="Synthetic restriction", state="blocked")
    aek("workflow", "step", "implement", "execute",
        data=output(aek, root) | {"discipline_evidence": "Old synthetic trace"}, error="current provider-specific")


def test_generated_instructions_route_both_hosts_and_composed_plan_metadata(checkout):
    aek, root = checkout
    instructions = (root / "AGENTS.md").read_text()
    assert "degraded-offline" in instructions and "OpenSpec owns approved scope" in instructions
    assert "@AGENTS.md" in (root / "CLAUDE.md").read_text()
    codex, claude = [(root / host / "skills/aek-engineering-workflow/SKILL.md").read_text()
                     for host in (".agents", ".claude")]
    assert codex == claude and "discipline_evidence" in codex
    task = open_plan(aek, "composed", ("--recipe", "feature-development"))
    assert task["contract"]["execution_discipline_policy"] == "superpowers-native-or-degraded-v1"
    assert task["contract"]["modules"][0:2] == ["planning", "implementation"]
    requirements(aek, "composed")
    assert plan(aek, task="composed")["stage"] == "EXECUTE"


def test_combined_lane_and_parallel_review_gates_remain_independent(checkout):
    aek, root = checkout
    open_plan(aek)
    requirements(aek)
    fields = {"steps": ["Follow reviewed scope"], "required_review_assignments": ["first", "second"]}
    aek("workflow", "step", "implement", "plan", data=fields, error="explicit execution_discipline")
    task = aek("workflow", "step", "implement", "plan", data=fields | {
        "execution_discipline": {"lane": "degraded-offline", "reason": "Model-free fixture"},
    })
    assert task["plan"]["required_review_assignments"] == ["first", "second"]
    assert task["plan"]["execution_discipline"]["lane"] == "degraded-offline"
    evidence = output(aek, root)
    aek("workflow", "step", "implement", "execute", data=evidence, error="execution discipline evidence")
    aek("workflow", "step", "implement", "execute", data=evidence | {
        "discipline_evidence": "Observed red-first check and passing regression",
    })
    aek("workflow", "step", "implement", "verify", data={
        "results": {"value correct": {"passed": True, "evidence": "Synthetic targeted check"}},
    })
    aek("workflow", "step", "implement", "review", data={
        "reviewer": "Fixture reviewer", "disposition": "accepted", "evidence": "Checked criteria",
        "review_packets": {"first": "fixture-digest"},
    }, error="Missing required review packets: second")
    assert aek("workflow", "show", "implement")["stage"] == "REVIEW"
