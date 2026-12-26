"""Exercise independent CLI sessions and restore private state in a disposable checkout."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from installation_recovery import snapshot


def walkthrough(base, *, upgrade_to=None):
    root = base / "project"
    root.mkdir()
    env = os.environ.copy()
    for name in ("AEK_NOTION_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CONTEXT7_API_KEY"):
        env.pop(name, None)
    env["AEK_HOME"] = str(base / "home")
    python = sys.executable

    def run(argv, data=None, error=None):
        proc = subprocess.run(argv, input=json.dumps(data) if data is not None else None,
                              capture_output=True, text=True, timeout=45, env=env, check=False)
        if error:
            assert proc.returncode == 2 and error in proc.stderr, proc.stderr
            return
        if proc.returncode:
            raise RuntimeError(f"{argv}: {proc.stderr}")
        return proc.stdout

    def aek(*args, data=None, error=None, checkout=root):
        data_args = ("--data", "-") if data is not None else ()
        raw = run([str(python), "-m", "aek", "--root", str(checkout), *args, *data_args], data, error)
        return json.loads(raw) if raw else None

    def git(*args, checkout=root):
        return run(["git", "-C", str(checkout), *args]).strip()

    git("init", "-q")
    code = root / "kernel.py"
    code.write_bytes(b"TILE = 1\n")
    git("add", "kernel.py")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "starter")
    aek("doctor")
    options = ("--id", "continuity-demo", "--profile", "ai-kernels", "--register", "--no-notion-mcp")
    preview = aek("init", *options, "--dry-run")
    assert not (root / ".aek").exists() and preview["project"]["profile"] == "ai-kernels"
    assert aek("init", *options, "--approve-init", preview["digest"])["central_registration"]["applied"]
    initial = aek("projects", "status", "continuity-demo", "--tasks")["work"]
    assert initial["tasks"] == []
    assert all(item["readiness"]["configuration"] == "disabled" for item in initial["integrations"]
               if item["name"] in {"graphify", "serena", "notion-mcp"})
    policy_file = root / "AGENTS.md"
    with policy_file.open("a", encoding="utf-8") as stream:
        stream.write("\nPreserve the fixture owner's explicit review policy.\n")
    git("add", ".")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "AEK adapters")
    revision = git("rev-parse", "HEAD")
    basis = f"git:{revision}#kernel.py"
    criterion = "Tile size meets the reviewed scope"

    def step(task, event, **data):
        return aek("workflow", "step", task, event, data=data)

    def start(task, module, **contract):
        aek("workflow", "start", task, "--module", module, "--objective", "Review tile sizing",
            "--criterion", criterion, data={"contract": contract})
        step(task, "understand", scope="Synthetic tile size only")
        step(task, "diagnose", observation="Review dimension", hypothesis="A larger tile fits",
             experiment="Read committed module", result="Reference located", evidence=basis)

    def prepare(task):
        step(task, "plan", steps=["Review the retained artifact", "Verify the fixture's tile size"])
        preview = aek("workflow", "approve", task)
        aek("workflow", "approve", task, "--approve", preview["digest"], "--approved-by", "fixture")

    def note(task, suffix, next_action):
        key = f"{task}-{suffix}"
        aek("handoff", "create", key, data={"task_id": task, "objective": "Review tile sizing",
                                             "next_action": next_action, "sources": [basis]})
        return key

    def finish(task, artifact, event="submit"):
        step(task, event, summary="Recorded fixture evidence", outputs=[artifact])
        step(task, "verify", results={criterion: {"passed": True, "evidence": artifact}})
        step(task, "review", disposition="accepted", reviewer="Fixture reviewer", evidence=artifact)
        handoff = note(task, "reviewed", "Inspect the retained evidence")
        assert step(task, "record", handoff=handoff, summary="Accepted")["stage"] == "COMPLETE"

    def output(key, summary):
        aek("knowledge", "add", key, data={"kind": "knowledge", "title": "Tile fixture", "summary": summary,
                                             "sources": [basis]})
        return f"knowledge:{key}"

    # Each command has its own process. Only durable keys cross session boundaries.
    aek("research", "new-phase", "tiles", data={
        "objective": "Understand tile sizing", "questions": ["Does the fixture use a single tile?"],
        "assumptions": ["The fixture contains one scalar dimension"],
    })
    aek("research", "add", "tiles", "source", "starter", data={
        "title": "Pinned starter", "reference": basis, "method": "Inspect tracked source", "limitations": "Fixture only",
    })
    aek("research", "advance", "tiles", data={"next_action": "Analyze the pinned starter"})
    aek("research", "add", "tiles", "hypothesis", "larger", data={
        "claim": "A larger tile could reduce scheduling overhead", "prediction": "Fewer launches",
        "falsifier": "No measurable change",
    })
    aek("research", "add", "tiles", "finding", "initial", data={
        "claim": "The committed fixture sets tile size to one", "basis": "inference", "confidence": "high",
        "limitations": "Runtime effects remain open", "evidence": ["starter"],
    })
    aek("research", "advance", "tiles", data={"next_action": "Review experiment scope"})
    aek("research", "advance", "tiles", data={"next_action": "Synthesize", "experiment_disposition": "No runtime claimed"})
    aek("research", "advance", "tiles", data={
        "next_action": "Plan the bounded change", "synthesis": "The initializer is the applicable anchor",
        "limitations": "Performance is unresolved", "confidence": "high", "evidence": ["initial"],
    })
    start("research", "research")
    prepare("research")
    finish("research", "phase:tiles")

    decision = {"kind": "decision", "title": "Keep one control variable", "summary": "Change the tile initializer only",
                "status": "validated", "alternatives": "Change the fixture interface",
                "reversal_conditions": "Size no longer configurable", "approved_by": "Fixture reviewer",
                "sources": ["aek:research/tiles/initial"]}
    aek("knowledge", "add", "tile-decision", data=decision)
    start("design", "architecture", inputs=["phase:tiles"], dependencies=["research"])
    prepare("design")
    finish("design", "knowledge:tile-decision")
    start("plan", "planning", inputs=["phase:tiles", "workflow:design"], dependencies=["research", "design"],
          planned_files=["kernel.py"])
    report = aek("workflow", "artifact", "phase:tiles", "--task", "plan")
    assert report["state"] == "current" and report["cited_evidence"][0]["evidence"] == ["starter"]
    assert aek("research", "show", "tiles", "--item", "starter")["reference"] == basis
    assert aek("research", "show", "tiles", "--item", "larger")["kind"] == "hypothesis"
    prepare("plan")
    finish("plan", output("plan-evidence", "The plan changes one initializer and retains uncertainty"))

    start("build", "implementation", inputs=["workflow:plan", "workflow:design"], dependencies=["plan"],
          files=["kernel.py"])
    prepare("build")
    assert aek("workflow", "context", "build", "--resume")["approval"]["task"] == "plan"
    policy = {"enabled": True, "capture": True, "categories": ["implementation", "verification", "handoff"]}
    approval = aek("memory", "policy", data=policy)
    aek("memory", "policy", "--approve", approval["digest"], data=policy)
    aek("memory", "start", "build-memory", data={"provider": "codex", "objective": "Tile fixture", "task": "build"})
    preflight = note("build", "paused", "Apply the approved initializer change")
    assert aek("workflow", "context", "build", "--resume")["handoff"]["id"] == preflight
    code.write_bytes(b"TILE = 2\n")
    assert aek("workflow", "context", "build", "--resume")["repository"]["since_handoff"] == "changed"
    finish("build", output("build-evidence", "Changed only the initializer"), "execute")

    state = aek("workflow", "context", "build", "--resume")
    assert state["handoff"]["id"] == "build-reviewed"
    assert state["verification"]["state"] == "passed"
    start("verify", "verification", inputs=["workflow:build"], dependencies=["build"])
    evidence = aek("workflow", "artifact", "workflow:build", "--task", "verify")
    assert evidence["record"]["completed"][0]["code"]["paths"] == ["kernel.py"]
    assert evidence["record"]["verification"]["implementation"]["state"] == "passed"
    prepare("verify")
    assert code.read_bytes() == b"TILE = 2\n"
    ref = output("verify-evidence", "Read bytes and confirmed the expected initializer")
    step("verify", "submit", summary="Attempt to verify a provisional criterion", outputs=[ref])
    step("verify", "verify", results={criterion: {"passed": False, "evidence": "Initial verification receipt missing"}})
    assert aek("workflow", "context", "verify", "--resume")["verification"]["state"] == "failed"
    step("verify", "diagnose", observation="Receipt missing", hypothesis="Capture exact fixture bytes",
         experiment="Read the changed file directly", result="Initializer matched", evidence=basis)
    step("verify", "plan", steps=["Review the direct file check"],
         revision_reason="The new diagnostic provides the missing receipt")
    finish("verify", ref)
    start("deliver", "delivery", inputs=["workflow:verify"], dependencies=["verify"])
    verified = aek("workflow", "artifact", "workflow:verify", "--task", "deliver")
    assert verified["record"]["verification"]["verification"]["state"] == "passed"
    prepare("deliver")
    finish("deliver", output("delivery-evidence", "Delivered the reviewed tile fixture"))
    project = aek("projects", "status", "continuity-demo", "--tasks")["work"]
    assert len(project["tasks"]) == 6 and all(item["stage"] == "COMPLETE" for item in project["tasks"])
    assert len(aek("workflow", "show", "verify")["history"]) > 7
    assert aek("notion", "sync", "phase", "tiles", "--dry-run")
    aek("notion", "sync", "phase", "tiles", error="require --approve-write")

    # All CLI writers have exited. Keep the original and the complete saved copy.
    local = root / ".aek/local"
    saved = base / "backup"
    shutil.copytree(local, saved)
    project_file = root / ".aek/project.toml"
    config = project_file.read_bytes()
    shutil.copytree(root / ".aek", base / "framework-generation", ignore=shutil.ignore_patterns("local"))
    local.rename(base / "parked-private-state")
    shutil.copytree(saved, local)
    assert aek("validate")
    assert aek("workflow", "context", "build", "--resume") == state
    assert aek("workflow", "artifact", "phase:tiles", "--task", "plan") == report
    memory = aek("memory", "search", "--task", "build")
    assert len(memory["results"]) >= 2
    other = base / "unrelated"
    other.mkdir()
    (other / "source.py").write_bytes(b"fallback_marker = 1\n")
    git("init", "-q", checkout=other)
    git("add", "source.py", checkout=other)
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "start", checkout=other)
    flags = ("--id", "unrelated", "--profile", "general", "--register", "--no-notion-mcp")
    other_preview = aek("init", *flags, "--dry-run", checkout=other)
    aek("init", *flags, "--approve-init", other_preview["digest"], checkout=other)
    assert {item["project_id"] for item in aek("projects", "list")} == {"continuity-demo", "unrelated"}
    aek("workflow", "context", "build", "--resume", checkout=other, error="Unknown workflow")
    catalog = aek("profile", "list")["templates"]
    for profile in ("ml-research", "robotics"):
        template = base / profile
        template.mkdir()
        flags = ("--profile", profile, "--no-notion-mcp")
        preview = aek("init", *flags, "--dry-run", checkout=template)
        assert preview["project"]["profile"] == profile and catalog[profile]["recipes"]
        aek("init", *flags, "--approve-init", preview["digest"], checkout=template)
        assert aek("validate", checkout=template)["valid"]
    with (other / ".aek/project.toml").open("a", encoding="utf-8") as stream:
        stream.write("\n[intelligence]\ngraphify = true\nserena = true\n")
    aek("workflow", "start", "options", "--module", "architecture", "--objective", "Review fixture architecture",
        "--criterion", "Scope reviewed", data={"contract": {"capability": "full"}}, checkout=other)
    full = aek("workflow", "context", "options", checkout=other)
    assert {item["name"] for item in full["integrations"]} == {"graphify", "serena", "openspec"}
    aek("workflow", "start", "custom", "--module", "architecture", "--objective", "Review fixture architecture",
        "--criterion", "Scope reviewed", data={"contract": {"capability": "custom", "integrations": ["graphify"]}},
        checkout=other)
    custom = aek("workflow", "context", "custom", checkout=other)
    assert [item["name"] for item in custom["integrations"]] == ["graphify"]
    assert custom["integrations"][0]["qualification"] == "not-qualified" and "native" in custom["source_fallback"]
    assert aek("intelligence", "query", "fallback_marker", "--backend", "native", checkout=other)["records"]
    project_file.write_bytes(config.replace(b'"continuity-demo"', b'"different-project"'))
    aek("workflow", "context", "build", "--resume", error="belonging to this project")
    project_file.write_bytes(config)
    upgrade = None
    if upgrade_to:
        old_version = run([str(python), "-m", "aek", "--version"]).strip().split()[-1]
        assert old_version == "1.0.0rc1"
        records = snapshot(root)
        policy = policy_file.read_bytes()
        registration = aek("projects", "status", "continuity-demo")["recorded"]
        tools = base / "upgrade-tools"
        env.update(UV_TOOL_DIR=str(tools), UV_TOOL_BIN_DIR=str(base / "upgrade-bin"), UV_PYTHON_DOWNLOADS="never")
        run(["uv", "tool", "install", "--offline", "--python", str(python), str(upgrade_to)])
        python = tools / "ai-engineering-agent-kit" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        new_version = run([str(python), "-m", "aek", "--version"]).strip().split()[-1]
        assert new_version == "1.0.0"
        assert aek("upgrade", "--dry-run")["changes"] == {}
        assert aek("validate")["valid"]
        assert snapshot(root) == records and policy_file.read_bytes() == policy and project_file.read_bytes() == config
        assert aek("projects", "status", "continuity-demo")["recorded"] == registration
        assert aek("workflow", "context", "build", "--resume") == state
        assert aek("workflow", "artifact", "phase:tiles", "--task", "plan") == report
        assert aek("memory", "search", "--task", "build") == memory
        upgrade = {"from": old_version, "to": new_version, "managed_changes": 0, "retained_records": len(records)}
    return {"tasks": ["research", "design", "plan", "build", "verify", "deliver"], "templates": sorted(catalog),
            "configured_capabilities": ["core", "full", "custom"], "failed_verification_recovered": True,
            "restore": "same checkout, original retained", "memory_observations": len(memory["results"]),
            "negative": ["changed Git state", "missing remote write approval", "project isolation", "identity mismatch"],
            "python": sys.version.split()[0], "upgrade": upgrade}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upgrade-to", type=Path, help="Exercise an executable-only RC to final wheel upgrade")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="aek-continuity-") as tmp:
        upgrade_to = args.upgrade_to.resolve(strict=True) if args.upgrade_to else None
        print(json.dumps(walkthrough(Path(tmp).resolve(), upgrade_to=upgrade_to), sort_keys=True))
