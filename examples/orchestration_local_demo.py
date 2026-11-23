"""Exercise local CLI, Git and review boundaries in a new disposable checkout."""

import json
import platform
import subprocess
import sys
from pathlib import Path
from time import perf_counter

MODEL = "fixture-native-standard"


def run(root, *argv, data=None, fail=None):
    args = [sys.executable, "-m", "aek", "--root", str(root), *argv]
    if data is not None:
        args += ["--data", "-"]
    result = subprocess.run(args, check=False, input=json.dumps(data) if data is not None else None,
                            capture_output=True, encoding="utf-8", cwd=root, timeout=80)
    if fail:
        assert result.returncode == 2 and fail in result.stderr, result.stderr
        return None
    if result.returncode:
        raise RuntimeError(result.stderr)
    return json.loads(result.stdout)


def git(root, *args):
    return subprocess.check_output(["git", "-c", "user.name=AEK Fixture", "-c",
                                    "user.email=aek@example.invalid", *args],
                                   encoding="utf-8", cwd=root, stderr=subprocess.PIPE, timeout=10).strip()


def verify_artifact(root):
    started = perf_counter()
    argv = [sys.executable, str(root / "fixture.py")]
    result = json.loads(subprocess.check_output(argv, encoding="utf-8", cwd=root, timeout=10))
    assert result == {"cases": 33, "mismatches": 0}
    return round((perf_counter() - started) * 1000, 3)


def demonstrate(root):
    root.mkdir(parents=True, exist_ok=False)
    git(root, "init", "-q")
    artifact = (
        "import json\n"
        "values = range(-16, 17)\n"
        "checks = [(((i << 1) >> 1) == i) for i in values]\n"
        "print(json.dumps(dict(cases=len(checks), mismatches=checks.count(False))))\n"
    )
    (root / "fixture.py").write_text(artifact, encoding="utf-8")
    git(root, "add", "fixture.py")
    git(root, "commit", "-qm", "Add synthetic integer invariant")
    run(root, "init", "--no-central", "--profile", "ai-kernels", "--id", "orchestration-fixture")
    native = run(root, "environments", "discover", "native-local", "--group", "local-machine")
    run(root, "environments", "register", "native-local", "--observed", data=native)
    local = run(root, "orchestration", "recommend", data={"current": {"host": "codex", "environment": "native-local"}})
    unavailable = run(root, "orchestration", "recommend", data={"requirements": {
        "gpu_compute": "99.9", "provider": "codex", "tools": ["nvcc"],
    }})
    assert local["strategy"] == "current-session" and unavailable["strategy"] == "blocked"

    fixture = native | {"id": "review-fixture", "execution_host": "review-fixture",
                        "tools": native["tools"] | {"codex": {
                            "state": "callable", "path": str(root / "fixture-host"),
                            "version": "0.0.0", "reason": None,
                        }}}
    run(root, "environments", "register", "review-fixture", "--observed", data=fixture)
    config = root / ".aek/project.toml"
    with config.open("a", encoding="utf-8") as handle:
        handle.write('\n[[models]]\nid = "' + MODEL + '"\nprovider = "openai"\ntier = "STANDARD"\n'
                     'efforts = ["medium"]\ncontext = 10000\ntools = []\navailable = true\nbilling = "included"\n')
    run(root, "orchestration", "observe", MODEL, "--host", "codex", "--environment", "review-fixture",
        data={"state": "authenticated", "evidence": "Synthetic fixture for protocol testing"})
    run(root, "workflow", "start", "fixture", "--objective", "Check the integer fixture transformation",
        "--criterion", "33 examples match", data={"category": "debugging"})
    for event, data in (
        ("understand", {"scope": "A synthetic numeric fixture"}),
        ("diagnose", {"observation": "A round-trip might change signed values", "hypothesis": "The invariant holds",
                      "experiment": "Check 33 deterministic examples", "result": "Ready to measure",
                      "evidence": "git:fixture.py"}),
        ("plan", {"steps": ["Check the byte-pinned fixture and review the arithmetic"]}),
    ):
        run(root, "workflow", "step", "fixture", event, data=data)
    data = {"task_id": "fixture", "current": {"host": "codex", "model": MODEL, "environment": "review-fixture"},
            "specialist": {"purpose": "independent-review", "role": "Numerical Correctness Reviewer",
                           "objective": "Independently check signed integer round-trip cases",
                           "why": "A separate arithmetic check can identify disagreements", "context_tokens": 220}}
    rec = run(root, "orchestration", "recommend", "--record", "review", data=data)
    assert rec["decision"]["strategy"] == "reviewed-specialist-handoff"
    baseline = run(root, "models", "recommend", "--host", "codex", "--current", MODEL,
                   data={"category": "debugging", "ambiguity": 3})
    payload = {"primary": "local-operator", "base": git(root, "rev-parse", "HEAD"),
               "sources": ["git:fixture.py"], "acceptance": ["33 examples match"],
               "verification": ["Read the pinned script and independently check the operation"],
               "deliverables": ["Integer mismatch count"], "review": ["Verify the pinned commit and arithmetic"]}
    preview = run(root, "orchestration", "preview-handoff", "review", "--recommendation", "review", data=payload)
    run(root, "delegate", "plan", "review", "--approve", "bad-digest",
        data=preview["request"], fail="approval must match")
    run(root, "delegate", "plan", "review", "--approve", preview["digest"], data=preview["request"])
    handoff = run(root, "delegate", "handoff", "review", "--supplied", "Local operator accepted the test packet")
    run(root, "delegate", "step", "review", "confirm", data={"evidence": "The operator ran the local Python fixture"})
    timings = {"local_python_fixture": verify_artifact(root)}
    assert git(root, "show", "HEAD:fixture.py") == artifact.strip()
    started = perf_counter()
    assert all(((i * 2) // 2) == i for i in range(-16, 17))
    timings["independent_arithmetic"] = round((perf_counter() - started) * 1000, 3)
    run(root, "delegate", "step", "review", "return", data={
        "commit": payload["base"], "behavior": "All 33 deterministic cases matched",
        "tests": ["Python fixture execution and separate multiplication/division check"],
        "criteria": {"33 examples match": {"passed": True, "evidence": "33 checks, zero mismatches"}},
    })
    checked = run(root, "delegate", "step", "review", "verify", data={
        "reviewer": "Local fixture operator", "evidence": "Pinned script and separate arithmetic calculation match",
        "contribution": "unknown", "contribution_evidence": "No native assistant ran this synthetic comparison",
    })
    outcome = run(root, "orchestration", "outcome", "review", data={
        "strategy": "reviewed-specialist-handoff", "assignment": "review", "host": "codex",
        "rationale": "Local operator exercised the reviewed protocol with real Git and Python",
        "reported": {"tool_calls": 2},
    })
    report = run(root, "orchestration", "report", "review")
    assert report["assignments"][0]["state"] == "verified"
    return {
        "os": platform.system(), "native_hosts": {host: {key: native["tools"][host][key] for key in ("state", "version")}
                                                 for host in ("codex", "claude")},
        "legacy_strategy": baseline["strategy"], "legacy_requested_effort": baseline["requested_effort"],
        "native_guidance": local["strategy"], "impossible_gpu": unavailable["strategy"],
        "fixture_strategy": rec["decision"]["strategy"], "approval_exact": preview["digest"],
        "acceptance": checked["result"]["criteria"], "read_only_review": checked["review_result"]["execution_attestation"],
        "handoff_budget": handoff["packet"]["context_budget"], "packet_metrics": outcome["authority"]["handoff_metrics"],
        "known_usage": outcome["reported_usage"], "timings_ms": timings,
        "native_model_dispatches": 0, "provider_evidence": "Synthetic, separate from native CLI discovery",
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python examples/orchestration_local_demo.py NEW_SCRATCH_DIRECTORY")
    print(json.dumps(demonstrate(Path(sys.argv[1]).absolute()), indent=2))
