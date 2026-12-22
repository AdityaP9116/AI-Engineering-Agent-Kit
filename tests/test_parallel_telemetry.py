"""Task-local report separates imported native metadata from local review."""

import pytest

from aek import coordination, knowledge, orchestration_outcomes, workflow
from aek.core import Store, put, settings
from aek.installation import init


@pytest.fixture
def project(tmp_path):
    init(tmp_path)
    return tmp_path


def test_no_native_usage_is_unknown_not_zero(project):
    cfg = settings(project)
    with Store(project).transaction() as conn:
        workflow.create(conn, "parent", "Collect evidence", ["Verified"], {})
        result = orchestration_outcomes.task_activity(project, cfg, conn, "parent")
    evidence = result["native_evidence"]
    assert evidence["native_identity_verification"] == "unavailable"
    assert evidence["coverage"]["assignments"] == 0
    assert evidence["reported_task_counters"] == dict.fromkeys(orchestration_outcomes.NATIVE_COUNTERS)
    assert evidence["observations_per_metric"] == {}


def test_report_checks_all_task_receipts_without_authenticating_identity(project):
    cfg = settings(project)
    with Store(project).transaction() as conn:
        for task in ("parent", "other"):
            workflow.create(conn, task, "Collect evidence", ["Verified"], {})

        for assignment, task in (("attested", "parent"), ("measured", "parent"), ("wrong", "parent"),
                                 ("partial", "parent"), ("unrelated", "other")):
            state = {"execution": "Synthetic operator statement", "state": "execution-confirmed"}
            if assignment == "attested":
                state |= {"state": "verified", "review_result": {
                    "reviewer": "fixture", "repository_verification": {"approved_commit": "synthetic"},
                }}
            put(conn, coordination.KIND, assignment, {
                "id": assignment, "project": cfg["project"]["id"], "task_id": task,
                "provider": "codex", "model": "gpt-5", **state,
            })

        def receipt(event, assignment, *, task="parent", origin="native-reported",
                    provider="openai", model="gpt-5", **metrics):
            data = {"source": "git:fixture.json", "provider": provider, "measurement": {
                "event": event, "origin": origin, "aggregation": "session-final",
                "task": task, "assignment": assignment, "session": event, "model": model,
            }, **metrics}
            knowledge.usage(conn, event, data, root=project, cfg=cfg)

        receipt("measured", "measured", input_tokens=7, tool_calls=0)
        receipt("wrong-model", "wrong", model="gpt-4", input_tokens=5)
        receipt("wrong-provider", "wrong", provider="anthropic", input_tokens=3)
        receipt("missing-model", "partial", model=None, input_tokens=2)
        receipt("other-task", "unrelated", task="other", input_tokens=1000)
        receipt("operator", "attested", origin="operator-attested", output_tokens=2000)
        # The task's raw observation view shows only 20 newest receipts. Coverage
        # must count the older assignment-linked record too.
        for index in range(22):
            receipt(f"parent-{index}", None, input_tokens=1)
        result = orchestration_outcomes.task_activity(project, cfg, conn, "parent")

    evidence = result["native_evidence"]
    assert result["usage"]["observations_omitted"] > 0
    assert evidence["native_identity_verification"] == "unavailable"
    assert all(row["native_session"] is None for row in result["assignments"])
    assert evidence["coverage"]["assignments"] == 4
    assert evidence["coverage"]["operator_attested"] == 4
    assert evidence["coverage"]["reviewed"] == evidence["coverage"]["recorded_repository_verification"] == 1
    assert evidence["coverage"]["with_matching_receipts"] == 1
    assert evidence["coverage"]["with_mismatched_receipts"] == 1
    assert evidence["coverage"]["with_incomplete_receipts"] == 1
    assert evidence["assignments"]["attested"]["matching_receipts"] == 0
    assert evidence["assignments"]["wrong"]["mismatched_receipts"] == 2
    assert evidence["assignments"]["partial"]["incomplete_receipts"] == 1
    assert evidence["assignments"]["measured"]["counters_present"] == ["input_tokens", "tool_calls"]
    assert evidence["coverage"]["with_reported_counters"] == {
        "input_tokens": 1, "output_tokens": 0, "cached_input_tokens": 0, "total_tokens": 0, "tool_calls": 1,
    }
    assert evidence["reported_task_counters"] == {
        "input_tokens": 39, "output_tokens": None, "cached_input_tokens": None,
        "total_tokens": None, "tool_calls": 0,
    }
