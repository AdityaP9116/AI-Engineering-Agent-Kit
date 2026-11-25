"""Exercise independent CLI sessions and restore private state in a disposable checkout."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def walkthrough(base):
    root = base / "project"
    root.mkdir()
    env = os.environ.copy()
    for name in ("AEK_NOTION_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CONTEXT7_API_KEY"):
        env.pop(name, None)
    env["AEK_HOME"] = str(base / "home")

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
        raw = run([sys.executable, "-m", "aek", "--root", str(checkout), *args, *data_args], data, error)
        return json.loads(raw) if raw else None

    def git(*args):
        return run(["git", "-C", str(root), *args]).strip()

    git("init", "-q")
    aek("init", "--id", "continuity-demo", "--no-central", "--no-notion-mcp")
    code = root / "kernel.py"
    code.write_bytes(b"TILE = 1\n")
    git("add", ".")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "starter")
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
    finish("verify", output("verify-evidence", "Read bytes and confirmed the expected initializer"))
    start("deliver", "delivery", inputs=["workflow:verify"], dependencies=["verify"])
    verified = aek("workflow", "artifact", "workflow:verify", "--task", "deliver")
    assert verified["record"]["verification"]["verification"]["state"] == "passed"
    prepare("deliver")
    finish("deliver", output("delivery-evidence", "Delivered the reviewed tile fixture"))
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
    aek("init", "--id", "unrelated", "--no-central", "--no-notion-mcp", checkout=other)
    aek("workflow", "context", "build", "--resume", checkout=other, error="Unknown workflow")
    project_file.write_bytes(config.replace(b'"continuity-demo"', b'"different-project"'))
    aek("workflow", "context", "build", "--resume", error="belonging to this project")
    project_file.write_bytes(config)
    return {"tasks": ["research", "design", "plan", "build", "verify", "deliver"],
            "restore": "same checkout, original retained", "memory_observations": len(memory["results"]),
            "negative": ["changed Git state", "missing remote write approval", "project isolation", "identity mismatch"],
            "python": sys.version.split()[0]}


if __name__ == "__main__":
    with TemporaryDirectory(prefix="aek-continuity-") as tmp:
        print(json.dumps(walkthrough(Path(tmp).resolve()), sort_keys=True))
