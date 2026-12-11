"""Unit tests for the Ollama provider: retry, timeout, discovery, streaming, JSON."""

from __future__ import annotations

import json

import httpx
import pytest
from nexus_ai_core.exceptions import (
    ModelNotFoundError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from nexus_ai_core.providers.base import ChatMessage, extract_json_object
from nexus_ai_core.providers.extractive import ExtractiveGroundedProvider
from nexus_ai_core.providers.ollama import OllamaLLMProvider
from nexus_ai_core.retry import RetryPolicy, retry_async

MESSAGES = [ChatMessage(role="user", content="Question?")]


def _chat_body(text: str = "Hello [1]") -> dict:
    return {
        "message": {"role": "assistant", "content": text},
        "prompt_eval_count": 12,
        "eval_count": 5,
        "done_reason": "stop",
    }


def _provider(handler, **kwargs) -> OllamaLLMProvider:
    transport = httpx.MockTransport(handler)
    return OllamaLLMProvider(
        "llama3.2:3b",
        base_url="http://ollama.test",
        transport=transport,
        retry_backoff_seconds=0.0,
        max_attempts=kwargs.pop("max_attempts", 2),
        **kwargs,
    )


async def test_complete_maps_usage_and_model() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content)
        assert payload["stream"] is False
        assert payload["model"] == "llama3.2:3b"
        return httpx.Response(200, json=_chat_body())

    provider = _provider(handler)
    response = await provider.complete(MESSAGES)
    assert response.text == "Hello [1]"
    assert response.provider == "ollama"
    assert response.model == "llama3.2:3b"
    assert response.usage.prompt_tokens == 12
    assert response.usage.completion_tokens == 5


async def test_transient_5xx_is_retried() -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, json=_chat_body("Recovered [1]"))

    provider = _provider(handler, max_attempts=3)
    response = await provider.complete(MESSAGES)
    assert response.text == "Recovered [1]"
    assert calls["count"] == 2


async def test_persistent_5xx_becomes_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="busy")

    provider = _provider(handler, max_attempts=2)
    with pytest.raises(ProviderUnavailableError):
        await provider.complete(MESSAGES)


async def test_timeout_becomes_provider_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    provider = _provider(handler, max_attempts=1)
    with pytest.raises(ProviderTimeoutError):
        await provider.complete(MESSAGES)


async def test_missing_model_is_a_clear_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="model not found")

    provider = _provider(handler)
    with pytest.raises(ModelNotFoundError) as error:
        await provider.complete(MESSAGES)
    assert "ollama pull llama3.2:3b" in str(error.value.details["hint"])


async def test_connection_error_is_actionable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    provider = _provider(handler, max_attempts=1)
    with pytest.raises(ProviderUnavailableError) as error:
        await provider.complete(MESSAGES)
    assert "ollama serve" in error.value.message


async def test_health_requires_the_model_to_be_present() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": "qwen2.5:3b"}]})

    provider = _provider(handler)
    assert await provider.health() is False
    assert await provider.model_available() is False


async def test_health_succeeds_when_model_is_listed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"models": [{"name": "llama3.2:3b"}]})

    provider = _provider(handler)
    assert await provider.health() is True
    assert await provider.list_models() == ["llama3.2:3b"]


async def test_health_is_false_when_server_is_down() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    provider = _provider(handler, max_attempts=1)
    assert await provider.health() is False


async def test_streaming_yields_pieces() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["stream"] is True
        lines = [
            json.dumps({"message": {"content": "Retention "}, "done": False}),
            json.dumps({"message": {"content": "is 365 days [1]."}, "done": False}),
            json.dumps({"message": {"content": ""}, "done": True}),
        ]
        return httpx.Response(200, text="\n".join(lines) + "\n")

    provider = _provider(handler)
    pieces = [piece async for piece in provider.astream(MESSAGES)]
    assert "".join(pieces) == "Retention is 365 days [1]."


async def test_streaming_error_is_clear() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="missing")

    provider = _provider(handler)
    with pytest.raises(ModelNotFoundError):
        async for _ in provider.astream(MESSAGES):
            pass


async def test_json_mode_requests_a_json_object() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["format"] == "json"
        return httpx.Response(200, json=_chat_body('{"answer": "ok", "citations": [1]}'))

    provider = _provider(handler)
    parsed, response = await provider.complete_json(MESSAGES)
    assert parsed == {"answer": "ok", "citations": [1]}
    assert response.model == "llama3.2:3b"


def test_extract_json_object_handles_fences_and_junk() -> None:
    assert extract_json_object("```json\n{\"a\": 1}\n```") == {"a": 1}
    assert extract_json_object("text {\"a\": 2} trailing") == {"a": 2}
    assert extract_json_object("not json") is None


def test_capabilities_are_declared() -> None:
    provider = OllamaLLMProvider("llama3.2:3b")
    capabilities = provider.capabilities()
    assert capabilities["streaming"] is True
    assert capabilities["json_mode"] is True
    assert capabilities["model_discovery"] is True
    assert "api_key" not in capabilities


async def test_extractive_provider_streams_once() -> None:
    prompt = "SOURCES:\n[1] (doc)\nBackups run every six hours.\n\nQUESTION: how often do backups run"
    provider = ExtractiveGroundedProvider()
    pieces = [
        piece
        async for piece in provider.astream([ChatMessage(role="user", content=prompt)])
    ]
    assert len(pieces) == 1
    assert "six hours" in pieces[0]


async def test_retry_sleeps_with_exponential_backoff() -> None:
    delays: list[float] = []

    async def sleep(seconds: float) -> None:
        delays.append(seconds)

    attempts = {"count": 0}

    async def operation() -> str:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise ConnectionError("transient")
        return "ok"

    result = await retry_async(
        operation,
        policy=RetryPolicy(attempts=3, backoff_seconds=0.5),
        retry_if=lambda exc: isinstance(exc, ConnectionError),
        sleep=sleep,
    )
    assert result == "ok"
    assert delays == [0.5, 1.0]


async def test_retry_does_not_retry_permanent_errors() -> None:
    attempts = {"count": 0}

    async def operation() -> str:
        attempts["count"] += 1
        raise ValueError("permanent")

    with pytest.raises(ValueError):
        await retry_async(
            operation,
            policy=RetryPolicy(attempts=3),
            retry_if=lambda exc: isinstance(exc, ConnectionError),
        )
    assert attempts["count"] == 1
