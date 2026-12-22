import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_native_dispatch import reserve, stage
from test_scheduler import planned as base_planned
from test_scheduler import project as base_project
from test_scheduler import run as base_run
from test_scheduler import sha

from aek import native_fail_reconcile as end
from aek import native_readonly as nr
from aek import native_stop_proof as proof
from aek.core import Error, Store, required
from aek.native_admission_bridge import dispatch_metadata
from aek.native_broker_journal import Journal

_project_fixture = pytest.fixture(name="project")(base_project.__wrapped__)
_planned_fixture = pytest.fixture(name="planned")(base_planned.__wrapped__)
_run_fixture = pytest.fixture(name="run")(base_run.__wrapped__)

pytestmark = pytest.mark.skipif(sys.platform != "linux" or not proof.OPENSSL.is_file(),
                               reason="Linux model-free system OpenSSL required")


def setup_case(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    lab = planned.parent / (planned.name + "-keys")
    lab.mkdir(mode=0o700)
    def openssl(*args):
        return subprocess.run([str(proof.OPENSSL), *args], cwd=lab,
                              capture_output=True, check=True, timeout=4).stdout
    openssl("genpkey", "-algorithm", "ED25519", "-out", "key.pem")
    der = openssl("pkey", "-in", "key.pem", "-pubout", "-outform", "DER")
    manifest["broker_sha256"] = hashlib.sha256(der).hexdigest()
    monkeypatch.setattr(proof, "_assert_host_verifier", lambda: None)
    lease = reserve(planned, intent, manifest, project, payload)
    journal = Journal(lab, planned, manifest["broker_sha256"], bootstrap=True)
    clock = [sha("boot"), 410]
    monkeypatch.setattr(nr, "_clock", lambda: tuple(clock))

    def simulate(generation, gate):
        gate()
        return generation
    generation = dispatch_metadata(planned, project, lease["id"], manifest, journal,
                                   "specialist-a", simulate)

    def observed(nonce):
        return {
            "challenge_sha256": nonce, "kind": "original-retained-scope-empty",
            "lease_id": lease["id"], "launch_id": intent["launch_id"], "attempt": intent["attempt"],
            "broker_sha256": manifest["broker_sha256"], "scope_sha256": manifest["scope_sha256"],
            "boot_sha256": sha("boot"), "generation": generation, "populated_ns": 412,
            "admissions_closed_ns": 430, "empty_ns": 444, "known_workers_exited": True,
        }

    def sign(row):
        (lab / "message").write_bytes(proof.DOMAIN + json.dumps(
            row, sort_keys=True, separators=(",", ":"),
        ).encode("ascii"))
        return openssl("pkeyutl", "-sign", "-inkey", "key.pem", "-rawin", "-in", "message").hex()

    return project, lease["id"], der, observed, sign, clock


def scheduler_result(root):
    with Store(root).transaction(write=False) as conn:
        return required(conn, "scheduler", "graph")["nodes"]["a"]


def test_exact_signed_old_boot_proof_can_settle_stale_source_only_as_failed(run, planned, monkeypatch):
    project, key, der, observed, sign, clock = setup_case(run, planned, monkeypatch)
    (planned / "code.py").write_text("late unrelated source drift\n")
    clock[:] = [sha("new host boot"), 50_000_000_000]
    nonce = end.begin_cleanup(planned, project, key)
    row = observed(nonce)
    outcome = end.verify_then_mark_failed(planned, project, key, nonce, der, row, sign(row))
    assert outcome["outcome"] == "failed" and outcome["scope_state"] == "original-retained-scope-empty"
    slot = scheduler_result(planned)
    assert slot["state"] == "failed" and "artifact" not in slot["attempts"][-1]
    before = Store(planned).path.read_bytes()
    with pytest.raises(Error, match="unsettled"):
        end.verify_then_mark_failed(planned, project, key, nonce, der, row, sign(row))
    assert Store(planned).path.read_bytes() == before


@pytest.mark.parametrize(("key_field", "value"), [
    ("generation", 9), ("populated_ns", 409), ("known_workers_exited", False),
    ("scope_sha256", sha("fake scope")), ("kind", "missing"),
])
def test_bad_but_signed_cleanup_never_frees_slot(run, planned, monkeypatch, key_field, value):
    project, lease, der, observed, sign, _ = setup_case(run, planned, monkeypatch)
    nonce = end.begin_cleanup(planned, project, lease)
    row = observed(nonce) | {key_field: value}
    before = Store(planned).path.read_bytes()
    with pytest.raises(Error):
        end.verify_then_mark_failed(planned, project, lease, nonce, der, row, sign(row))
    assert Store(planned).path.read_bytes() == before
    assert scheduler_result(planned)["state"] == "unknown"


def test_expired_during_signature_verify_refuses_compare_and_swap(run, planned, monkeypatch):
    project, key, der, observed, sign, clock = setup_case(run, planned, monkeypatch)
    nonce = end.begin_cleanup(planned, project, key)
    with pytest.raises(Error, match="already exists"):
        end.begin_cleanup(planned, project, key)
    row = observed(nonce)
    verifier = proof.verify_lookup
    def cross_deadline(*args):
        verification = verifier(*args)
        clock[1] += end.TTL_NS
        return verification
    monkeypatch.setattr(proof, "verify_lookup", cross_deadline)
    with pytest.raises(Error, match="stale or consumed"):
        end.verify_then_mark_failed(planned, project, key, nonce, der, row, sign(row))
    assert scheduler_result(planned)["state"] == "unknown"
    assert end.begin_cleanup(planned, project, key) != nonce


def test_cleanup_started_between_launch_and_initialize_keeps_command_closed(run, planned, monkeypatch):
    intent, manifest, project, payload = stage(run, planned, monkeypatch)
    lease = reserve(planned, intent, manifest, project, payload)
    external = planned.parent / (planned.name + "-cleanup-before-init")
    external.mkdir(mode=0o700)
    journal = Journal(external, planned, manifest["broker_sha256"], bootstrap=True)
    def hook(_, authorize):
        assert end.begin_cleanup(planned, project, lease["id"])
        authorize()
        pytest.fail("initialize crossed a pending cleanup challenge")
    with pytest.raises(Error, match="ownership remains held"):
        dispatch_metadata(planned, project, lease["id"], manifest, journal, "specialist-a", hook)
    assert scheduler_result(planned)["state"] == "unknown"


def test_unsigned_mutation_during_signature_verify_cannot_rebase_time_or_tombstone(run, planned,
                                                                                monkeypatch):
    project, key, der, observed, sign, _ = setup_case(run, planned, monkeypatch)
    nonce = end.begin_cleanup(planned, project, key)
    row = observed(nonce) | {"populated_ns": 409}
    signature = sign(row)
    actual_verify = proof._verify
    def mutate_after_snapshot(*args):
        row["populated_ns"] = 413
        return actual_verify(*args)
    monkeypatch.setattr(proof, "_verify", mutate_after_snapshot)
    with pytest.raises(Error, match="original broker generation or dispatch"):
        end.verify_then_mark_failed(planned, project, key, nonce, der, row, signature)
    assert scheduler_result(planned)["state"] == "unknown"


def test_external_tombstone_only_frees_its_own_capacity(run, planned, monkeypatch):
    _project, key, der, observed, sign, clock = setup_case(run, planned, monkeypatch)
    with Store(planned).transaction(write=False) as conn:
        original = required(conn, "native-metadata-lease", key)
    key_dir = planned.parent / (planned.name + "-keys")
    broker = Journal(key_dir, planned, original["binding"]["manifest"]["broker_sha256"])
    b = original["binding"]

    def other(label):
        bound = b | {
            "node": label, "intent": b["intent"] | {"worker": "worker-" + label,
                                                     "launch_id": sha(label)},
            "manifest": b["manifest"] | {"scope_sha256": sha(label + "-scope")},
        }
        return original | {"id": end.digest(["native-metadata-lease", bound]), "binding": bound}

    sibling = other("b")
    sibling_generation = broker.reserve(sibling, "specialist-b")
    broker.spend(sibling, sibling_generation, "launch")
    generation = original["broker_generation"]
    nonce = broker.begin_retirement(original, generation)
    row = observed(nonce)
    wrong = row | {"scope_sha256": sha("b-scope")}
    with pytest.raises(Error, match="foreign"):
        broker.retire(original, generation, nonce, der, wrong, sign(wrong))
    assert broker.spend(sibling, sibling_generation, "initialize") == "initialize-spent"
    with pytest.raises(Error, match="not yet observable"):
        broker.retire(original, generation, nonce, der, row, sign(row))
    clock[1] = row["empty_ns"]
    tombstone = broker.retire(original, generation, nonce, der, row, sign(row))
    with broker._open(write=False) as conn:
        assert conn.execute(
            "SELECT state,tombstone_sha256 FROM admissions ORDER BY generation",
        ).fetchall() == [("retired", tombstone), ("initialize-spent", None)]
    with pytest.raises(Error, match="exact spent"):
        broker.retire(original, generation, nonce, der, row, sign(row))
    assert broker.reserve(original, "specialist-a") == generation
    with pytest.raises(Error, match="already spent"):
        broker.spend(original, generation, "launch")
    c = other("c")
    assert broker.reserve(c, "specialist-a") > sibling_generation
    with pytest.raises(Error, match="cannot change"):
        broker.reserve(c, "specialist-b")


def test_external_cleanup_fence_denies_new_initialize_but_keeps_capacity(run, planned, monkeypatch):
    _project, key, _, _, _, _ = setup_case(run, planned, monkeypatch)
    with Store(planned).transaction(write=False) as conn:
        lease = required(conn, "native-metadata-lease", key)
    path = planned.parent / (planned.name + "-keys")
    broker = Journal(path, planned, lease["binding"]["manifest"]["broker_sha256"])
    b = lease["binding"]
    changed = b | {"node": "other", "intent": b["intent"] | {
        "worker": "new-worker", "launch_id": sha("other")}, "manifest": b["manifest"] | {
        "scope_sha256": sha("other scope")}}
    other = lease | {"binding": changed, "id": end.digest(["native-metadata-lease", changed])}
    gen = broker.reserve(other, "specialist-b")
    broker.spend(other, gen, "launch")
    broker.begin_retirement(other, gen)
    with pytest.raises(Error, match="already spent"):
        broker.spend(other, gen, "initialize")
    with broker._open(write=False) as conn:
        assert conn.execute("SELECT state FROM admissions ORDER BY generation").fetchall() == [
            ("initialize-spent",), ("launch-spent",),
        ]


def test_positive_signature_from_the_current_but_future_clock_cannot_close_local_slot(run, planned,
                                                                                    monkeypatch):
    project, key, der, observed, sign, clock = setup_case(run, planned, monkeypatch)
    nonce = end.begin_cleanup(planned, project, key)
    row = observed(nonce)
    with pytest.raises(Error, match="not yet observable"):
        end.verify_then_mark_failed(planned, project, key, nonce, der, row, sign(row))
    assert scheduler_result(planned)["state"] == "unknown"
    clock[1] = row["empty_ns"]
    assert end.verify_then_mark_failed(planned, project, key, nonce, der, row, sign(row))[
        "outcome"
    ] == "failed"


def test_retry_requires_both_terminal_records_and_only_reopens_failed_node(run, planned, monkeypatch):
    from aek import native_reconciled_retry as retry
    project, key, der, observed, sign, clock = setup_case(run, planned, monkeypatch)
    with Store(planned).transaction(write=False) as conn:
        original = required(conn, "native-metadata-lease", key)
        sibling = required(conn, "scheduler", "graph")["nodes"]["b"]
    broker = Journal(planned.parent/(planned.name+"-keys"), planned,
                     original["binding"]["manifest"]["broker_sha256"])
    nonce = end.begin_cleanup(planned, project, key)
    row = observed(nonce)
    clock[1] = row["empty_ns"]
    end.verify_then_mark_failed(planned, project, key, nonce, der, row, sign(row))
    with pytest.raises(Error, match="has not authentically retired"):
        retry.allow_next(planned, project, key, broker)
    generation = original["broker_generation"]
    broker_nonce = broker.begin_retirement(original, generation)
    broker_row = observed(broker_nonce)
    broker.retire(original, generation, broker_nonce, der, broker_row, sign(broker_row))
    (planned/"code.py").write_text("changed = True\n")
    with pytest.raises(Error):
        retry.allow_next(planned, project, key, broker)
    (planned/"code.py").write_bytes(b"value = 1\n")
    script = """import sys
from pathlib import Path
from aek.core import Error
from aek.native_reconciled_retry import allow_next
from aek.native_broker_journal import Journal
root, project, key, path, digest = sys.argv[1:]
try:
    allow_next(Path(root), project, key, Journal(Path(path), Path(root), digest))
except Error:
    sys.exit(13)
"""
    from aek import native_dispatch
    env = os.environ | {"PYTHONPATH": str(Path(native_dispatch.__file__).resolve().parents[1])}
    args = [sys.executable, "-c", script, str(planned), project, key,
            str(broker.directory), broker.broker_sha256]
    first = subprocess.Popen(args, env=env)
    second = subprocess.Popen(args, env=env)
    assert sorted((first.wait(timeout=10), second.wait(timeout=10))) == [0, 13]
    with pytest.raises(Error, match="retry budget"):
        retry.allow_next(planned, project, key, broker)
    graph = run("scheduler","launch","graph")
    assert graph["nodes"]["b"] == sibling
    new, = graph["launched"]
    assert new["node"]=="a" and new["attempt"]==2 and new["native_retry_required"]
    generic = {name:new[name] for name in ("attempt","worker","launch_id")} | {
        "event_id":"untrusted-fake-accept","outcome":"accepted","evidence_sha256":sha("fake")}
    assert "Native-required retry" in run("scheduler","receipt","graph","a",data=generic,rc=2)
    assert run("scheduler","tick","graph",data={"from":0,"to":30})["nodes"]["a"]["state"]=="intent"
    monkeypatch.setenv(nr.FIXTURE_KEY_ENV,sha("synthetic-key"))
    unsigned = {name:new[name] for name in ("attempt","worker","launch_id")} | {
        "graph":"graph","node":"a","profile_sha256":nr.PROFILE_SHA256,
        "scope_sha256":sha("fake-scope"),"controller":"synthetic","deadline_seconds":5,
    }
    with Store(planned).transaction() as conn, pytest.raises(Error,match="synthetic fixture authority"):
        nr.bind(planned,conn,project,"graph","a",unsigned | {
            "signature":nr.fixture_signature("bind",unsigned)})
    assert new["launch_id"] != original["binding"]["intent"]["launch_id"]
    with pytest.raises(Error, match="already spent"):
        broker.spend(original, generation, "launch")
