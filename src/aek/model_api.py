"""Explicitly approved, one-shot text requests to registered model APIs."""

import hashlib
import hmac
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from aek import knowledge, routing
from aek.core import (
    Error,
    NoRedirect,
    Store,
    identifier,
    line,
    now,
    put,
    redact,
    require_public_text,
)

ENDPOINTS = {
    "openai": ("https://api.openai.com/v1/responses", "AEK_OPENAI_API_KEY"),
    "anthropic": ("https://api.anthropic.com/v1/messages", "AEK_ANTHROPIC_API_KEY"),
}
API_VERSION = "2026-10-21"
MAX_RESPONSE_BYTES = 2_000_000


def policy(config: dict) -> dict:
    if not isinstance(config, dict) or set(config) - {
        "providers", "max_input_bytes", "max_output_tokens",
    }:
        raise Error("Invalid [api] keys")
    result = {"providers": [], "max_input_bytes": 16000, "max_output_tokens": 2048} | config
    providers = result["providers"]
    if not isinstance(providers, list) or any(
        not isinstance(name, str) or name not in ENDPOINTS for name in providers
    ) or len(set(providers)) != len(providers):
        raise Error("API providers must be a unique list of openai and anthropic")
    for key, ceiling in (("max_input_bytes", 100_000), ("max_output_tokens", 16_384)):
        value = result[key]
        if type(value) is not int or not 1 <= value <= ceiling:
            raise Error(f"API {key} must be an integer between 1 and {ceiling}")
    return result


def preview(cfg, key, provider, model, max_output, data) -> dict:
    api = policy(cfg.get("api", {}))
    if provider not in api["providers"]:
        raise Error("Provider API execution is disabled in project configuration")
    if not any(
        item["id"] == model and item["provider"] == provider and item.get("api_available") is True
        for item in routing.registry(cfg.get("models", []))
    ):
        raise Error("Register the provider model with verified API availability first")
    if type(max_output) is not int or not 1 <= max_output <= api["max_output_tokens"]:
        raise Error("Requested output tokens exceed the approved project limit")
    if set(data) != {"prompt"}:
        raise Error("Provide a JSON object with a single prompt string")
    prompt = data["prompt"]
    line(prompt, "Prompt")
    require_public_text(prompt, "Prompt")
    encoded = prompt.encode("utf-8")
    if len(encoded) > api["max_input_bytes"]:
        raise Error("Prompt bytes exceed the approved project limit")
    item = {
        "id": identifier(key), "project": cfg["project"]["id"], "provider": provider,
        "model": model, "max_output_tokens": max_output, "input_bytes": len(encoded),
        "prompt_sha256": hashlib.sha256(encoded).hexdigest(),
    }
    digest = hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()
    return item | {"approval_digest": digest}


class Rejected(Error):
    """The provider returned a client-side rejection."""


def send(provider: str, token: str, model: str, max_output: int, prompt: str) -> dict:
    headers = {"Content-Type": "application/json"}
    if provider == "openai":
        headers["Authorization"] = f"Bearer {token}"
        payload = {"model": model, "input": prompt, "max_output_tokens": max_output, "store": False}
    else:
        headers.update({"x-api-key": token, "anthropic-version": API_VERSION})
        payload = {
            "model": model, "max_tokens": max_output,
            "messages": [{"role": "user", "content": prompt}],
        }
    request = Request(ENDPOINTS[provider][0], json.dumps(payload).encode(), headers=headers)
    try:
        with build_opener(NoRedirect()).open(request, timeout=45) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        if exc.code in {400, 401, 403, 404, 413, 422, 429}:
            raise Rejected(f"Provider rejected the request with HTTP {exc.code}") from None
        raise Error(f"Provider returned HTTP {exc.code}. Check the request status before retrying") from None
    except (URLError, OSError, TimeoutError):
        raise Error("Provider outcome is unknown. Inspect the request status before any further call") from None
    if len(raw) > MAX_RESPONSE_BYTES:
        raise Error("Provider response exceeded the reader limit")
    try:
        result = json.loads(raw)
    except (ValueError, UnicodeError):
        raise Error("Provider returned an unreadable response") from None
    if not isinstance(result, dict):
        raise Error("Provider returned an unexpected response shape")
    return result


def _metric(value):
    return value if type(value) is int and value >= 0 else None


def _result(provider: str, result: dict) -> tuple[str, str, dict]:
    usage = result.get("usage") or {}
    input_tokens = _metric(usage.get("input_tokens"))
    if provider == "openai":
        parts = [
            part for item in (result.get("output") or []) if item.get("type") == "message"
            for part in (item.get("content") or []) if part.get("type") == "output_text"
        ]
        cached = _metric((usage.get("input_tokens_details") or {}).get("cached_tokens"))
        status = result.get("status")
    else:
        parts = [part for part in (result.get("content") or []) if part.get("type") == "text"]
        cached = _metric(usage.get("cache_read_input_tokens"))
        created = _metric(usage.get("cache_creation_input_tokens"))
        # Anthropic reports uncached, cache-read and cache-creation input separately.
        counts = (input_tokens, cached, created)
        input_tokens = sum(counts) if all(count is not None for count in counts) else None
        status = result.get("stop_reason")
    if input_tokens is not None and cached is not None and cached > input_tokens:
        cached = None
    observed = {
        "input_tokens": input_tokens, "cached_input_tokens": cached,
        "output_tokens": _metric(usage.get("output_tokens")),
    }
    text = "\n".join(part["text"] for part in parts if isinstance(part.get("text"), str))
    return redact(text), routing.model_id(status) if status else "unknown", observed


def dispatch(
    store: Store, cfg: dict, key: str, provider: str, model: str, max_output: int,
    data: dict, *, approval_digest: str, approval_ref: str, transport=None,
) -> dict:
    item = preview(cfg, key, provider, model, max_output, data)
    if not approval_digest.isascii() or not hmac.compare_digest(item["approval_digest"], approval_digest):
        raise Error("Approval digest does not match this request")
    approved = line(approval_ref, "Approval reference")
    name = ENDPOINTS[provider][1]
    token = os.environ.get(name, "")
    if not token or token != token.strip() or any(not 33 <= ord(char) <= 126 for char in token):
        raise Error(f"Set {name} using the project's authorized API credentials")
    pending = item | {"approval_ref": approved, "state": "pending", "started_at": now()}
    with store.transaction() as conn:
        put(conn, "api-request", key, pending)
    try:
        result = (transport or send)(provider, token, model, max_output, data["prompt"])
    except Rejected:
        with store.transaction() as conn:
            put(conn, "api-request", key, pending | {"state": "rejected"}, replace=True)
        raise
    try:
        text, status, observed = _result(provider, result)
        remote = routing.model_id(result.get("id")) if result.get("id") else None
    except (Error, TypeError, AttributeError):
        raise Error("Provider response could not be verified. Check the pending request") from None
    receipt = pending | {
        "state": "received", "response_id": remote, "response_status": status, "finished_at": now(),
    }
    with store.transaction() as conn:
        put(conn, "api-request", key, receipt, replace=True)
        usage_id = f"api-{hashlib.sha256(key.encode()).hexdigest()[:60]}"
        knowledge.usage(conn, usage_id, {"provider": provider, "source": f"aek:api/{key}", **observed})
    return receipt | {"text": text, "usage": observed, "trust": "untrusted-evidence"}
