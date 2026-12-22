"""Private namespace entrypoint for zero-turn pinned metadata/schema evidence."""
import json
import os
import runpy
import sys

FEATURES = ("shell_tool", "apps", "plugins", "hooks", "browser_use", "in_app_browser",
            "image_generation", "multi_agent", "multi_agent_v2")

if __name__ == "__main__":
    boundary = runpy.run_path("/worker.py")["boundary"]
    mode, decoy, net, pid = sys.argv[1:5]
    checks = boundary(decoy, net, pid)
    print(json.dumps({"boundary": checks}, sort_keys=True), flush=True)
    if not all(checks.values()):
        raise SystemExit(3)
    os.mkdir("/tmp/home")
    os.mkdir("/tmp/codex")
    env = {"PATH": "/usr/bin:/bin", "HOME": "/tmp/home", "CODEX_HOME": "/tmp/codex"}
    if mode == "schema":
        os.execve("/codex", ["/codex", "app-server", "generate-json-schema", "--out", "/out"], env)
    if mode == "metadata":
        flags = [item for feature in FEATURES for item in ("--disable", feature)]
        os.execve("/codex", ["/codex", *flags, "app-server", "--listen", "stdio://"], env)
    raise SystemExit(2)
