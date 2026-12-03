import json

import pytest

from aek import knowledge, usage_observations, workflow
from aek.core import Error, Store, put, settings
from aek.installation import init


@pytest.fixture
def project(tmp_path):
    init(tmp_path)
    return tmp_path


def entry(project, conn, event, *, aggregation="delta", origin="native-reported", **overrides):
    fields = {"session", "turn", "sequence", "task", "assignment", "parent_session", "coverage",
              "cached_input_subset", "model", "reasoning"}
    measurement = {"event": event, "aggregation": aggregation, "origin": origin,
                   **{key: val for key, val in overrides.items() if key in fields}}
    data = {"source": "git:fixture.json", "provider": "openai", "measurement": measurement,
            **{key: val for key, val in overrides.items() if key not in fields}}
    return knowledge.usage(conn, event, data, root=project, cfg=settings(project))


def test_usage_snapshots_final_values_and_missing_fields(project):
    with Store(project).transaction() as conn:
        workflow.create(conn, "parent", "Collect evidence", ["Verified"], {})
        opts = {"session": "one", "task": "parent", "cached_input_subset": True}
        entry(project, conn, "snapshot", aggregation="session-snapshot", sequence=1, input_tokens=20, **opts)
        assert entry(project, conn, "snapshot", aggregation="session-snapshot", sequence=1,
                     input_tokens=20, **opts)["reused"]
        entry(project, conn, "later", aggregation="session-snapshot", sequence=2, input_tokens=25, **opts)
        with pytest.raises(Error, match="decreased"):
            entry(project, conn, "regression", aggregation="session-snapshot", sequence=3, input_tokens=24, **opts)
        with pytest.raises(Error, match="same accumulation boundary"):
            entry(project, conn, "conflict", aggregation="session-snapshot", sequence=2, input_tokens=26, **opts)
        entry(project, conn, "final", aggregation="session-final", input_tokens=30, cached_input_tokens=20,
              context_window_tokens=1000, **opts)
        entry(project, conn, "other", origin="operator-attested", task="parent", output_tokens=0)
        entry(project, conn, "unknown", aggregation="unknown", task="parent", output_tokens=90)
        knowledge.usage(conn, "legacy", {"source": "git:legacy.json", "provider": "openai", "output_tokens": 9})
        report = knowledge.usage_report(conn, root=project, cfg=settings(project), task="parent")
        assert report["known_totals"] == {"output_tokens": 9}
        observed = report["observed_usage"]
        assert observed["records"] == 5
        assert observed["by_origin"]["native-reported"]["known_totals"] == {
            "input_tokens": 30, "cached_input_tokens": 20, "uncached_input_tokens": 10,
        }
        assert observed["by_origin"]["operator-attested"]["known_totals"] == {"output_tokens": 0}
        assert observed["excluded"]["overlapping_or_unknown_rows"] == 3
        assert {item["measurement"]["model"] for item in observed["observations"]} == {None}


def test_specialist_aggregation_and_conflicting_task(project):
    cfg = settings(project)
    with Store(project).transaction() as conn:
        for task in ("parent", "unrelated"):
            workflow.create(conn, task, "Collect evidence", ["Verified"], {})
        for key, task in (("one", "parent"), ("two", "parent"), ("other", "unrelated")):
            put(conn, "agent-assignment", key, {"project": cfg["project"]["id"], "task_id": task})
        entry(project, conn, "parent", aggregation="session-final", task="parent", session="main",
              coverage="includes-specialists", input_tokens=100)
        for key in ("one", "two"):
            entry(project, conn, key, aggregation="session-final", task="parent", session=key,
                  assignment=key, parent_session="main", input_tokens=10)
        with pytest.raises(Error, match="different task"):
            entry(project, conn, "wrong", aggregation="session-final", task="unrelated", session="wrong",
                  assignment="other", parent_session="main", input_tokens=10)
        report = usage_observations.report(conn, project, cfg, task="parent")
        assert report["by_origin"]["native-reported"]["known_totals"] == {"input_tokens": 100}
        assert report["excluded"]["covered_specialist_rows"] == 2


def test_turn_totals_exclude_duplicate_deltas_and_preserve_unknown_cache(project):
    with Store(project).transaction() as conn:
        entry(project, conn, "early", session="one", turn="first", input_tokens=13)
        entry(project, conn, "final", aggregation="turn-total", session="one", turn="first",
              input_tokens=15, cached_input_tokens=8)
        entry(project, conn, "separate", session="one", turn="second", input_tokens=5)
        result = usage_observations.report(conn, project, settings(project))
        assert result["by_origin"]["native-reported"]["known_totals"] == {
            "input_tokens": 20, "cached_input_tokens": 8,
        }
        with pytest.raises(Error, match="nonnegative bounded integer"):
            entry(project, conn, "invalid", cached_input_tokens=True)
        with pytest.raises(Error, match="cannot exceed"):
            entry(project, conn, "subset", cached_input_subset=True, cached_input_tokens=5, input_tokens=3)


def test_cli_usage_replay_preserves_source(project, capsys):
    from aek.cli import main

    with Store(project).transaction() as conn:
        workflow.create(conn, "review", "Review synthetic usage", ["Verified"], {})
    data = {
        "source": "git:original.json",
        "provider": "openai",
        "input_tokens": 30,
        "cached_input_tokens": 20,
        "measurement": {
            "origin": "operator-attested",
            "aggregation": "session-final",
            "event": "fixture-final",
            "session": "fixture-session",
            "task": "review",
            "cached_input_subset": True,
        },
    }
    source_file = project / "usage.json"
    source_file.write_text(json.dumps(data), encoding="utf-8")
    cli = ["--root", str(project), "usage"]
    record = [*cli, "record", "fixture", "--data", "usage.json"]
    assert main(record) == 0
    original = json.loads(capsys.readouterr().out)
    assert main(record) == 0
    assert json.loads(capsys.readouterr().out) == original | {"reused": True}

    source_file.write_text(json.dumps(data | {"source": "git:changed.json"}), encoding="utf-8")
    for key in ("fixture", "alternate-key"):
        assert main([*cli, "record", key, "--data", "usage.json"]) == 2
        output = capsys.readouterr()
        assert output.out == ""
        assert output.err == "aek: Conflicting usage import for this record or source event\n"

    assert main([*cli, "report", "--workflow", "review"]) == 0
    observed = json.loads(capsys.readouterr().out)["observed_usage"]
    assert observed["records"] == 1
    assert observed["observations"] == [original]
    assert observed["by_origin"]["operator-attested"]["known_totals"] == {
        "input_tokens": 30, "cached_input_tokens": 20, "uncached_input_tokens": 10,
    }


def test_cli_usage_report_and_purge_preserve_legacy(project, capsys):
    from aek.cli import main

    with Store(project).transaction() as conn:
        entry(project, conn, "fixture", input_tokens=3)
        knowledge.usage(conn, "legacy", {"source": "git:legacy.json", "provider": "openai", "input_tokens": 1})
    assert main(["--root", str(project), "usage", "purge-observations"]) == 0
    assert json.loads(capsys.readouterr().out)["deleted"] == 1
    assert main(["--root", str(project), "usage", "report"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["known_totals"] == {"input_tokens": 1}
    assert result["observed_usage"]["records"] == 0


def test_pinned_codex_normalization_uses_only_cumulative_total(project):
    breakdown = {"inputTokens": 15, "cachedInputTokens": 3, "outputTokens": 4, "reasoningOutputTokens": 1,
                 "totalTokens": 19}
    notification = {"method": "thread/tokenUsage/updated", "params": {
        "threadId": "fixture-thread", "turnId": "fixture-turn",
        "tokenUsage": {"total": breakdown, "last": breakdown | {"inputTokens": 2}, "modelContextWindow": 1000},
    }}
    data = {"notification": notification, "source": "git:usage.json", "provider": "openai", "sequence": 1}
    with Store(project).transaction() as conn:
        normalized = usage_observations.codex_snapshot(data)
        row = knowledge.usage(conn, "fixture", normalized, root=project, cfg=settings(project))
        assert row["measurement"]["aggregation"] == "session-snapshot"
        assert row["measurement"]["turn"] == "fixture-turn"
        assert row["measurement"]["model"] is None
        assert row["metrics"]["input_tokens"] == 15
        assert row["metrics"]["context_window_tokens"] == 1000
        assert "uncached_input_tokens" not in row["metrics"]
        assert "notification" not in row
    with pytest.raises(Error, match="Expected a Codex"):
        usage_observations.codex_snapshot(data | {"notification": notification | {"method": "item/completed"}})
