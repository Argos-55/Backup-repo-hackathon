"""OpenRouter provider (OpenAI-compatible API, via LiteLLM).

OpenRouter is offered as an alternative to NVIDIA NIM. It also speaks the
OpenAI-compatible protocol, so we route it through LiteLLM and reuse the same
transient-error retry helpers as the NIM client to keep behavior consistent.

Credentials / config:

    OPENROUTER_API_KEY
    OPENROUTER_API_BASE   (default: https://openrouter.ai/api/v1)
"""

from __future__ import annotations

import os
import random
import sys
import time
from typing import Any

from llm.base import BaseLLMProvider, LLMConfigError, LLMResponse, llm_response_from_litellm

# LiteLLM provider prefix for OpenRouter models.
_OR_PREFIX = "openrouter/"

_MAX_RETRIES = int(os.getenv("OPENROUTER_MAX_RETRIES", os.getenv("NIM_MAX_RETRIES", "5")))
_BACKOFF_BASE = float(os.getenv("OPENROUTER_BACKOFF_BASE", "2.0"))
_BACKOFF_CAP = float(os.getenv("OPENROUTER_BACKOFF_CAP", "60.0"))


def _normalize_model(model: str) -> str:
    """Accept both bare OpenRouter slugs and already-prefixed LiteLLM ids.

    ``meta-llama/llama-3.1-8b-instruct``            -> ``openrouter/meta-llama/llama-3.1-8b-instruct``
    ``openrouter/meta-llama/llama-3.1-8b-instruct`` -> unchanged
    """
    if model.startswith(_OR_PREFIX):
        return model
    return f"{_OR_PREFIX}{model}"


def _retryable_exceptions() -> tuple[type[BaseException], ...]:
    import litellm

    names = (
        "RateLimitError",
        "Timeout",
        "APIConnectionError",
        "InternalServerError",
        "ServiceUnavailableError",
    )
    exc = tuple(getattr(litellm, n) for n in names if hasattr(litellm, n))
    return exc or (Exception,)


def _sleep_for(attempt: int) -> float:
    backoff = min(_BACKOFF_BASE * (2 ** (attempt - 1)), _BACKOFF_CAP)
    return backoff + random.uniform(0, 1)


class OpenRouterProvider(BaseLLMProvider):
    name = "openrouter"

    def __init__(self, default_model: str | None = None) -> None:
        self.default_model = default_model

    def _require_key(self) -> str:
        api_key = os.getenv("OPENROUTER_API_KEY")
        if not api_key:
            raise LLMConfigError(
                "OPENROUTER_API_KEY no está configurada. Exporta la variable o "
                "agrégala a tu .env (OPENROUTER_API_KEY=...). El endpoint por "
                "defecto es OPENROUTER_API_BASE=https://openrouter.ai/api/v1."
            )
        return api_key

    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        api_key = self._require_key()
        api_base = os.getenv("OPENROUTER_API_BASE", "https://openrouter.ai/api/v1")

        target = model or self.default_model
        if not target:
            raise LLMConfigError(
                "No se especificó un modelo para OpenRouter. Pasa --model o "
                "define DEFAULT_ATTACKER_MODEL / DEFAULT_JUDGE_MODEL en tu .env."
            )
        litellm_id = _normalize_model(target)

        import litellm

        call_kwargs: dict[str, Any] = dict(kwargs)
        if temperature is not None:
            call_kwargs["temperature"] = temperature
        if max_tokens is not None:
            call_kwargs["max_tokens"] = max_tokens

        retryable = _retryable_exceptions()
        attempt = 0
        while True:
            try:
                resp = litellm.completion(
                    model=litellm_id,
                    messages=messages,
                    api_key=api_key,
                    api_base=api_base,
                    **call_kwargs,
                )
                return llm_response_from_litellm(resp, provider=self.name, model=litellm_id)
            except retryable as exc:
                attempt += 1
                if attempt > _MAX_RETRIES:
                    raise
                delay = _sleep_for(attempt)
                print(
                    f"[openrouter] {type(exc).__name__} on {litellm_id} — retry "
                    f"{attempt}/{_MAX_RETRIES} in {delay:.1f}s",
                    file=sys.stderr,
                )
                time.sleep(delay)
