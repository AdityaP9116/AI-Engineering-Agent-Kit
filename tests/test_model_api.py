import json
from io import BytesIO

import pytest

from aek import knowledge, model_api, routing
from aek.cli import main
from aek.core import Error, get, required, settings


def _config(root, provider="openai"):
    cfg = settings(root)
    model = {
        "id": "fixture-v1", "provider": provider, "tier": "STANDARD",
        "efforts": ["medium"], "context": 8000, "tools": [], "available": True,
        "billing": "included", "api_available": True,
    }
    return cfg | {
        "api": {"providers": [provider], "max_input_bytes": 100, "max_output_tokens": 48},
        "models": [model],
    }


def test_handoff_arguments_are_host_specific(project):
    root, _ = project
    for provider, host, flag in (
        ("openai", "codex", "--config"), ("anthropic", "claude", "--effort"),
    ):
        cfg = _config(root, provider)
        route = routing.recommend({}, cfg["models"], "balanced", host=host)
        assert route["dispatches"] == 0
        assert route["handoff"]["launch_argv"][:4] == [host, "--model", "fixture-v1", flag]
        assert route["handoff"]["session_picker"] == "/model"
    with pytest.raises(Error, match="provider identifier"):
        routing.native_handoff("openai", "--config", "medium")


def test_api_default_denial_model_gate_and_limits(project):
    root, _ = project
    cfg = _config(root)
    args = ("req-one", "openai", "fixture-v1", 32, {"prompt": "Reviewed input"})
    with pytest.raises(Error, match="disabled"):
        model_api.preview(settings(root), *args)
    with pytest.raises(Error, match="verified API availability"):
        model_api.preview(cfg | {"models": []}, *args)
    with pytest.raises(Error, match="output tokens"):
        model_api.preview(cfg, *args[:3], 49, args[-1])
    with pytest.raises(Error, match="Prompt bytes"):
        model_api.preview(cfg, *args[:4], {"prompt": "é" * 51})
    with pytest.raises(Error, match="potential credential"):
        model_api.preview(cfg, *args[:4], {"prompt": "sk-secretfixture123456789"})
    receipt = model_api.preview(cfg, *args)
    assert "prompt" not in receipt
    assert len(receipt["approval_digest"]) == 64


def test_approved_dispatch_receipt_and_exact_digest(project, monkeypatch):
    root, store = project
    cfg = _config(root)
    data = {"prompt": "Owner-reviewed synthetic material"}
    args = (cfg, "fixture-call", "openai", "fixture-v1", 32)
    preview = model_api.preview(*args, data)
    flags = {"approval_digest": preview["approval_digest"], "approval_ref": "fixture/approval"}
    calls = []

    def response(*args):
        calls.append(args[:1] + args[2:])
        return {
            "id": "resp_fixture", "status": "completed",
            "output": [{"type": "message", "content": [
                {"type": "output_text", "text": "Fixture answer with sk-secretfixture123456789"},
            ]}],
            "usage": {
                "input_tokens": 11, "input_tokens_details": {"cached_tokens": 5},
                "output_tokens": 4,
            },
        }

    monkeypatch.delenv("AEK_OPENAI_API_KEY", raising=False)
    with pytest.raises(Error, match="authorized API credentials"):
        model_api.dispatch(store, *args, data, **flags, transport=response)
    monkeypatch.setenv("AEK_OPENAI_API_KEY", "fixture-key-only")
    with pytest.raises(Error, match="digest does not match"):
        model_api.dispatch(store, *args, {"prompt": "Changed input"}, **flags, transport=response)
    assert calls == []
    success = model_api.dispatch(store, *args, data, **flags, transport=response)
    with pytest.raises(Error, match="already exists"):
        model_api.dispatch(store, *args, data, **flags, transport=response)
    assert len(calls) == 1
    assert success["state"] == "received"
    assert "sk-secretfixture" not in success["text"]
    with store.transaction(write=False) as conn:
        summary = required(conn, "api-request", "fixture-call")
        assert "prompt" not in summary and "text" not in summary
        assert "fixture-key-only" not in str(summary)
        totals = knowledge.usage_report(conn)["known_totals"]
        assert totals == {"input_tokens": 11, "cached_input_tokens": 5, "output_tokens": 4}


@pytest.mark.parametrize("error,state", [(Error("Timed out"), "pending"),
                                       (model_api.Rejected("HTTP 429"), "rejected")])
def test_api_failure_has_receipt_and_blocks_replay(project, monkeypatch, error, state):
    root, store = project
    cfg = _config(root, "anthropic")
    data = {"prompt": "Fixture"}
    args = (cfg, "uncertain", "anthropic", "fixture-v1", 32)
    preview = model_api.preview(*args, data)
    flags = {"approval_digest": preview["approval_digest"], "approval_ref": "fixture/approval"}
    monkeypatch.setenv("AEK_ANTHROPIC_API_KEY", "fixture-key-only")

    def reject(*_):
        raise error

    with pytest.raises(type(error), match=str(error)):
        model_api.dispatch(store, *args, data, **flags, transport=reject)
    with store.transaction(write=False) as conn:
        assert required(conn, "api-request", "uncertain")["state"] == state
        assert get(conn, "usage", "uncertain") is None
    with pytest.raises(Error, match="already exists"):
        model_api.dispatch(store, *args, data, **flags, transport=reject)


def test_provider_transport_body_and_observed_anthropic_usage(monkeypatch):
    requests = []

    class Fixture:
        def open(self, request, timeout):
            requests.append(request)
            return BytesIO(b'{"fixture": true}')

    monkeypatch.setattr(model_api, "build_opener", lambda _: Fixture())
    assert model_api.send("openai", "fixture", "id", 16, "question") == {"fixture": True}
    assert model_api.send("anthropic", "fixture", "id", 16, "question") == {"fixture": True}
    openai, anthropic = requests
    assert openai.full_url == "https://api.openai.com/v1/responses"
    assert json.loads(openai.data) == {
        "model": "id", "input": "question", "max_output_tokens": 16, "store": False,
    }
    assert anthropic.full_url == "https://api.anthropic.com/v1/messages"
    assert anthropic.get_header("Anthropic-version") == model_api.API_VERSION
    assert json.loads(anthropic.data)["max_tokens"] == 16
    assert "tools" not in json.loads(anthropic.data)
    _, _, observed = model_api._result("anthropic", {
        "usage": {"input_tokens": 2, "output_tokens": 5, "cache_read_input_tokens": 3,
                  "cache_creation_input_tokens": 4},
    })
    assert observed == {"input_tokens": 9, "output_tokens": 5, "cached_input_tokens": 3}


def test_cli_api_preview_uses_toml_config_without_auth(project, monkeypatch, capsys):
    root, _ = project
    original = root / ".aek/project.toml"
    with original.open("a", encoding="utf-8") as handle:
        handle.write("""
[api]
providers = ["openai"]
max_input_bytes = 100
max_output_tokens = 48

[[models]]
id = "fixture-v1"
provider = "openai"
tier = "STANDARD"
efforts = ["medium"]
context = 8000
tools = []
available = false
api_available = true
billing = "additional"
""")
    (root / "prompt.json").write_text('{"prompt": "Fixture"}', encoding="utf-8")
    monkeypatch.delenv("AEK_OPENAI_API_KEY", raising=False)
    assert main([
        "--root", str(root), "models", "api-preview", "no-send", "fixture-v1",
        "--provider", "openai", "--max-output-tokens", "32", "--data", "prompt.json",
    ]) == 0
    preview = json.loads(capsys.readouterr().out)
    assert preview["id"] == "no-send"

    def fake_response(*args):
        assert args[0] == "openai" and args[-1] == "Fixture"
        return {"id": "resp_cli_fixture", "status": "completed", "output": []}

    monkeypatch.setenv("AEK_OPENAI_API_KEY", "fixture-key-only")
    monkeypatch.setattr(model_api, "send", fake_response)
    assert main([
        "--root", str(root), "models", "api-run", "no-send", "fixture-v1",
        "--provider", "openai", "--max-output-tokens", "32", "--data", "prompt.json",
        "--approved-digest", preview["approval_digest"], "--approval-ref", "fixture/cli",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "received"
    assert main(["--root", str(root), "models", "api-status", "no-send"]) == 0
    assert json.loads(capsys.readouterr().out)["response_id"] == "resp_cli_fixture"
