import pytest
from test_native_dispatch import reserve, stage
from test_scheduler import planned as base_planned
from test_scheduler import project as base_project
from test_scheduler import run as base_run
from test_scheduler import sha

from aek import native_dispatch as nd
from aek.core import Error, Store, required
from aek.native_admission_bridge import dispatch_metadata
from aek.native_broker_journal import Journal

_project_fixture = pytest.fixture(name="project")(base_project.__wrapped__)
_planned_fixture = pytest.fixture(name="planned")(base_planned.__wrapped__)
_run_fixture = pytest.fixture(name="run")(base_run.__wrapped__)


def arrange(run, planned, monkeypatch):
    _, manifest, project, payload = stage(run, planned, monkeypatch)
    intent = {"node": "a"}
    lease = reserve(planned, intent, manifest, project, payload)
    external = planned.parent / (planned.name + "-trusted-journal")
    external.mkdir(mode=0o700)
    broker = Journal(external, planned, manifest["broker_sha256"], bootstrap=True)
    return manifest, project, lease, broker


@pytest.mark.parametrize("send_initialize", [False, True])
def test_restore_actual_project_store_never_reaches_same_transport(run, planned, monkeypatch,
                                                                  send_initialize):
    manifest, project, lease, broker = arrange(run, planned, monkeypatch)
    snapshot = Store(planned).path.read_bytes()
    witness = []
    def fake_transport(generation, authorize):
        witness.append(("launch", generation))
        if send_initialize:
            authorize()
            witness.append(("initialize", generation))
        raise OSError("fixed failure, never a real transport")
    with pytest.raises(Error, match="ownership remains held"):
        dispatch_metadata(planned, project, lease["id"], manifest, broker, "specialist-a", fake_transport)
    count = len(witness)
    Store(planned).path.write_bytes(snapshot)
    reopened = Journal(broker.directory, planned, manifest["broker_sha256"])
    with pytest.raises(Error, match="ownership remains held"):
        dispatch_metadata(planned, project, lease["id"], manifest, reopened, "specialist-a", fake_transport)
    assert len(witness) == count
    assert count == (2 if send_initialize else 1)


def test_broker_refuses_first_command_after_local_spend_and_no_send(run, planned, monkeypatch):
    manifest, project, lease, broker = arrange(run, planned, monkeypatch)
    original = broker.spend
    def fail_before_initialize(stored, generation, phase):
        if phase == "initialize":
            raise Error("simulated broker commit failure")
        return original(stored, generation, phase)
    monkeypatch.setattr(broker, "spend", fail_before_initialize)

    def fake_transport(_, authorize):
        try:
            authorize()
        except Error:
            # Even if a later transport swallows the first error, a result
            # cannot be reported after only one of its two commits.
            return "not valid"
        pytest.fail("command should never be sent without both durable gates")
    with pytest.raises(Error, match="ownership remains held"):
        dispatch_metadata(planned, project, lease["id"], manifest, broker, "specialist-a", fake_transport)
    with Store(planned).transaction(write=False) as conn:
        assert required(conn, nd.KIND, lease["id"])["state"] == nd.INITIALIZE_SPENT


def test_unqualified_external_profile_never_starts(run, planned, monkeypatch):
    manifest, project, lease, broker = arrange(run, planned, monkeypatch)
    with pytest.raises(Error, match="pinned"):
        dispatch_metadata(planned, project, lease["id"], manifest | {"profile_sha256": sha("wrong")},
                          broker, "specialist-a", lambda *_: pytest.fail("wrong profile reached transport"))



def test_wrong_role_and_failed_reservation_do_not_open_transport(run, planned, monkeypatch):
    manifest, project, lease, broker = arrange(run, planned, monkeypatch)
    def refuse(*_):
        return pytest.fail("failed reservation must not open transport")
    with pytest.raises(Error, match="scheduler role"):
        dispatch_metadata(planned, project, lease["id"], manifest, broker, "lead", refuse)

    def broker_failure(*_):
        raise RuntimeError("opaque-external-broker-text")
    monkeypatch.setattr(broker, "reserve", broker_failure)
    with pytest.raises(Error, match="no transport admitted") as caught:
        dispatch_metadata(planned, project, lease["id"], manifest, broker, "specialist-a", refuse)
    assert "opaque-external" not in str(caught.value)
    with Store(planned).transaction(write=False) as conn:
        assert required(conn, nd.KIND, lease["id"])["state"] == nd.PENDING
