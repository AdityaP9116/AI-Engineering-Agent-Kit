"""Verify installed task utilization and compare equal-scope local packets."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory


def encoded_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def exercise(base):
    root = base / "project"
    root.mkdir()
    env = os.environ | {"AEK_HOME": str(base / "home")}
    for key in ("AEK_NOTION_TOKEN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "CONTEXT7_API_KEY", "PYTHONPATH"):
        env.pop(key, None)

    def cli(*args, data=None):
        cmd = [sys.executable, "-m", "aek", "--root", str(root), *args]
        if data is not None:
            cmd.extend(["--data", "-"])
        process = subprocess.run(cmd, env=env, timeout=60, text=True, capture_output=True,
                                 input=json.dumps(data) if data is not None else None, check=False)
        if process.returncode:
            raise RuntimeError(process.stderr)
        return json.loads(process.stdout)

    def git(*args):
        subprocess.run(["git", "-C", str(root), *args], env=env, capture_output=True, check=True, timeout=20)

    git("init", "-q")
    (root / "kernel.py").write_text(
        "def aligned_block(index, width):\n"
        "    if width <= 0:\n"
        "        raise ValueError('width must be positive')\n"
        "    return (index // width) * width\n", encoding="utf-8",
    )
    git("add", "--", "kernel.py")
    git("-c", "user.email=fixture@example.invalid", "-c", "user.name=Fixture", "commit", "-qm", "Start")
    cli("init", "--id", "phase-b-fixture", "--no-notion-mcp", "--no-central")
    cli("workflow", "start", "review", "--module", "verification", "--objective", "Check aligned blocks",
        "--criterion", "Preserve positive widths", data={"contract": {"constraints": ["Read source only"]}})
    cli("research", "new-phase", "earlier", data={"objective": "Review an earlier design", "questions": ["What changed?"]})
    assert cli("research", "show", "earlier")["id"] == "earlier"
    cli("knowledge", "add", "alignment", data={
        "kind": "knowledge", "title": "Alignment invariant", "summary": "Positive widths divide aligned blocks.",
        "sources": ["git:kernel.py"], "topic": "alignment",
    })
    shared = ("--workflow", "review", "--budget", "1600")
    routes = {
        "native": ("aligned_block", "--backend", "native", "--path", "kernel.py"),
        "knowledge": ("alignment", "--intent", "history", "--backend", "knowledge"),
    }
    baseline = {
        key: [cli("context", "retrieve", *args, *shared, "--receipt", f"{key}-n{i}") for i in range(3)]
        for key, args in routes.items()
    }
    with (root / ".aek/project.toml").open("a", encoding="utf-8") as config:
        config.write("\n[observability]\ntask_utilization = true\n")
    comparisons = {}
    for key, args in routes.items():
        full_runs = [cli("context", "retrieve", *args, *shared, "--receipt", f"{key}-f{i}") for i in range(3)]
        runs = [cli("context", "retrieve", *args, *shared, "--representation", "compact",
                    "--receipt", f"{key}-c{i}") for i in range(3)]
        before, after = full_runs[0], runs[0]
        assert before["items"] and [item["id"] for item in before["items"]] == [item["id"] for item in after["items"]]
        assert before["omitted"] == after["omitted"] and before["remaining_estimate"] == after["remaining_estimate"]
        assert all(row["metrics"]["external_operations"] == 0 for row in [*baseline[key], *full_runs, *runs])
        comparison = after["representation"]["rendered"]
        comparisons[key] = {
            "full_response_bytes": encoded_size(before), "compact_response_bytes": encoded_size(after),
            "full_selected_bytes": before["metrics"]["selected_bytes"], "compact_selected_bytes": comparison["selected_bytes"],
            "full_estimated_tokens": before["metrics"]["selected_tokens_estimate"],
            "compact_estimated_tokens": comparison["selected_tokens_estimate"],
            "equal_evidence_count": len(after["items"]), "omissions": after["omitted"],
            "full_receipt_only_median_ms": median(row["metrics"]["retrieval_ms"] for row in baseline[key]),
            "full_with_utilization_median_ms": median(row["metrics"]["retrieval_ms"] for row in full_runs),
            "compact_tracked_median_ms": median(row["metrics"]["retrieval_ms"] for row in runs),
        }
        if key == "native":
            expanded = cli("context", "expand", "native-c0", after["items"][0]["id"], "--radius", "2")
            assert expanded["source"] == "kernel.py" and expanded["utilization"]["state"] == "recorded"

    cli("usage", "record", "reviewed-usage", data={
        "source": "git:fixture-receipt", "provider": "openai", "input_tokens": 110,
        "cached_input_tokens": 40, "output_tokens": 10, "measurement": {
            "origin": "operator-attested", "aggregation": "session-final", "event": "fixture-final",
            "session": "synthetic-session", "task": "review", "cached_input_subset": True,
        },
    })
    assert cli("orchestration", "recommend", data={"task_id": "review"})["overhead"]["dispatches"] == 0
    activity = cli("orchestration", "report", "--workflow", "review")
    assert activity["utilization"]["operations"] == {"expand": 1, "retrieve": 12}
    assert activity["usage"]["by_origin"]["operator-attested"]["known_totals"]["uncached_input_tokens"] == 70
    private = root / ".aek/local"
    backup = base / "backup"
    shutil.copytree(private, backup)
    cli("context", "purge", "utilization")
    cli("usage", "purge-observations")
    assert cli("orchestration", "report", "--workflow", "review")["utilization"]["operations"] == {}
    private.rename(base / "purged")
    shutil.copytree(backup, private)
    assert cli("orchestration", "report", "--workflow", "review") == activity
    return {"python": sys.version.split()[0], "packets": comparisons,
            "task_observations": activity["utilization"]["operations"], "same_checkout_restore": True,
            "usage_source": "synthetic operator attestation"}


if __name__ == "__main__":
    with TemporaryDirectory(prefix="aek-phase-b-") as temporary:
        print(json.dumps(exercise(Path(temporary).resolve()), indent=2))
