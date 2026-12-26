"""Exercise the installed CLI in an isolated project without network access."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def command(root, *arguments, data=None):
    argv = [sys.executable, "-m", "aek", "--root", str(root), *arguments]
    if data is not None:
        argv += ["--data", "-"]
    output = subprocess.run(
        argv, input=json.dumps(data) if data is not None else None,
        text=True, capture_output=True, check=True, timeout=30,
    )
    return json.loads(output.stdout)


def main():
    with TemporaryDirectory(prefix="aek-demo-") as directory:
        root = Path(directory)
        command(root, "init", "--profile", "ai-kernels", "--id", "kernel-demo")
        command(root, "workflow", "start", "tail-mask", "--objective", "Diagnose a simulated CUDA tail",
                "--criterion", "matches reference", data={"category": "debugging"})
        events = [
            ("understand", {"scope": "Odd dimensions in the simulation fixture"}),
            ("diagnose", {
                "observation": "Odd dimensions diverge", "hypothesis": "Tail mask omits last index",
                "experiment": "Compare widths 32 and 33", "result": "Fixture diverges at width 33",
                "evidence": "git:fixture/width-33.log",
            }),
            ("plan", {"steps": ["Change simulated tail condition"]}),
            ("execute", {"summary": "Applied simulated change"}),
            ("verify", {"results": {
                "matches reference": {"passed": True, "evidence": "Simulated reference result"},
            }}),
            ("review", {"reviewer": "fixture", "evidence": "Boundary test reviewed", "disposition": "accepted"}),
        ]
        for event, payload in events:
            command(root, "workflow", "step", "tail-mask", event, data=payload)
            if event == "plan":
                preview = command(root, "workflow", "approve", "tail-mask")
                command(root, "workflow", "approve", "tail-mask", "--approve", preview["digest"], "--approved-by", "demo")
        command(root, "handoff", "create", "tail-handoff", data={
            "objective": "Diagnose a simulated CUDA tail", "next_action": "Try authorized GPU bench",
            "task_id": "tail-mask", "tests": ["Simulated reference result"],
        })
        workflow = command(root, "workflow", "step", "tail-mask", "record", data={
            "handoff": "tail-handoff", "summary": "Finished fixture verification",
        })
        brief = command(root, "context", "brief", "CUDA tail")
        print(json.dumps({
            "stage": workflow["stage"], "verified": command(root, "validate")["valid"],
            "handoff": brief["records"][0]["id"],
        }, indent=2))


if __name__ == "__main__":
    main()
