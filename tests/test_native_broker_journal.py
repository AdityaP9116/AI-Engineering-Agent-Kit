import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_scheduler import sha

from aek import native_dispatch as nd
from aek import native_readonly as nr
from aek.core import Error, Store, put, required
from aek.native_broker_journal import Journal
from aek.workspace import digest

pytestmark = pytest.mark.skipif(os.name != "posix", reason="Private Unix broker state files")


@pytest.fixture
def provision(tmp_path, monkeypatch):
    monkeypatch.setattr(nr, "_clock", lambda: (sha("boot"), 401))
    root = tmp_path / "project"
    root.mkdir()
    directory = tmp_path / "external-broker"
    directory.mkdir(mode=0o700)
    b = {
        "graph": "graph", "node": "worker", "project": "project",
        "checkout_sha256": sha("checkout"), "source_sha256": sha("source"),
        "approval_sha256": sha("approval"), "boot_sha256": sha("boot"),
        "intent": {"worker": "worker", "attempt": 1, "launch_id": sha("launch")},
        "manifest": {"executable_sha256": nd.EXECUTABLE_SHA256, "profile_sha256": nd.PROFILE_SHA256,
                     "broker_sha256": sha("trusted"), "scope_sha256": sha("scope"),
                     "deadline_seconds": 5},
    }
    lease = {"binding": b, "id": digest([nd.KIND, b]),
             "reserved_ns": 399, "deadline_ns": 5_000_000_399}
    j = Journal(directory, root, sha("trusted"), bootstrap=True)
    return root, directory, lease, j


def test_restart_and_store_snapshot_restore_cannot_repeat_external_step(provision):
    root, path, lease, j = provision
    store = Store(root, create=True)
    with store.transaction() as conn:
        put(conn, nd.KIND, lease["id"], lease | {"state": nd.PENDING})
    baseline = store.path.read_bytes()
    generation = j.reserve(lease, "lead")
    assert j.spend(lease, generation, "launch") == "launch-spent"
    assert j.spend(lease, generation, "initialize") == "initialize-spent"
    with store.transaction() as conn:
        put(conn, nd.KIND, lease["id"], lease | {"state": nd.INITIALIZE_SPENT}, replace=True)
    store.path.write_bytes(baseline)
    with Store(root).transaction(write=False) as conn:
        assert required(conn, nd.KIND, lease["id"])["state"] == nd.PENDING
    reopened = Journal(path, root, sha("trusted"))
    assert reopened.reserve(lease, "lead") == generation
    for step in ("launch", "initialize"):
        with pytest.raises(Error, match="already spent"):
            reopened.spend(lease, generation, step)


def test_ambiguous_admission_cannot_rebind_scope_or_boot(provision):
    _, _, lease, broker = provision
    gen = broker.reserve(lease, "lead")
    with pytest.raises(Error, match="out of order"):
        broker.spend(lease, gen, "initialize")
    b = lease["binding"] | {"manifest": lease["binding"]["manifest"] | {
        "scope_sha256": sha("other scope")}, "boot_sha256": sha("other boot")}
    rebinding = lease | {"id": digest([nd.KIND, b]), "binding": b}
    with pytest.raises(Error, match="cannot change"):
        broker.reserve(rebinding, "lead")
    with pytest.raises(Error, match="stale"):
        broker.spend(lease, gen + 1, "launch")
    assert broker.spend(lease, gen, "launch") == "launch-spent"


def test_two_fresh_broker_processes_spend_at_most_once(provision):
    root, path, lease, broker = provision
    payload = json.dumps(lease)
    generation = broker.reserve(lease, "lead")
    script = """import json,sys
from pathlib import Path
from aek.core import Error
from aek.native_broker_journal import Journal
from aek import native_readonly as nr
d,p,broker,lease,g=sys.argv[1:]
nr._clock=lambda:(json.loads(lease)["binding"]["boot_sha256"],401)
try:
    Journal(Path(d),Path(p),broker).spend(json.loads(lease),int(g),'launch')
except Error:
    sys.exit(20)
"""
    env = os.environ | {"PYTHONPATH": str(Path(nd.__file__).resolve().parents[1])}
    arg = [sys.executable, "-c", script, str(path), str(root), sha("trusted"),
           payload, str(generation)]
    a = subprocess.Popen(arg, env=env)
    b = subprocess.Popen(arg, env=env)
    assert sorted((a.wait(timeout=8), b.wait(timeout=8))) == [0, 20]


def test_wrong_broker_missing_file_and_scope_reuse_fail_closed(provision):
    root, path, lease, broker = provision
    broker.reserve(lease, "lead")
    with pytest.raises(Error, match="key identity"):
        Journal(path, root, sha("other"))
    with pytest.raises(Error, match="fresh explicit path"):
        Journal(path, root, sha("trusted"), bootstrap=True)
    with pytest.raises(Error, match="outside"):
        Journal(root, root, sha("trusted"), bootstrap=True)
    b = lease["binding"] | {"graph": "new-graph"}
    new = lease | {"binding": b, "id": digest([nd.KIND, b])}
    with pytest.raises(Error, match="Original graph still owns"):
        broker.reserve(new, "specialist-a")
    moved = path.parent / "backup-of-broker"
    shutil.move(broker.path, moved)
    with pytest.raises(Error, match="unavailable"):
        Journal(path, root, sha("trusted"))



def test_journal_missing_after_bootstrap_cannot_reset_admissions(provision):
    root, path, lease, broker = provision
    gen = broker.reserve(lease, "lead")
    broker.spend(lease, gen, "launch")
    broker.path.rename(path.parent / "detached-before-recovery")
    with pytest.raises(Error, match="fresh explicit path"):
        Journal(path, root, sha("trusted"), bootstrap=True)


@pytest.mark.parametrize(("boot", "clock"), [("previous-boot", 401), ("boot", 398),
                                             ("boot", 5_000_000_399)])
def test_broker_clock_revalidation_refuses_old_lease(provision, monkeypatch, boot, clock):
    _, _, lease, broker = provision
    gen = broker.reserve(lease, "lead")
    monkeypatch.setattr(nr, "_clock", lambda: (sha(boot), clock))
    assert broker.reserve(lease, "lead") == gen  # read of old ownership does not authorize a send
    with pytest.raises(Error, match="boot or monotonic deadline"):
        broker.spend(lease, gen, "launch")



def test_host_capacity_cannot_be_double_spent_by_slot_or_worker(provision):
    _, _, lease, broker = provision
    gen = broker.reserve(lease, "lead")
    assert broker.spend(lease, gen, "launch") == "launch-spent"
    b = lease["binding"]
    def another(node, worker):
        changed = b | {"node": node, "intent": b["intent"] | {
            "worker": worker, "launch_id": sha(node)}, "manifest": b["manifest"] | {
            "scope_sha256": sha(node + "-scope")}}
        return lease | {"id": digest([nd.KIND, changed]), "binding": changed}
    a = another("second", "other")
    with pytest.raises(Error, match="rejected or could not commit"):
        broker.reserve(a, "lead")
    assert broker.reserve(a, "specialist-a") == gen + 1
    with pytest.raises(Error, match="rejected or could not commit"):
        broker.reserve(another("third", "other"), "specialist-b")
    with pytest.raises(Error, match="approved fixed executor slot"):
        broker.reserve(another("third", "unassigned"), "specialist-c")
