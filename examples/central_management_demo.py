"""Compare installed local AEK wheels in a new disposable workspace."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from time import perf_counter

DIST = "ai-engineering-agent-kit"


def call(argv, root, env, accepted=(0,)):
    start = perf_counter()
    result = subprocess.run(argv, cwd=root, env=env, capture_output=True, timeout=90, check=False)
    if result.returncode not in accepted:
        raise RuntimeError(f"Exit {result.returncode}: {result.stderr.decode(errors='replace')[:300]}")
    return result.stdout, round((perf_counter() - start) * 1000)


def main():
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("baseline", type=Path)
    arguments.add_argument("current", type=Path)
    arguments.add_argument("workspace", type=Path)
    args = arguments.parse_args()
    root = args.workspace.absolute()
    root.mkdir(mode=0o700)
    binaries = root / "bin"
    tools = root / "tools"
    home = root / "management"
    env = {key: value for key, value in os.environ.items() if key.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "PATHEXT", "COMSPEC", "LANG", "LC_ALL", "WSL_DISTRO_NAME",
    }}
    user = root / "user"
    user.mkdir()
    env |= {
        "AEK_HOME": str(home), "UV_TOOL_DIR": str(tools), "UV_TOOL_BIN_DIR": str(binaries),
        "UV_CACHE_DIR": str(root / "cache"), "UV_OFFLINE": "1", "UV_PYTHON_DOWNLOADS": "never",
        "HOME": str(user), "USERPROFILE": str(user), "LOCALAPPDATA": str(user),
        "TEMP": str(root), "TMP": str(root), "TMPDIR": str(root),
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
    }
    entry = str(binaries / ("aek.exe" if os.name == "nt" else "aek"))
    executable = tools / DIST / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def install(wheel):
        call(["uv", "tool", "install", "--offline", "--python", sys._base_executable, str(wheel.resolve())], root, env)
        installed, _ = call([str(executable), "-c", f"from importlib.metadata import version; print(version('{DIST}'))"],
                            root, env)
        return installed.decode().strip()

    def aek(checkout, *commands, accepted=(0,)):
        raw, ms = call([entry, "--root", str(checkout), *commands], checkout, env, accepted)
        return json.loads(raw), ms

    def project(name):
        checkout = root / name
        checkout.mkdir()
        call(["git", "init", "-q"], checkout, env)
        call(["git", "remote", "add", "origin", f"https://example.org/aek-fixtures/{name}.git"], checkout, env)
        return checkout

    def measure(checkout, response, commands, elapsed):
        instructions = [checkout / "AGENTS.md", *checkout.glob(".agents/skills/*/SKILL.md"),
                        *checkout.glob(".claude/skills/*/SKILL.md")]
        return {"commands": commands, "created_files": sum(state == "created" for state in response["files"].values()),
                "initialization_ms": elapsed, "instruction_bytes": sum(path.stat().st_size for path in instructions),
                "private_state_bytes": (checkout / ".aek/local/state.sqlite3").stat().st_size}

    old_version = install(args.baseline)
    legacy = project("legacy-kernel")
    baseline, baseline_ms = aek(legacy, "init", "--profile", "ai-kernels", "--provider", "codex")
    baseline_measurement = measure(legacy, baseline, 1, baseline_ms)
    custom = {"AGENTS.md": b"Local workflow instructions.\n", ".mcp.json": b'{"fixture":"custom"}\n'}
    for name, content in custom.items():
        (legacy / name).write_bytes(content)
    missing = [".agents/skills/aek-context-optimization/SKILL.md", ".agents/skills/aek-scientific-evidence/SKILL.md"]
    for name in missing:
        (legacy / name).unlink()
    before_config = (legacy / ".aek/project.toml").read_bytes()
    old_preview, _ = aek(legacy, "init", "--dry-run", accepted=(1,))
    assert old_preview["files"]["AGENTS.md"] == "conflict"

    new_version = install(args.current)
    assert (legacy / ".aek/project.toml").read_bytes() == before_config
    args_config = ("config", "set", "--profile", "ai-kernels", "--provider", "codex")
    config, _ = aek(root, *args_config)
    aek(root, *args_config, "--approve", config["digest"])
    fresh = project("new-kernel")
    initial, _ = aek(fresh, "init", "--register")
    created, created_ms = aek(fresh, "init", "--register", "--approve-init", initial["digest"])
    new_measurement = measure(fresh, created, 4, created_ms)
    assert created["central_registration"]["status"] == "active"
    explanation, _ = aek(fresh, "config", "explain")
    assert explanation["effective"]["profile"] == {"value": "ai-kernels", "source": "project"}
    research = project("new-research")
    aek(research, "init", "--profile", "ml-research", "--provider", "claude", "--no-central")
    assert (research / ".claude/skills/aek-ml-experiment/SKILL.md").is_file()
    assert not (research / ".agents").exists()

    registration, _ = aek(legacy, "projects", "register", str(legacy))
    aek(legacy, "projects", "register", str(legacy), "--approve", registration["digest"])
    plan, _ = aek(legacy, "upgrade")
    assert set(plan["changes"]) == set(missing)
    crash = (
        "import os, sys\nfrom pathlib import Path\nfrom aek import project_upgrade as upgrade\n"
        "publish = upgrade._publish\n"
        "def stop_after_file(*args):\n    publish(*args)\n    os._exit(91)\n"
        "upgrade._publish = stop_after_file\nupgrade.run(Path(sys.argv[1]), 'upgrade', sys.argv[2])"
    )
    call([str(executable), "-c", crash, str(legacy), plan["digest"]], legacy, env, accepted=(91,))
    pending, _ = aek(legacy, "upgrade", "history")
    assert pending[0]["state"] == "pending"
    assert sum((legacy / name).exists() for name in missing) == 1
    done, _ = aek(legacy, "upgrade", "--approve", plan["digest"])
    for name, change in plan["changes"].items():
        assert hashlib.sha256((legacy / name).read_bytes()).hexdigest() == change["after"]
    rollback, _ = aek(legacy, "upgrade", "rollback", done["id"])
    aek(legacy, "upgrade", "rollback", done["id"], "--approve", rollback["digest"])
    assert not any((legacy / name).exists() for name in missing)
    assert all((legacy / name).read_bytes() == data for name, data in custom.items())
    moved = root / "moved-kernel"
    legacy.rename(moved)
    move, _ = aek(moved, "projects", "move", "legacy-kernel", str(moved))
    aek(moved, "projects", "move", "legacy-kernel", str(moved), "--approve", move["digest"])
    unregister, _ = aek(moved, "projects", "unregister", "legacy-kernel")
    aek(moved, "projects", "unregister", "legacy-kernel", "--approve", unregister["digest"])
    assert (moved / ".aek/local/state.sqlite3").is_file()
    assert (moved / ".aek/project.toml").read_bytes() == before_config
    registered, _ = aek(root, "projects", "list")
    assert len(registered) == 1 and registered[0]["checkout"] == str(fresh)
    packages = {version: hashlib.sha256(wheel.read_bytes()).hexdigest()
                for version, wheel in ((old_version, args.baseline), (new_version, args.current))}
    print(json.dumps({"platform": platform.system(), "baseline": old_version, "current": new_version,
                      "wheel_sha256": packages, "baseline_init": baseline_measurement, "managed_init": new_measurement,
                      "central_state_bytes": sum(path.stat().st_size for path in home.iterdir() if path.is_file()),
                      "legacy_custom_files_preserved": len(custom), "verified_upgrade_files": len(missing),
                      "recovered_process_exit": 91, "rollback_restored": True, "moved_and_unregistered": True,
                      "offline": True}, indent=2))


if __name__ == "__main__":
    main()
