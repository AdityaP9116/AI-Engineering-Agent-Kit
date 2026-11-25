import hashlib

from aek import eval_workflow_fixture as workflow


def test_adaptive_workflow_respects_public_complexity_and_fixture_controls():
    report = workflow.run()
    assert report["evidence"] == "synthetic"
    assert report["totals"] == {
        "lightweight": {"fixture_eligible": 1, "action_count": 28},
        "balanced": {"fixture_eligible": 3, "action_count": 42},
        "comprehensive": {"fixture_eligible": 6, "action_count": 56},
        "adaptive": {"fixture_eligible": 5, "action_count": 40},
    }
    faulty = report["workflows"][-1]["profiles"]
    assert all(not result["fixture_grade"] and not result["fixture_eligible"]
               for result in faulty.values())
    hidden = report["workflows"][-2]
    assert hidden["adaptive"]["missing_checks"] == ["interface-contract"]
    assert hidden["profiles"]["comprehensive"]["fixture_eligible"]


def test_fixture_exact_reuse_keeps_context_and_independent_checks():
    context = workflow.run()["context"]
    assert context["same_ordered_responses"] is True
    assert context["baseline"]["retrieved"] == {
        "source": 5, "index": 3, "skill": 2, "documentation": 2, "verification": 4,
    }
    assert context["reuse"]["reused"] == {
        "source": 1, "index": 1, "skill": 1, "documentation": 1, "verification": 1,
    }
    assert context["reuse"]["retrieved"]["verification"] == 3
    assert context["protected_fresh_checks"] == 2


def test_request_key_binds_content_revision_scope_and_parameters():
    source = workflow._requests()[0]
    real_digest = hashlib.sha256(source.result).hexdigest()
    assert source.key()[-1] == real_digest
    different = [item for item in workflow._requests()[2:5]]
    assert len({source.key(), *(item.key() for item in different)}) == 4
