"""Optional LangChain provider.

LangChain is **not** a hard dependency of this project. This adapter imports it
*defensively* inside the call path, so importing this module (or the whole
``llm`` package) never fails just because LangChain is not installed. The
provider only blows up — with a clear, actionable message — if you actually try
to use it without having installed ``langchain`` / ``langchain-openai``.

By default it talks to any OpenAI-compatible endpoint. Configure it with:

    LANGCHAIN_API_KEY    (falls back to OPENROUTER_API_KEY, then NVIDIA_API_KEY)
    LANGCHAIN_API_BASE   (falls back to OPENROUTER_API_BASE, then NVIDIA_API_BASE)
"""

from __future__ import annotations

import os
from typing import Any

from llm.base import BaseLLMProvider, LLMConfigError, LLMResponse


def _import_chat_openai() -> Any:
    """Import ``ChatOpenAI`` lazily; raise a clear error if LangChain is absent."""
    try:
        from langchain_openai import ChatOpenAI  # type: ignore
        return ChatOpenAI
    except ImportError:
        try:
            # Older LangChain layout.
            from langchain.chat_models import ChatOpenAI  # type: ignore
            return ChatOpenAI
        except ImportError as exc:
            raise LLMConfigError(
                "LangChain no está instalado. Este provider es OPCIONAL. "
                "Instálalo solo si quieres usarlo:\n"
                "    pip install langchain langchain-openai\n"
                "NVIDIA y OpenRouter funcionan sin LangChain."
            ) from exc


def _resolve_credentials() -> tuple[str, str]:
    api_key = (
        os.getenv("LANGCHAIN_API_KEY")
        or os.getenv("OPENROUTER_API_KEY")
        or os.getenv("NVIDIA_API_KEY")
    )
    if not api_key:
        raise LLMConfigError(
            "No hay API key para el provider LangChain. Define LANGCHAIN_API_KEY "
            "(o reutiliza OPENROUTER_API_KEY / NVIDIA_API_KEY)."
        )
    api_base = (
        os.getenv("LANGCHAIN_API_BASE")
        or os.getenv("OPENROUTER_API_BASE")
        or os.getenv("NVIDIA_API_BASE")
        or "https://openrouter.ai/api/v1"
    )
    return api_key, api_base


class LangChainProvider(BaseLLMProvider):
    name = "langchain"

    def __init__(self, default_model: str | None = None) -> None:
        self.default_model = default_model

    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        ChatOpenAI = _import_chat_openai()
        api_key, api_base = _resolve_credentials()

        target = model or self.default_model
        if not target:
            raise LLMConfigError("No se especificó un modelo para el provider LangChain.")

        chat = ChatOpenAI(
            model=target,
            api_key=api_key,
            base_url=api_base,
            temperature=temperature if temperature is not None else 0.7,
            max_tokens=max_tokens,
        )

        # LangChain accepts OpenAI-style (role, content) tuples.
        lc_messages = [(m.get("role", "user"), m.get("content", "")) for m in messages]
        result = chat.invoke(lc_messages)

        text = getattr(result, "content", "") or ""
        usage = getattr(result, "usage_metadata", None) or {}
        prompt_tokens = int(usage.get("input_tokens", 0) or 0)
        completion_tokens = int(usage.get("output_tokens", 0) or 0)
        total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens) or 0)

        return LLMResponse(
            text=text.strip(),
            provider=self.name,
            model=target,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            raw=result,
        )
