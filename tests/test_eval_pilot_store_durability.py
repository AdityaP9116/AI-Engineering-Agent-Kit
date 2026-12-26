"""Exercise genuine offline pilot approval at the SQLite commit boundary."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aek import eval_pilot_git as git
from aek import eval_pilot_spec as spec
from aek import eval_pilots as pilot
from aek.core import Error, Store

# Deliberate process death before Store can clean up, or after commit but
# before any response. No native process, model, or credential is used.
WRITER = """
import json, os, sys
from pathlib import Path
from aek import eval_pilot_spec as spec, eval_pilots as pilot
from aek.core import Error, Store
root, mode, task, cfg, digest = sys.argv[1:]
task = json.loads(task)
spec.catalog = lambda: {task['id']: task}
with Store(Path(root)).transaction() as conn:
    approved = pilot.approval(json.loads(cfg), conn, 'fixture', None, digest)
    assert approved['state'] == 'simulated-plan'
    if mode == 'pre-commit':
        os._exit(71)
os._exit(72)
"""

# An independent reader process uses the public SQLite client, not the
# writer's objects, Return value, or an AEK in-memory test double.
READER = """
import json, sqlite3, sys
from pathlib import Path
with sqlite3.connect(Path(sys.argv[1]).as_uri() + '?mode=ro', uri=True) as conn:
    print(json.dumps([(kind, key, json.loads(data)) for kind, key, data in
          conn.execute('SELECT kind, id, data FROM records ORDER BY kind, id')]))
"""


class PilotApprovalDurability(unittest.TestCase):
    def test_interruption_at_real_store_transaction_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory)
            root = parent / "management"
            root.mkdir()
            store = Store(root, create=True)
            source = parent / "source"
            source.mkdir()
            git.git(source, "init", "--template=", "--object-format=sha1")
            (source / "candidate.py").write_text("# fixture starter\n", encoding="utf-8")
            git.git(source, "add", ".")
            tree = git.git(source, "write-tree").decode().strip()
            revision = (
                git.git(
                    source,
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=fixture@example.com",
                    "commit-tree",
                    tree,
                    data=b"fixture base\n",
                )
                .decode()
                .strip()
            )
            git.git(source, "update-ref", "HEAD", revision)
            task = spec.case("armscan-reverse-resume") | {
                "revision": revision,
                "scope": ["candidate.py"],
            }
            cfg = {"project": {"id": "test-study", "providers": ["codex"]}}
            controls = {
                "environment": "local",
                "host": "codex",
                "host_version": "fixture-host",
                "model": "fixture-model",
                "effort": "medium",
                "seed": 31,
                "repeat": 0,
                "study": "single",
                "timeout_seconds": 60,
                "max_turns": 5,
                "permission_profile": "fixture",
                "network_profile": "offline",
                "resource_use": "none",
                "hardware": "fixture",
                "toolchain": "fixture",
                "grader_sha256": "2" * 64,
                "grader_isolation": "fixture",
                "retention": "fixture",
                "cleanup": "fixture",
                "evidence_class": "simulated",
                "common_host_sha256": "1" * 64,
            }
            with (
                patch.object(spec, "catalog", return_value={task["id"]: task}),
                store.transaction() as conn,
            ):
                pilot.prepare(
                    root,
                    cfg,
                    conn,
                    "fixture",
                    task["id"],
                    "a",
                    controls,
                    str(source),
                    str(parent / "checkout"),
                )
                preview = pilot.approval(cfg, conn, "fixture", None)
            writer = parent / "writer.py"
            writer.write_text(WRITER, encoding="utf-8")
            reader = parent / "reader.py"
            reader.write_text(READER, encoding="utf-8")

            def read():
                out = subprocess.check_output(
                    [sys.executable, "-I", str(reader), str(store.path)], timeout=15
                )
                return json.loads(out)

            def kill_writer(mode, expected_returncode):
                out = subprocess.run(
                    [
                        sys.executable,
                        str(writer),
                        str(root),
                        mode,
                        json.dumps(task),
                        json.dumps(cfg),
                        preview["digest"],
                    ],
                    check=False,
                    capture_output=True,
                    timeout=15,
                    env=os.environ | {"PYTHONPATH": str(Path(pilot.__file__).resolve().parents[1])},
                )
                self.assertEqual(out.returncode, expected_returncode, out.stderr.decode())
                self.assertEqual(out.stdout, b"")

            before = read()
            self.assertEqual([row[:2] for row in before], [[pilot.PREP, "fixture"]])
            kill_writer("pre-commit", 71)
            self.assertEqual(read(), before)
            kill_writer("post-commit", 72)
            after = read()
            committed = [row[2] for row in after if row[:2] == [pilot.PLAN, "fixture"]]
            self.assertEqual([row for row in after if row[0] != pilot.PLAN], before)
            self.assertEqual(len(committed), 1)
            with store.transaction(write=False) as conn:
                self.assertEqual(pilot.plan_for(conn, "fixture"), committed[0])
            self.assertEqual(committed[0]["digest"], preview["digest"])
            self.assertEqual(committed[0]["state"], "simulated-plan")
            self.assertEqual(committed[0]["preparation"]["task"]["revision"], revision)
            self.assertEqual(committed[0]["model_calls"], 0)
            # Existing approval seam rejects duplicate writes; it is not a receipt retry API.
            with (
                patch.object(spec, "catalog", return_value={task["id"]: task}),
                self.assertRaisesRegex(Error, "already exists"),
                store.transaction() as conn,
            ):
                pilot.approval(cfg, conn, "fixture", None, preview["digest"])
            self.assertEqual(read(), after)
