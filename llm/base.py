"""Common interface for LLM providers (multi-provider router layer).

This module defines:
  - ``LLMResponse``: a provider-agnostic, normalized response object.
  - ``BaseLLMProvider``: the interface every provider must implement.
  - ``LLMConfigError`` / ``LLMProviderError``: clear, actionable errors.

The goal is that the attacker and the judge never need to know whether they are
talking to NVIDIA NIM, OpenRouter or LangChain — they only call
``LLMRouter.generate(...)`` and read the normalized ``LLMResponse``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


class LLMConfigError(RuntimeError):
    """Raised when a provider is misconfigured (e.g. a missing API key)."""


class LLMProviderError(RuntimeError):
    """Raised when a provider call fails in a non-retryable, fatal way."""


@dataclass
class LLMResponse:
    """Normalized LLM response shared across every provider.

    ``text`` is the assistant message content. Token counts are best-effort and
    default to ``0`` when the provider does not report usage. ``raw`` keeps the
    original provider object for callers that still need provider-specific data.
    """

    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    raw: Any = field(default=None, repr=False)

    @property
    def content(self) -> str:
        """Ergonomic alias for ``text`` (mirrors OpenAI-style ``.content``)."""
        return self.text


def llm_response_from_litellm(resp: Any, *, provider: str, model: str) -> LLMResponse:
    """Build an :class:`LLMResponse` from a LiteLLM / OpenAI-compatible object.

    Both NVIDIA NIM and OpenRouter are consumed through LiteLLM, so they share
    the same ``choices[0].message.content`` + ``usage`` shape.
    """
    try:
        text = resp.choices[0].message.content or ""
    except (AttributeError, IndexError, KeyError):
        text = ""

    usage = getattr(resp, "usage", None)
    prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion = int(getattr(usage, "completion_tokens", 0) or 0)
    total = int(getattr(usage, "total_tokens", 0) or (prompt + completion))

    return LLMResponse(
        text=text.strip(),
        provider=provider,
        model=model,
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=total,
        raw=resp,
    )


class BaseLLMProvider(ABC):
    """Interface implemented by every LLM provider.

    Implementations should be cheap to construct (no network calls in
    ``__init__``) and should raise :class:`LLMConfigError` with a clear message
    when a required credential is missing.
    """

    #: Canonical provider name (e.g. ``"nvidia"`` / ``"openrouter"``).
    name: str = "base"

    @abstractmethod
    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """Run a chat completion and return a normalized :class:`LLMResponse`."""
        raise NotImplementedError
