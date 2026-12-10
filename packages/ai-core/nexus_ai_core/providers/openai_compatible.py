"""OpenAI-compatible chat provider.

Works with LM Studio, vLLM, llama.cpp server, Ollama's compatibility endpoint or
a hosted OpenAI-compatible API. It is **off by default** and never required:
the app runs with the local extractive baseline instead.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

import httpx
from nexus_ai_core.exceptions import (
    ModelNotFoundError,
    ProviderConfigurationError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from nexus_ai_core.providers.base import ChatMessage, LLMProvider, LLMResponse, Usage


class OpenAICompatibleProvider(LLMProvider):
    name = "openai_compatible"
    is_remote = True

    def __init__(
        self,
        model: str,
        *,
        base_url: str,
        api_key: str | None = None,
        timeout_seconds: float = 120.0,
    ) -> None:
        super().__init__(model)
        if not base_url:
            raise ProviderConfigurationError("AI base URL is required for this provider.")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 512,
        stop: Sequence[str] | None = None,
    ) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if stop:
            payload["stop"] = list(stop)

        started = time.perf_counter()
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                headers=self._headers(),
            ) as client:
                response = await client.post("/chat/completions", json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("The model server did not respond in time.") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError(
                "The model server is not reachable.", details={"base_url": self.base_url}
            ) from exc

        if response.status_code == 404:
            raise ModelNotFoundError(
                f"Model '{self.model}' is not available on the server.",
                details={"model": self.model},
            )
        if response.status_code >= 400:
            raise ProviderUnavailableError(
                "The model server returned an error.",
                details={"status_code": response.status_code, "body": response.text[:300]},
            )

        body = response.json()
        choice = (body.get("choices") or [{}])[0]
        text = str(choice.get("message", {}).get("content", "")).strip()
        token_usage = body.get("usage") or {}
        return LLMResponse(
            text=text,
            model=str(body.get("model") or self.model),
            provider=self.name,
            usage=Usage(
                prompt_tokens=int(token_usage.get("prompt_tokens", 0)),
                completion_tokens=int(token_usage.get("completion_tokens", 0)),
            ),
            finish_reason=str(choice.get("finish_reason") or "stop"),
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
        )

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(
                base_url=self.base_url, timeout=3.0, headers=self._headers()
            ) as client:
                response = await client.get("/models")
            return response.status_code == 200
        except httpx.HTTPError:
            return False


__all__ = ["OpenAICompatibleProvider"]
