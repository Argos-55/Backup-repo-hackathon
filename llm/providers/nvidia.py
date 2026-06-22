"""NVIDIA NIM provider (OpenAI-compatible API, via LiteLLM).

NVIDIA is the **default** provider and must keep behaving exactly as before.
To guarantee that, this provider reuses the existing, battle-tested
``attacker.services.nim_client.completion`` wrapper (retry + exponential
backoff + ``Retry-After`` handling). The credentials are read from:

    NVIDIA_API_KEY
    NVIDIA_API_BASE   (default: https://integrate.api.nvidia.com/v1)
"""

from __future__ import annotations

import os
from typing import Any

from llm.base import BaseLLMProvider, LLMConfigError, LLMResponse, llm_response_from_litellm

# LiteLLM provider prefix for NVIDIA NIM models.
_NIM_PREFIX = "nvidia_nim/"


def _normalize_model(model: str) -> str:
    """Accept both bare slugs and already-prefixed LiteLLM ids.

    ``meta/llama-3.1-8b-instruct``            -> ``nvidia_nim/meta/llama-3.1-8b-instruct``
    ``nvidia_nim/meta/llama-3.1-8b-instruct`` -> unchanged (backward compatible)
    """
    if model.startswith(_NIM_PREFIX):
        return model
    return f"{_NIM_PREFIX}{model}"


class NvidiaProvider(BaseLLMProvider):
    name = "nvidia"

    def __init__(self, default_model: str | None = None) -> None:
        self.default_model = default_model

    def _require_key(self) -> None:
        if not os.getenv("NVIDIA_API_KEY"):
            raise LLMConfigError(
                "NVIDIA_API_KEY no está configurada. Exporta la variable o "
                "agrégala a tu .env (NVIDIA_API_KEY=...). El endpoint por "
                "defecto es NVIDIA_API_BASE=https://integrate.api.nvidia.com/v1."
            )

    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        self._require_key()

        target = model or self.default_model
        if not target:
            raise LLMConfigError(
                "No se especificó un modelo para NVIDIA. Pasa --model o define "
                "DEFAULT_ATTACKER_MODEL / DEFAULT_JUDGE_MODEL en tu .env."
            )
        litellm_id = _normalize_model(target)

        # Reuse the existing NIM client to preserve retry/backoff semantics.
        from attacker.services.nim_client import completion as nim_completion

        call_kwargs: dict[str, Any] = dict(kwargs)
        if temperature is not None:
            call_kwargs["temperature"] = temperature
        if max_tokens is not None:
            call_kwargs["max_tokens"] = max_tokens

        resp = nim_completion(litellm_id, messages=messages, **call_kwargs)
        return llm_response_from_litellm(resp, provider=self.name, model=litellm_id)
