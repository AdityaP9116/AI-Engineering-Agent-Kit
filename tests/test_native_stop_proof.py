import hashlib
import json
import subprocess
import sys

import pytest

from aek import native_stop_proof as proof
from aek.core import Error
from aek.workspace import digest

pytestmark = pytest.mark.skipif(sys.platform != "linux" or not proof.OPENSSL.is_file(),
                               reason="Linux system OpenSSL is required for the model-free key test")


@pytest.fixture
def case(tmp_path, monkeypatch):
    # Unit tests exercise actual Ed25519, not the host-ownership deployment gate.
    # The cloud sandbox presents system package files as owned by its mapped UID.
    monkeypatch.setattr(proof, "_assert_host_verifier", lambda: None)
    def openssl(*args):
        return subprocess.run([str(proof.OPENSSL), *args], cwd=tmp_path, check=True,
                              capture_output=True, timeout=5).stdout
    openssl("genpkey", "-algorithm", "ED25519", "-out", "private.pem")
    der = openssl("pkey", "-in", "private.pem", "-pubout", "-outform", "DER")
    broker = hashlib.sha256(der).hexdigest()
    lease = {"id": digest("lease"), "reserved_ns": 10, "deadline_ns": 20, "binding": {
        "intent": {"launch_id": digest("launch"), "attempt": 1},
        "boot_sha256": digest("original-boot"),
        "manifest": {"scope_sha256": digest("original-retained-scope"), "broker_sha256": broker},
    }}
    receipt = {
        "challenge_sha256": digest("fresh challenge"), "kind": "original-retained-scope-empty",
        "lease_id": lease["id"], "launch_id": lease["binding"]["intent"]["launch_id"], "attempt": 1,
        "broker_sha256": broker, "scope_sha256": lease["binding"]["manifest"]["scope_sha256"],
        "boot_sha256": lease["binding"]["boot_sha256"], "generation": 42, "populated_ns": 11,
        "admissions_closed_ns": 22, "empty_ns": 24, "known_workers_exited": True,
    }
    def sign(payload):
        (tmp_path / "message").write_bytes(
            proof.DOMAIN + json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii"))
        return openssl("pkeyutl", "-sign", "-inkey", "private.pem", "-rawin", "-in", "message").hex()
    return lease, receipt, der, sign


def test_fresh_lookups_keep_same_late_failure_only_tombstone(case):
    lease, receipt, der, sign = case
    def verify(r):
        return proof.verify_lookup(lease, r["challenge_sha256"], der, r, sign(r))
    late = verify(receipt)
    repeated = verify(receipt | {"challenge_sha256": digest("second fresh challenge")})
    assert repeated == late
    assert late.outcome == "failed" and late.scope_state == "original-retained-scope-empty"
    assert late.generation == 42 and receipt["empty_ns"] > lease["deadline_ns"]


@pytest.mark.parametrize(("field", "bad"), [
    ("kind", "scope-missing"), ("kind", "scope-replaced"), ("known_workers_exited", False),
    ("known_workers_exited", 1), ("boot_sha256", digest("later-boot")),
    ("scope_sha256", digest("other scope")), ("lease_id", digest("other lease")),
    ("launch_id", digest("other launch")), ("attempt", True), ("attempt", 2),
    ("generation", True), ("generation", 0), ("populated_ns", 9),
    ("admissions_closed_ns", 25), ("empty_ns", 22),
])
def test_even_signed_nonconclusive_or_foreign_evidence_refused(case, field, bad):
    lease, receipt, der, sign = case
    observed = receipt | {field: bad}
    with pytest.raises(Error):
        proof.verify_lookup(lease, receipt["challenge_sha256"], der, observed, sign(observed))


def test_wrong_challenge_or_tampered_or_wrong_key_refused(case):
    lease, receipt, der, sign = case
    signature = sign(receipt)
    with pytest.raises(Error, match="current challenge"):
        proof.verify_lookup(lease, digest("other challenge"), der, receipt, signature)
    with pytest.raises(Error, match="signature did not verify"):
        proof.verify_lookup(lease, receipt["challenge_sha256"], der,
                            receipt | {"generation": 43}, signature)
    with pytest.raises(Error, match="not bound"):
        proof.verify_lookup(lease, receipt["challenge_sha256"], der[:-1] + bytes([der[-1] ^ 1]),
                            receipt, signature)



def test_verification_cannot_use_a_user_owned_replacement(tmp_path, monkeypatch):
    replacement = tmp_path / "not-system-openssl"
    replacement.write_bytes(b"not a trusted verifier")
    replacement.chmod(0o777)
    monkeypatch.setattr(proof, "OPENSSL", replacement)
    with pytest.raises(Error, match="host ED25519 verifier unavailable"):
        proof._verify(b"key", b"signature", b"message")


def test_tombstone_hash_comes_from_signed_copy_when_input_mutates(case, monkeypatch):
    lease, receipt, der, sign = case
    expected = digest({k:v for k,v in receipt.items() if k != "challenge_sha256"})
    signature = sign(receipt)
    actual = proof._verify
    def during_verify(*args):
        receipt["generation"] = 98
        receipt["populated_ns"] = 15
        return actual(*args)
    monkeypatch.setattr(proof, "_verify", during_verify)
    verified = proof.verify_lookup(lease, receipt["challenge_sha256"], der, receipt, signature)
    assert verified.generation == 42 and verified.populated_ns == 11
    assert verified.tombstone_sha256 == expected
