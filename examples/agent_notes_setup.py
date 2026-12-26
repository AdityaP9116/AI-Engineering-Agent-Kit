"""Make a throwaway project where two agents can try agent notes. It starts no agent and uses no network.

Run it with the Python that has AEK installed: python examples/agent_notes_setup.py NEW_FOLDER
"""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

TASK = "parse-minutes"
CODE = 'def seconds(text):\n    """Turn text such as "2m" into seconds."""\n    return 0\n'
TEST = """import sys
sys.path.insert(0, "src")
from duration import seconds
assert seconds("2m") == 120 and seconds("90m") == 5400
print("2 cases passed")
"""
HANDOFF = """Make the minutes parser work.

**Goal:** seconds("2m") returns 120, and any whole number of minutes works
**Changed:** none
**Proven:** nothing yet
**Not proven:** the function returns 0 for everything
**Settled:** only whole minutes count
**Still open:** what an empty text should do. Ask the lead before you decide
**Next step:** edit src/duration.py in your own copy
"""


def run(folder, *args, text=None):
    done = subprocess.run(args, check=False, cwd=folder, input=text, capture_output=True, text=True,
                          encoding="utf-8")
    if done.returncode:
        sys.exit(f"{' '.join(args[:4])} failed: {done.stderr}")
    return done.stdout


def main():
    if len(sys.argv) != 2 or Path(sys.argv[1]).exists():
        sys.exit(__doc__)
    base = Path(sys.argv[1]).resolve()
    repo, copy, vault = base / "project", base / "builder-1", base / "vault"
    (repo / "src").mkdir(parents=True)
    aek = [sys.executable, "-m", "aek"]  # Windows may block the unsigned aek.exe that an install creates

    def tell(*args, data=None, text=None):
        extra = ("--data", "-") if data is not None else ()
        return json.loads(run(repo, *aek, *args, *extra, text=json.dumps(data) if data is not None else text))

    run(repo, "git", "init", "-q", "-b", "main")
    run(repo, "git", "config", "user.name", "Throwaway")
    run(repo, "git", "config", "user.email", "throwaway@example.com")
    tell("init", "--id", "notes-check")
    (repo / "src/duration.py").write_text(CODE, encoding="utf-8")
    (repo / "check.py").write_text(TEST, encoding="utf-8")
    run(repo, "git", "add", ".")
    run(repo, "git", "commit", "-qm", "Start")
    run(repo, "git", "worktree", "add", "-q", "-b", "builder-1", str(copy))

    tell("workflow", "start", TASK, "--objective", "Parse minutes", "--criterion", "Whole minutes work")
    tell("workflow", "step", TASK, "understand", data={"scope": "src/duration.py"})
    tell("workflow", "step", TASK, "diagnose", data={
        "observation": "Every input gives 0", "hypothesis": "The function was never written",
        "experiment": "Read the file", "result": "It returns 0", "evidence": "src/duration.py"})
    tell("workflow", "step", TASK, "plan", data={"steps": ["Parse whole minutes"]})
    digest = tell("workflow", "approve", TASK)["digest"]
    tell("workflow", "approve", TASK, "--approve", digest, "--approved-by", "Throwaway set-up")
    test = {"command": [sys.executable, "check.py"], "expect": "2 cases passed", "locked": ["check.py"]}
    digest = tell("check", "set", TASK, data=test)["digest"]
    tell("check", "set", TASK, "--approve", digest, "--approved-by", "Throwaway set-up", data=test)
    tell("vault", "set", str(vault))
    lead = tell("agent", "join", TASK, "--seat", "lead")["you"]
    shown = f'& "{aek[0]}" -m aek' if os.name == "nt" else shlex.join(aek)  # PowerShell, or a POSIX shell
    head = run(repo, "git", "rev-parse", "HEAD").strip()
    note = tell("note", "send", "handoff", "--to", "builder-1", "--commit", head, "--as", lead, text=HANDOFF)
    print(json.dumps({
        "main_checkout": str(repo), "builder_copy": str(copy), "vault": str(vault), "lead": lead,
        "handoff": note["id"], "aek": shown,
        "builder_starts_with": f"{shown} agent join {TASK} --seat builder-1",
    }, indent=2))


if __name__ == "__main__":
    main()
