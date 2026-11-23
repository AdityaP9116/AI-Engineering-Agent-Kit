"""CLI and artifact-integrity coverage for the comprehensive evaluator."""

import base64
import copy
import json
from difflib import unified_diff

import pytest
from test_coordination import PROJECT, git, observation

from aek import environment_registry as env
from aek import eval_manifest as manifest
from aek import (
    eval_native,
    eval_results,
    eval_tasks,
    eval_trial,
    installation,
    orchestration_models,
)
from aek.cli import main
from aek.core import Error, Store, get, put, settings


def call(capsys, root, *args, code=0, data=None):
    tail = []
    if data is not None:
        path = root / ".aek/local/eval-request.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        tail = ["--data", ".aek/local/eval-request.json"]
    exit_code = main(["--root", str(root), "eval", *args, *tail])
    output = capsys.readouterr()
    assert exit_code == code, output.err or output.out[-400:]
    return json.loads(output.out) if output.out else output.err


@pytest.fixture
def root(tmp_path):
    directory = tmp_path / "work"
    directory.mkdir()
    installation.init(directory, key=PROJECT, providers=["codex"])
    return directory


def test_legacy_cli_and_case_catalog(capsys, tmp_path):
    old = call(capsys, tmp_path, "run")
    assert set(old["scenarios"]) == {"cuda-debugging", "nmr-research", "portfolio-init",
                                    "handoff-context", "failed-verification", "premium-gate"}
    assert old["passed"]
    item = call(capsys, tmp_path, "inspect", "window-index")
    assert item["level"] == 3 and item["reference_hashes"]
    starter = call(capsys, tmp_path, "inspect", "window-index", "--starter")
    assert "end + 1" in starter["files"]["solution.py"]
    assert "reference_hashes" not in starter and set(starter["files"]) == {"input.json", "solution.py"}
    assert call(capsys, tmp_path, "list")["schema"] == 1
    assert "Select --suite" in call(capsys, tmp_path, "run", "--seed", "2", code=2)


def test_manifest_cannot_choose_paths_commands_or_workers():
    prepared = {"schema": 1, "suites": list(manifest.catalog().values())}
    for key, value in (("inputs", ["../../unexpected"]), ("tools", ["powershell"]),
                       ("oracle", "unreviewed-worker"), ("timeout", 1000)):
        changed = copy.deepcopy(prepared)
        changed["suites"][0]["cases"][0][key] = value
        with pytest.raises(Error):
            manifest.validate(changed)


@pytest.mark.parametrize("case", ["window-index", "retry-policy"])
def test_software_git_artifacts_are_reproducible_and_faults_remain_visible(capsys, root, case):
    base = ("run", "--suite", "software", "--case", case)
    wrong = call(capsys, root, *base, "--arm", "baseline", "--record", "before", code=1)
    fixed = call(capsys, root, *base, "--record", "after")
    trial, = fixed["trials"]
    assert trial["initial_commit"] == wrong["trials"][0]["initial_commit"]
    assert trial["initial_commit"] != trial["final_commit"] and trial["metrics"]["model_calls"] == 0
    assert call(capsys, root, "verify", "after")["trials"][0]["hashes_verified"] == 5
    buggy, = wrong["trials"]
    assert call(capsys, root, "verify", "before", code=1)["trials"][0]["status"] == "incorrect-output"
    assert buggy["executed_source_sha256"] == buggy["artifacts"]["solution.py"]["sha256"]
    assert trial["executed_source_sha256"] == trial["artifacts"]["executed-solution.py"]["sha256"]
    assert trial["executed_source_sha256"] != trial["artifacts"]["solution.py"]["sha256"]
    result = call(capsys, root, "compare", "before", "after")["pairs"][0]
    assert result["correctness_delta"] == 1 and result["duration_ms_delta"] is None
    sha = trial["artifacts"]["solution.patch"]["sha256"]
    assert "+++ b/solution.py" in call(capsys, root, "report", "after", "--artifact", sha)["contents"]
    assert call(capsys, root, "report", "before")["by_domain"] == {"Software": {"incorrect-output": 1}}
    assert "already exists" in call(capsys, root, *base, "--record", "after", code=2)
    replay, = call(capsys, root, *trial["reproduce"][2:], "--record", "replay")["trials"]
    for field in ("initial_commit", "final_commit", "executed_source_sha256", "reference_hashes", "artifacts"):
        assert replay[field] == trial[field]
    assert replay["reference_hashes"]["eval_oracles.py"] == manifest.protocol(
        manifest.selection("software", (case,))[0][1],
    )["eval_oracles.py"]


def test_software_worker_calls_checked_out_solve(tmp_path, monkeypatch, capsys):
    _, case = manifest.selection("software", ("window-index",))[0]
    starter, fixed = eval_tasks.sources(case["id"])
    data = manifest.fixture(case, 11)
    expected = eval_tasks.window_fix(data)
    (tmp_path / "input.json").write_bytes(manifest.raw(data))
    (tmp_path / "solution.py").write_bytes(fixed.encode())
    monkeypatch.chdir(tmp_path)

    def unexpected(*_args):
        pytest.fail("The software worker called an in-package candidate")

    monkeypatch.setattr(eval_tasks, "sources", lambda _key: (starter, fixed))
    monkeypatch.setitem(eval_tasks.SOFTWARE, case["id"], (unexpected, unexpected))
    monkeypatch.setattr(eval_tasks, "execute", unexpected)
    eval_trial.worker([case["id"], "fixed"])
    assert json.loads(capsys.readouterr().out) == {
        "output": expected, "source_sha256": eval_trial.hash_bytes(fixed.encode()),
    }


@pytest.mark.parametrize(("replacement", "status"), [
    (b"def solve(data):\n    return []\n", "artifact-mismatch"), (None, "missing-artifact"),
])
def test_checkout_source_change_cannot_be_verified(root, capsys, monkeypatch, replacement, status):
    execute = eval_trial.Execution.run

    def mutate(self, argv, *, cwd, **kwargs):
        if eval_trial.BOOTSTRAP in argv:
            source = cwd / "solution.py"
            if replacement is None:
                source.unlink()
            else:
                source.write_bytes(replacement)
        return execute(self, argv, cwd=cwd, **kwargs)

    monkeypatch.setattr(eval_trial.Execution, "run", mutate)
    result = call(capsys, root, "run", "--suite", "software", "--case", "window-index", code=1)
    trial, = result["trials"]
    assert trial["status"] == status and trial["initial_commit"] and trial["final_commit"]
    assert trial["executed_source_sha256"] is None and "output.json" not in trial["artifacts"]


def test_valid_patch_with_wrong_final_source_is_rejected(root, capsys, monkeypatch):
    starter, _ = eval_tasks.sources("retry-policy")
    wrong = "def solve(data):\n    return []\n"
    delta = "".join(unified_diff(starter.splitlines(keepends=True), wrong.splitlines(keepends=True),
                                "a/solution.py", "b/solution.py"))
    monkeypatch.setattr(eval_tasks, "patch", lambda *_args: delta)
    trial, = call(capsys, root, "run", "--suite", "software", "--case", "retry-policy", code=1)["trials"]
    assert trial["status"] == "artifact-mismatch"
    assert "recorded patch produced unexpected" in trial["reason"]
    assert "output.json" not in trial["artifacts"]


def test_software_verification_requires_the_exact_executed_source(capsys, root):
    result = call(capsys, root, "run", "--suite", "software", "--case", "window-index", "--record", "source")
    trial, = result["trials"]
    store = Store(root)
    key = f"source/{trial['executed_source_sha256']}"
    with store.transaction() as conn:
        put(conn, eval_results.ARTIFACT, key, {
            "encoding": "base64", "data": base64.b64encode(b"def solve(data):\n    return []\n").decode(),
        }, replace=True)
    assert call(capsys, root, "verify", "source", code=1)["trials"][0]["status"] == "artifact-mismatch"
    with store.transaction() as conn:
        conn.execute("DELETE FROM records WHERE kind=? AND id=?", (eval_results.ARTIFACT, key))
    assert call(capsys, root, "verify", "source", code=1)["trials"][0]["status"] == "missing-artifact"


def test_verification_and_pairing_reject_missing_or_tampered_artifacts(capsys, root):
    common = ("run", "--suite", "infrastructure", "--case", "context-dedup")
    correct = call(capsys, root, *common, "--record", "correct")
    call(capsys, root, *common, "--arm", "baseline", "--seed", "16", "--record", "wrong", code=1)
    pair, = call(capsys, root, "compare", "wrong", "correct")["pairs"]
    assert pair["state"] == "ineligible" and "seed" in pair["reasons"]
    sha = correct["trials"][0]["artifacts"]["output.json"]["sha256"]
    store = Store(root)
    with store.transaction() as conn:
        put(conn, eval_results.ARTIFACT, f"correct/{sha}",
            {"encoding": "base64", "data": base64.b64encode(b"{}").decode()}, replace=True)
    verify = call(capsys, root, "verify", "correct", code=1)
    assert verify["trials"][0]["status"] == "artifact-mismatch"
    with store.transaction() as conn:
        conn.execute("DELETE FROM records WHERE kind=? AND id=?", (eval_results.ARTIFACT, f"correct/{sha}"))
    assert call(capsys, root, "verify", "correct", code=1)["trials"][0]["status"] == "missing-artifact"


def test_failed_setup_is_recorded_and_has_no_passing_evidence(capsys, root, monkeypatch):
    monkeypatch.setattr(eval_trial, "trusted_command", lambda *_: None)
    result = call(capsys, root, "run", "--suite", "software", "--case", "retry-policy", "--record", "blocked", code=1)
    assert result["counts"] == {"missing-dependency": 1}
    assert result["trials"][0]["initial_commit"] is None
    assert call(capsys, root, "verify", "blocked", code=1)["trials"][0]["status"] == "missing-dependency"


def test_timeout_remains_distinct_from_an_incorrect_output(capsys, root, monkeypatch):
    def timeout(*args, **kwargs):
        raise eval_trial.subprocess.TimeoutExpired(args[0], kwargs["timeout"])

    monkeypatch.setattr(eval_trial.subprocess, "run", timeout)
    result = call(capsys, root, "run", "--suite", "kernels", "--case", "kernel-ops", "--record", "timeout", code=1)
    assert result["counts"] == {"timeout": 1}
    assert call(capsys, root, "verify", "timeout", code=1)["trials"][0]["status"] == "timeout"


def test_sensitivity_detects_real_numerical_and_evidence_faults(capsys, tmp_path):
    result = call(capsys, tmp_path, "sensitivity", "--case", "mri-fourier", "--case", "citation-integrity",
                  "--case", "receipt-limit")
    assert result["detected"] == result["faults"] == 3
    assert all(row["status"] == "incorrect-output" for row in result["trials"])


def test_native_approval_binds_exact_host_model_and_budget(root, capsys, monkeypatch):
    request = {"suite": "software", "case": "window-index", "arm": "native-baseline", "environment": "local",
               "host": "codex", "model": "fixture-standard", "effort": "medium", "seed": 11,
               "timeout_seconds": 60, "max_turns": 3, "permission_profile": "Manual isolated checkout",
               "fresh_session": True, "network_approved": True}
    assert call(capsys, root, "native-plan", "native", data=request)["state"] == "blocked"
    git(root, "init", "-q")
    (root / "fixture.txt").write_text("Fixture\n", encoding="utf-8")
    git(root, "add", "fixture.txt")
    git(root, "commit", "-qm", "Fixture")
    path = root / ".aek/project.toml"
    with path.open("a", encoding="utf-8") as out:
        out.write('\n[[models]]\nid="fixture-standard"\nprovider="openai"\ntier="STANDARD"\n'
                  'efforts=["medium"]\ncontext=8000\ntools=[]\navailable=true\nbilling="included"\n')
    with Store(root).transaction() as conn:
        row = env.register(conn, PROJECT, "local", observation(root), observed=True)
        orchestration_models.observe(settings(root), conn, row, "codex", "fixture-standard", {
            "state": "authenticated", "evidence": "Synthetic validation fixture",
        })

    def unexpected(*_args, **_kwargs):
        pytest.fail("Native evaluation planning tried to execute a process")

    monkeypatch.setattr(eval_trial.subprocess, "run", unexpected)
    preview = call(capsys, root, "native-plan", "native", data=request)
    assert preview["state"] == "preview" and preview["model_calls"] == 0 and preview["initial_commit"]
    call(capsys, root, "native-plan", "native", "--approve", preview["digest"], code=2,
         data=request | {"max_turns": 4})
    store = Store(root)
    with store.transaction(write=False) as conn:
        assert get(conn, eval_native.KIND, "native") is None
    approved = call(capsys, root, "native-plan", "native", "--approve", preview["digest"], data=request)
    assert approved["state"] == "approved-manual" and approved["execution"] == "pending"
    assert call(capsys, root, "report", "native")["native_plan"]["execution"] == "pending"
