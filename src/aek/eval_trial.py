"""Isolated execution of package-owned workers and bounded evidence creation."""

import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from aek import eval_components, eval_oracles, eval_tasks, project_upgrade
from aek import eval_manifest as manifest
from aek.core import Error, project_path, trusted_command
from aek.environment_registry import active_kind
from aek.intelligence_source import digest as hash_bytes
from aek.intelligence_source import tool_environment

BOOTSTRAP = (
    "import sys; sys.path.insert(0, sys.argv.pop(1)); "
    "from aek.eval_trial import worker; worker(sys.argv[1:])"
)


class TrialFailure(Error):
    def __init__(self, status, reason):
        super().__init__(reason)
        self.status = status


def elapsed(start):
    return round((perf_counter_ns() - start) / 1_000_000, 3)


def environment():
    return {"os": platform.system().casefold(), "kind": active_kind(), "release": platform.release(),
            "machine": platform.machine(), "python": platform.python_version(),
            "implementation": platform.python_implementation(), "host": manifest.fingerprint(platform.node()),
            "dependencies": {"python": platform.python_version(), "git": None},
            "agent_version": None, "model": None, "gpu": None}


def _git_object(kind, payload):
    # Git object identity, with SHA-256 separately binding the evaluation bytes.
    return hashlib.sha1(f"{kind} {len(payload)}\0".encode() + payload, usedforsecurity=False).digest()


def revision(data, source, *, parent=None):
    blobs = {"input.json": manifest.raw(data), "solution.py": source.encode()}
    tree = b"".join(f"100644 {name}\0".encode() + _git_object("blob", blobs[name]) for name in sorted(blobs))
    actor = "AEK Fixture <aek@example.invalid> 1704067200 +0000"
    commit = f"tree {_git_object('tree', tree).hex()}\n"
    if parent:
        commit += f"parent {parent}\n"
    commit += f"author {actor}\ncommitter {actor}\n\n"
    commit += "Reviewed fixture fix\n" if parent else "Evaluation starter\n"
    return _git_object("commit", commit.encode()).hex()


def initial_revision(data, source):
    return revision(data, source)


def safe_input(root, name, ceiling):
    path = project_path(root, name)
    if not path.is_file() or path.stat().st_size > ceiling:
        raise TrialFailure("missing-artifact", "Expected a bounded regular fixture artifact")
    with path.open("rb") as handle:
        payload = handle.read(ceiling + 1)
    if len(payload) > ceiling:
        raise TrialFailure("invalid-measurement", "Fixture artifact exceeds its bound")
    return payload


SOURCE_FAILURES = {
    "missing-artifact": "The checkout is missing a bounded solution.py",
    "artifact-mismatch": "The checkout's solution.py differs from the reviewed candidate",
    "invalid-measurement": "The checkout's solution.py exceeds its artifact limit",
}


def software_source(root, case, arm):
    starter, fixed = eval_tasks.sources(case["id"])
    reviewed = fixed if arm == "fixed" else starter
    try:
        source = safe_input(root, "solution.py", case["artifact_bytes"])
    except TrialFailure:
        raise
    except FileNotFoundError:
        raise TrialFailure("missing-artifact", SOURCE_FAILURES["missing-artifact"]) from None
    except Error:
        raise TrialFailure("artifact-mismatch", SOURCE_FAILURES["artifact-mismatch"]) from None
    if source != reviewed.encode():
        raise TrialFailure("artifact-mismatch", SOURCE_FAILURES["artifact-mismatch"])
    return source


def software_worker(root, case, arm, data):
    try:
        source = software_source(root, case, arm)
    except TrialFailure as exc:
        return {"source_failure": exc.status}
    # Execute only the bytes matched to package-owned source. A loader would reopen the file.
    scope = {"__name__": "_aek_reviewed_solution"}
    exec(compile(source, "solution.py", "exec", dont_inherit=True), scope)  # noqa: S102
    return {"output": scope["solve"](data), "source_sha256": hash_bytes(source)}


class Execution:
    def __init__(self, scratch, seconds):
        self.scratch = scratch
        self.start = perf_counter_ns()
        self.seconds = seconds
        self.invocations = 0
        self.git_invocations = 0
        self.environment = tool_environment()
        caller = Path.cwd().resolve()
        self.checkout = next((parent for parent in (caller, *caller.parents)
                              if (parent / ".git").exists()), caller)
        paths = self.environment.get("PATH", "").split(os.pathsep)
        self.environment["PATH"] = os.pathsep.join(entry for entry in paths if Path(entry).is_absolute()
                                                   and not Path(entry).resolve().is_relative_to(self.checkout))
        self.environment["NoDefaultCurrentDirectoryInExePath"] = "1"
        for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR"):
            self.environment[name] = str(scratch)
        self.environment.pop("HOMEDRIVE", None)
        self.environment.pop("HOMEPATH", None)
        self.environment.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(scratch / "git-config"),
                                GIT_AUTHOR_DATE="2024-01-01T00:00:00+00:00",
                                GIT_COMMITTER_DATE="2024-01-01T00:00:00+00:00", GIT_TERMINAL_PROMPT="0")

    def run(self, argv, *, cwd, ceiling, category="runtime-failure"):
        remaining = self.seconds - (perf_counter_ns() - self.start) / 1_000_000_000
        if remaining <= 0:
            raise TrialFailure("timeout", "Fixture time ceiling exhausted")
        self.invocations += 1
        try:
            result = subprocess.run(argv, cwd=cwd, env=self.environment, stdin=subprocess.DEVNULL,
                                    capture_output=True, timeout=remaining, check=False)
        except subprocess.TimeoutExpired:
            raise TrialFailure("timeout", "Fixture command reached its time ceiling") from None
        except OSError:
            raise TrialFailure("environment-failure", "The trusted fixture executable could not be launched") from None
        if result.returncode:
            raise TrialFailure(category, "The trusted fixture command returned a failure")
        if len(result.stdout) > ceiling:
            raise TrialFailure("invalid-measurement", "Fixture command exceeded its output ceiling")
        return result.stdout

    def prepare_software(self, root, case, data, arm):
        git = trusted_command("git", self.checkout)
        if git is None:
            raise TrialFailure("missing-dependency", "Install Git to materialize the software starter")
        baseline, fixed = eval_tasks.sources(case["id"])
        source = root / "solution.py"
        source.write_bytes(baseline.encode())
        (root / "input.json").write_bytes(manifest.raw(data))

        def command(*argv):
            self.git_invocations += 1
            return self.run([git, "-c", "core.autocrlf=false", "-c", "core.hooksPath=.git/aek-no-hooks",
                             "-c", "user.name=AEK Fixture", "-c", "user.email=aek@example.invalid",
                             "-c", "commit.gpgsign=false", *argv],
                            cwd=root, ceiling=case["artifact_bytes"], category="setup-failure")

        version = command("--version").decode().strip()
        command("init", "-q", "--template=", "--object-format=sha1", "--initial-branch=fixture")
        command("add", "--", "input.json", "solution.py")
        command("commit", "-qm", "Evaluation starter")
        initial = command("rev-parse", "HEAD").decode().strip()
        if initial != initial_revision(data, baseline):
            raise TrialFailure("setup-failure", "Git starter differs from its pinned revision")
        delta, final = None, initial
        if arm == "fixed":
            delta = eval_tasks.patch(case["id"], arm).encode()
            patch_file = self.scratch / "reviewed.patch"
            patch_file.write_bytes(delta)
            command("apply", "--index", "--", str(patch_file))
            if safe_input(root, "solution.py", case["artifact_bytes"]) != fixed.encode():
                raise TrialFailure("artifact-mismatch", "The recorded patch produced unexpected solution.py bytes")
            command("commit", "-qm", "Reviewed fixture fix")
            final = command("rev-parse", "HEAD").decode().strip()
            if final != revision(data, fixed, parent=initial):
                raise TrialFailure("setup-failure", "Git result differs from the package-owned patch")
        return initial, final, version, baseline, delta


def worker(argv):
    """Invoked only with a fixed package file, case and reviewed arm."""
    key, arm = argv
    _, case = manifest.selection("all", (key,))[0]
    if arm not in case["arms"]:
        raise Error("Unknown built-in fixture arm")
    root = Path.cwd()
    data = json.loads(safe_input(root, "input.json", case["artifact_bytes"]))
    if case["native"]:
        value = software_worker(root, case, arm, data)
    elif case["level"] == 3:
        value = eval_tasks.execute(key, arm, data)
    else:
        value = eval_components.CASES[key](root, arm)
    print(manifest.raw(value).decode())


def trial(suite, case, arm, seed, run_number, timeout):
    data = manifest.fixture(case, seed)
    input_bytes = manifest.raw(data)
    hardware = environment()
    initial = final = None
    evidence = {"input.json": input_bytes}
    out = None
    executed_source_sha256 = None
    started = perf_counter_ns()
    with TemporaryDirectory(prefix="aek-eval-") as path:
        root = Path(path)
        execute = Execution(root, timeout)
        try:
            if hardware["os"] not in {"windows", "linux"}:
                raise TrialFailure("unsupported-os", "Evaluation fixtures currently target Windows and Linux")
            if any((parent / ".git").exists() or (parent / ".aek/project.toml").exists()
                   for parent in root.resolve().parents):
                raise TrialFailure("setup-failure", "Choose a temporary directory outside active project checkouts")
            workspace = root / "fixture"
            workspace.mkdir(mode=0o700)
            (workspace / "input.json").write_bytes(input_bytes)
            if case["native"]:
                initial, final, git, starter, delta = execute.prepare_software(workspace, case, data, arm)
                hardware["dependencies"]["git"] = git
                evidence["solution.py"] = starter.encode()
                if delta:
                    evidence["solution.patch"] = delta
            package = str(Path(__file__).resolve().parents[1])
            raw = execute.run([sys.executable, "-I", "-B", "-S", "-c", BOOTSTRAP, package, case["id"], arm],
                              cwd=workspace, ceiling=case["artifact_bytes"])
            output = json.loads(raw)
            if case["native"]:
                if failure := output.get("source_failure"):
                    raise TrialFailure(failure, SOURCE_FAILURES[failure])
                source = software_source(workspace, case, arm)
                source_sha256 = hash_bytes(source)
                if output["source_sha256"] != source_sha256:
                    raise TrialFailure("artifact-mismatch", "The executed source hash differs from the checkout")
                evidence["executed-solution.py"] = source
                executed_source_sha256 = source_sha256
                output = output["output"]
            evidence["output.json"] = manifest.raw(output)
            out = output
            status, reason = "executed", None
        except TrialFailure as exc:
            status, reason = exc.status, str(exc)
        except (OSError, ValueError, UnicodeError):
            status, reason = "invalid-measurement", "The fixture could not produce a validated artifact"
    duration = elapsed(started)
    verified_at = perf_counter_ns()
    checks, mismatches = {}, None
    if status == "executed":
        checks, mismatches = eval_oracles.independently_verify(case["id"], data, out)
        status = "verified" if checks and all(checks.values()) else "incorrect-output"
        if status != "verified":
            reason = "The independent reference rejected at least one criterion"
    verification = elapsed(verified_at) if checks else None
    resources = {
        "duration_ms": duration, "verification_ms": verification,
        "observed_runner_commands": execute.invocations, "git_setup_commands": execute.git_invocations,
        "context_tokens_estimate": out.get("context_tokens_estimate") if isinstance(out, dict) else None,
        "context_bytes": out.get("context_bytes") if isinstance(out, dict) else None,
        "provider_reported_tokens": None, "tool_calls": None, "retries": 0, "specialist_handoffs": 0,
        "external_requests": 0, "model_calls": 0, "live_notion_writes": 0,
    }
    return {
        "case": case["id"], "case_version": case["version"], "suite": suite["id"], "suite_version": suite["version"],
        "case_digest": manifest.fingerprint(case), "arm": arm, "seed": seed, "attempt": run_number,
        "level": case["level"], "domain": case["domain"], "evidence_class": manifest.LEVEL_NAMES[case["level"]],
        "aek_version": project_upgrade.release(), "initial_commit": initial, "final_commit": final,
        **({"executed_source_sha256": executed_source_sha256} if case["native"] else {}),
        "environment": hardware, "reference_hashes": manifest.protocol(case),
        "metrics": resources, "limits": {"timeout_seconds": timeout, "artifact_bytes": case["artifact_bytes"]},
        "artifacts": {name: {"sha256": hash_bytes(blob), "bytes": len(blob)} for name, blob in evidence.items()},
        "status": status, "reason": reason, "verification": {"criteria": checks, "numerical_mismatches": mismatches},
        "fixture_visibility": case["visibility"], "limitations": case["limitations"],
        "verification_method": "package-owned independent oracle",
        "reproduce": ["aek", "eval", "run", "--suite", suite["id"], "--case", case["id"], "--arm", arm,
                      "--seed", str(seed), "--timeout", str(timeout)],
    }, evidence
