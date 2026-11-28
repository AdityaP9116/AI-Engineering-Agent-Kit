"""Exercise Phase A through the installed CLI in a disposable Git project."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def exercise(base):
    root = base / "checkout-name"
    root.mkdir()
    env = os.environ | {"AEK_HOME": str(base / "aek-home")}
    for key in ("AEK_NOTION_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CONTEXT7_API_KEY"):
        env.pop(key, None)

    def aek(*args, data=None, error=None):
        cmd = [sys.executable, "-m", "aek", "--root", str(root), *args]
        if data is not None:
            cmd.extend(["--data", "-"])
        run = subprocess.run(cmd, input=json.dumps(data) if data is not None else None,
                             capture_output=True, env=env, text=True, timeout=60, check=False)
        if error:
            assert run.returncode == 2 and error in run.stderr, run.stderr
            return None
        if run.returncode:
            raise RuntimeError(run.stderr)
        return json.loads(run.stdout)

    def git(*args):
        subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True, timeout=20)

    git("init", "-q")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "--allow-empty", "-qm", "start")
    aek("init", "--id", "bootstrap-demo", "--mode", "balanced", "--no-notion-mcp", "--no-central")
    default = aek("config", "set", "--mode", "deep-research")
    aek("config", "set", "--mode", "deep-research", "--approve", default["digest"])
    cfg = aek("config", "explain", "--compare-user-defaults")
    assert cfg["effective"]["mode"] == {"value": "balanced", "source": "project"}
    assert cfg["overridden_user_defaults"]["mode"] == "deep-research"

    def start(key, module, **contract):
        return aek("workflow", "start", key, "--module", module, "--objective", "Review documentary evidence",
                   "--criterion", "Evidence listed", data={"complexity": 3, "contract": contract})

    start("research", "research")
    aek("workflow", "step", "research", "understand", data={"scope": "Local documents"})
    aek("workflow", "step", "research", "diagnose", data={
        "observation": "Review pending", "hypothesis": "Source is sufficient", "experiment": "Read document",
        "result": "Evidence located", "evidence": "git:HEAD",
    })
    aek("workflow", "step", "research", "plan", data={"steps": ["Read local evidence"]})
    aek("workflow", "step", "research", "execute", data={}, error="Use execute for scoped implementation")
    start("future", "verification", dependencies=["research"])
    ready = aek("context", "retrieve", "--level", "0")["orientation"]
    assert ready["project"] == "bootstrap-demo" and ready["workflow"]["id"] == "research"
    blocked = aek("context", "retrieve", "--level", "0", "--workflow", "future")["orientation"]
    assert blocked["task_selection"]["state"] == "dependency-blocked"

    aek("research", "new-phase", "history", data={"objective": "Review kernel", "questions": ["What works?"]})
    plan = {"scope": "Local sources", "motivation": "Find supporting evidence",
            "stopping_condition": "Reviewed findings", "reviewed_by": "fixture"}
    draft = aek("research", "plan", "history", data=plan)
    assert aek("research", "show", "history")["current_guidance"]["plan_approval"] == "not-recorded"
    aek("research", "plan", "history", "--approve", draft["digest"], data=plan)
    guidance = aek("research", "show", "history")["current_guidance"]
    assert guidance["plan_approval"] == "approved"
    phase = aek("context", "retrieve", "kernel", "--phase", "history")["orientation"]
    assert phase["phase"] == "history" and phase["task_selection"]["state"] == "unlinked"

    args = ("context", "retrieve", "charter", "--intent", "history", "--backend", "knowledge")
    assert aek(*args)["route"]["local_knowledge"] == "no-local-match"
    aek("knowledge", "add", "research-charter", data={
        "kind": "knowledge", "title": "Program scope", "summary": "Bounded local evidence", "topic": "charter",
    })
    assert aek(*args)["route"]["local_knowledge"] == "matched"
    aek("handoff", "create", "checkpoint", data={
        "task_id": "research", "objective": "Review evidence", "next_action": "Read local files",
    })
    resumed = aek("workflow", "context", "research", "--resume")
    assert resumed["handoff"]["id"] == "checkpoint" and resumed["stage"] == "EXECUTE"
    return {"python": sys.version.split()[0], "orientation": "explicit and dependency-aware",
            "phase": "independent", "research_plan": guidance["plan_approval"],
            "knowledge": "miss then local match", "preferences": "override explained", "resume": "passed"}


if __name__ == "__main__":
    with TemporaryDirectory(prefix="aek-phase-a-") as tmp:
        print(json.dumps(exercise(Path(tmp).resolve()), sort_keys=True))
