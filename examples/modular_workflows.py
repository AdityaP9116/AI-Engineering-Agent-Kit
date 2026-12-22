"""Model-free product walkthrough using the installed AEK interpreter."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def walkthrough(root):
    env = os.environ | {"AEK_HOME": str(root.parent / "home")}

    def aek(*args, data=None, error=None):
        arguments = [sys.executable, "-m", "aek", "--root", str(root), *args]
        if data is not None:
            arguments += ["--data", "-"]
        result = subprocess.run(
            arguments, input=json.dumps(data) if data is not None else None,
            env=env, capture_output=True, text=True, timeout=45, check=False,
        )
        if error:
            assert result.returncode == 2 and error in result.stderr, result.stderr
            return None
        if result.returncode:
            raise RuntimeError(f"{args}: {result.stderr}")
        return json.loads(result.stdout)

    def git(*args):
        subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=30, check=True)

    root.mkdir()
    git("init", "-q")
    aek("init", "--id", "modules-demo", "--no-central", "--no-notion-mcp")
    (root / "fixture.py").write_bytes(b"value = 1\n")
    git("add", ".")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "start")
    catalog = aek("workflow", "catalog")
    assert len(catalog["modules"]) == 12
    assert all(len(catalog["recipes"][r]) >= 1 for r in ("deep-research", "project-planning",
                                                         "feature-development", "code-review", "complete"))

    aek("research", "new-phase", "reference", data={"objective": "Understand fixture values", "questions": ["Why 1?"]})
    aek("research", "add", "reference", "source", "origin", data={
        "title": "Fixture source", "reference": "git:fixture.py", "method": "Read file", "limitations": "Synthetic",
    })
    aek("research", "advance", "reference", data={"next_action": "Analyze"})
    aek("research", "add", "reference", "hypothesis", "base", data={
        "claim": "Value is fixed", "prediction": "1", "falsifier": "Another value",
    })
    aek("research", "add", "reference", "finding", "seen", data={
        "claim": "Fixture assigns 1", "basis": "inference", "confidence": "high",
        "limitations": "Synthetic inspection", "evidence": ["origin"],
    })
    aek("research", "advance", "reference", data={"next_action": "Review methods"})
    aek("research", "advance", "reference", data={"next_action": "Synthesize", "experiment_disposition": "Inspection only"})
    aek("research", "advance", "reference", data={
        "next_action": "Plan the requested update", "synthesis": "Value is directly defined",
        "limitations": "Synthetic only", "confidence": "high", "evidence": ["seen"],
    })

    def start(key, select, value, **contract):
        return aek("workflow", "start", key, "--objective", "Update fixture value",
                   "--criterion", "evidence reviewed", select, value, data={"contract": contract})

    def step(key, event, data=None, error=None):
        return aek("workflow", "step", key, event, data=data if data is not None else {}, error=error)

    def prepare(key, label):
        step(key, "understand", {"scope": "Fixture work only"})
        step(key, "diagnose", {
            "observation": label, "hypothesis": "Use the requested fixture",
            "experiment": "Review the current fixture", "result": "Evidence available", "evidence": "git:fixture.py",
        })
        plan = {"steps": ["Follow the selected module contract"]}
        if aek("workflow", "context", key)["module"] == "implementation":
            plan["execution_discipline"] = {"lane": "degraded-offline", "reason": "Offline workflow demo"}
        step(key, "plan", plan)

    def output(key):
        aek("knowledge", "add", key, data={
            "kind": "knowledge", "title": "Fixture record", "summary": "Evidence from the fixture",
            "sources": ["git:fixture.py"],
        })
        return f"knowledge:{key}"

    def finish(key, marker, ref, *, event="submit"):
        submission = {"summary": "Fixture reviewed", "outputs": [ref]}
        if event == "execute":
            submission["discipline_evidence"] = "Reviewed pinned baseline and synthetic acceptance fixture"
        step(key, event, submission)
        step(key, "verify", {"results": {"evidence reviewed": {"passed": True, "evidence": ref}}})
        step(key, "review", {"disposition": "accepted", "reviewer": "fixture", "evidence": ref})
        aek("handoff", "create", marker, data={
            "task_id": key, "objective": "Record reviewed fixture", "next_action": "Inspect the retained artifact",
        })
        return step(key, "record", {"handoff": marker, "summary": "Recorded local evidence"})

    start("research-task", "--module", "research", depth="comprehensive")
    prepare("research-task", "Source synthesis")
    step("research-task", "execute", {}, error="Use execute for scoped implementation")
    assert finish("research-task", "r-hand", "phase:reference")["stage"] == "COMPLETE"
    step("research-task", "next", {}, error="cannot run")

    start("plan-task", "--module", "planning", inputs=["phase:reference"], planned_files=["fixture.py"])
    assert aek("workflow", "context", "plan-task")["artifacts"][0]["state"] == "current"
    prepare("plan-task", "Review source")
    assert finish("plan-task", "p-hand", output("plan-output"))["stage"] == "COMPLETE"

    start("build-task", "--module", "implementation", files=["fixture.py"], inputs=["workflow:plan-task"])
    prepare("build-task", "Implement reviewed plan")
    ref = output("build-output")
    (root / "unapproved.py").write_bytes(b"x = 1\n")
    step("build-task", "execute", {"summary": "Unexpected changes", "outputs": [ref]},
         error="exceed the task's approved file scope")
    (root / "unapproved.py").unlink()
    (root / "fixture.py").write_bytes(b"value = 2\n")
    assert finish("build-task", "i-hand", ref, event="execute")["stage"] == "COMPLETE"
    git("add", ".")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "update")

    start("review-task", "--recipe", "code-review", inputs=["workflow:build-task"], resources="maximum")
    prepare("review-task", "Inspect implementation")
    status = aek("workflow", "context", "review-task")
    assert status["module"] == "verification" and status["resource_enforcement"] == "advisory-only"
    step("review-task", "submit", {"summary": "Check evidence", "outputs": [output("review-output")]})
    failure = step("review-task", "verify", {"results": {
        "evidence reviewed": {"passed": False, "evidence": "Reviewer recorded missing proof"},
    }})
    assert failure["stage"] == "DIAGNOSE_OR_RESEARCH"

    for recipe in ("deep-research", "project-planning", "feature-development", "code-review"):
        options = {"files": ["fixture.py"]} if recipe == "feature-development" else {}
        start(recipe, "--recipe", recipe, **options)
        sequence = catalog["recipes"][recipe]
        for i, module in enumerate(sequence):
            prepare(recipe, module)
            event = "submit"
            if module == "implementation":
                (root / "fixture.py").write_bytes(b"value = 4\n")
                event = "execute"
            label = f"{recipe}-{i}"
            ref = "phase:reference" if module == "research" else output(label)
            recipe_result = finish(recipe, f"handoff-{label}", ref, event=event)
            if i < len(sequence) - 1:
                step(recipe, "next")
        assert recipe_result["stage"] == "COMPLETE"
    git("add", ".")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "feature")

    change = root / "openspec/changes/module-gate"
    (change / "specs/module").mkdir(parents=True)
    for name in ("proposal.md", "design.md", "tasks.md", "specs/module/spec.md"):
        (change / name).write_text("Offline fingerprint fixture\n", encoding="utf-8")
    git("add", ".")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "approve")
    aek("openspec", "approve", "module-gate", "--approved-by", "fixture")
    aek("workflow", "start", "stale-plan", "--module", "implementation", "--change", "module-gate",
        "--objective", "Update fixture value", "--criterion", "evidence reviewed",
        data={"contract": {"files": ["fixture.py"]}})
    prepare("stale-plan", "Check approved spec")
    (change / "design.md").write_text("Changed without review\n", encoding="utf-8")
    step("stale-plan", "execute", {"summary": "Refused", "outputs": [ref]}, error="changed since approval")
    git("restore", "--", "openspec/changes/module-gate/design.md")

    start("complete-task", "--recipe", "complete", files=["fixture.py"], capability="custom",
          integrations=["notion-rest", "serena"])
    modules = catalog["recipes"]["complete"]
    for i, module in enumerate(modules):
        status = aek("workflow", "context", "complete-task")
        assert status["module"] == module and status["task"] == "complete-task"
        assert status["project"] == "modules-demo"
        if module == "research":
            assert [item["name"] for item in status["integrations"]] == ["notion-rest"]
            assert status["integrations"][0]["qualification"] == "not-qualified"
        prepare("complete-task", f"Run {module}")
        event = "submit"
        if module == "implementation":
            (root / "fixture.py").write_bytes(b"value = 3\n")
            event = "execute"
        ref = "phase:reference" if module == "research" else output(f"artifact-{i}")
        state = finish("complete-task", f"step-{i}", ref, event=event)
        if i < len(modules) - 1:
            assert state["stage"] == "MODULE_COMPLETE"
            step("complete-task", "next")
    assert state["stage"] == "COMPLETE"
    assert len(state["contract"]["completed"]) == len(modules)
    return {"standalone": ["research", "planning", "implementation", "verification via code-review"],
            "recipes": ["deep-research", "project-planning", "feature-development", "code-review", "complete"],
            "composed": list(modules),
            "negative": ["scope violation", "failed review criterion", "research execute/next", "stale approval"],
            "python": sys.version.split()[0]}


if __name__ == "__main__":
    with TemporaryDirectory(prefix="aek-modular-") as directory:
        print(json.dumps(walkthrough(Path(directory) / "repo"), sort_keys=True))
