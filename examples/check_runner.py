"""Show AEK refusing a broken change that arrives with "tests passed". Uses a temporary project."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

BROKEN = "def seconds(text):\n    return int(text[:-1])\n"
FIXED = "def seconds(text):\n    return int(text[:-1]) * {'s': 1, 'm': 60}[text[-1]]\n"
TEST = "from duration import seconds\nassert seconds('9s') == 9\nassert seconds('90m') == 5400\nprint('2 cases passed')\n"


def main():
    with TemporaryDirectory(prefix="aek-check-demo-", ignore_cleanup_errors=True) as directory:
        root = Path(directory)

        def git(*arguments):
            identity = ("-c", "user.name=demo", "-c", "user.email=demo@example.invalid")
            subprocess.run(["git", *identity, *arguments], cwd=root, check=True, capture_output=True)

        def aek(*arguments, data=None):
            argv = [sys.executable, "-m", "aek", "--root", str(root), *arguments]
            done = subprocess.run(argv + (["--data", "-"] if data is not None else []), check=False, text=True,
                                  input=json.dumps(data) if data is not None else None, capture_output=True)
            return json.loads(done.stdout) if done.stdout else done.stderr.strip()

        def commit(code):
            (root / "duration.py").write_text(code, encoding="utf-8")
            git("add", "-A")
            git("commit", "-qm", "change")

        def plan(observation, hypothesis, experiment, result):
            aek("workflow", "step", "minutes", "diagnose", data={
                "observation": observation, "hypothesis": hypothesis, "experiment": experiment, "result": result,
                "evidence": "git:check_duration.py"})
            aek("workflow", "step", "minutes", "plan", data={
                "steps": ["Multiply by the unit"], "revision_reason": "The first attempt failed its test"})
            preview = aek("workflow", "approve", "minutes")
            aek("workflow", "approve", "minutes", "--approve", preview["digest"], "--approved-by", "you")

        def claim():
            result = aek("workflow", "step", "minutes", "verify", data={"results": {
                "90m is 5400 seconds": {"passed": True, "evidence": "Tests passed"},
            }})
            return result if isinstance(result, str) else result["history"][-1]["evidence"]["proof"]

        git("init", "-q")
        aek("init", "--id", "check-demo")
        (root / "check_duration.py").write_text(TEST, encoding="utf-8")
        aek("workflow", "start", "minutes", "--objective", "Read minutes", "--criterion", "90m is 5400 seconds")
        aek("workflow", "step", "minutes", "understand", data={"scope": "duration.py"})
        plan("90m gives 90", "The unit is ignored", "Run 90m", "90")
        commit(BROKEN)

        test = {"command": [sys.executable, "check_duration.py"], "expect": "2 cases passed",
                "locked": ["check_duration.py"]}
        preview = aek("check", "set", "minutes", data=test)
        aek("check", "set", "minutes", "--approve", preview["digest"], "--approved-by", "you", data=test)
        aek("workflow", "step", "minutes", "execute", data={"summary": "Fixed, and the tests passed"})

        print("1. The agent says the tests passed, but the code is broken.\n  ", claim())
        run = aek("check", "run", "minutes")
        print(f"2. AEK runs the approved test itself: {run['outcome']}, exit code {run['exit_code']}.")
        print("3. The agent claims it again.\n  ", claim())
        commit(FIXED)
        print("4. The agent commits a fix and claims it, without submitting it.\n  ", claim())
        aek("workflow", "step", "minutes", "rediagnose", data={"reason": "AEK's own run failed"})
        plan("AEK's run failed on 90m", "The first fix dropped the unit", "Read the fix", "It never multiplies")
        aek("workflow", "step", "minutes", "execute", data={"summary": "Multiply by the unit"})
        run = aek("check", "run", "minutes")
        print(f"5. The agent submits the fix, and AEK runs the test on it: {run['outcome']}, {run['output']['tail'].strip()}.")
        print("6. Now the claim is accepted, with its proof level.\n  ", json.dumps(claim()))


if __name__ == "__main__":
    main()
