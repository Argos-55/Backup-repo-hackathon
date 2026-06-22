"""Central LLM router: pick provider + model by argument or environment.

Usage::

    from llm.router import LLMRouter

    llm = LLMRouter.from_env()

    resp = llm.generate(
        messages=[{"role": "user", "content": "hola"}],
        provider="nvidia",                       # default if omitted
        model="meta/llama-3.1-8b-instruct",
    )
    print(resp.text)

The attacker and the judge call ``generate(...)`` and never touch a provider
SDK directly. NVIDIA stays the default so the existing flow is unchanged.
"""

from __future__ import annotations

import os
from typing import Any

from llm.base import BaseLLMProvider, LLMConfigError, LLMResponse

# Canonical aliases -> internal provider name.
_PROVIDER_ALIASES = {
    "nvidia": "nvidia",
    "nvidia_nim": "nvidia",
    "nim": "nvidia",
    "openrouter": "openrouter",
    "or": "openrouter",
    "langchain": "langchain",
    "lc": "langchain",
}

DEFAULT_PROVIDER = "nvidia"


class LLMRouter:
    """Resolves (provider, model) and dispatches to the right provider."""

    def __init__(
        self,
        *,
        default_provider: str = DEFAULT_PROVIDER,
        default_attacker_model: str | None = None,
        default_judge_model: str | None = None,
    ) -> None:
        self.default_provider = self._canonical(default_provider)
        self.default_attacker_model = default_attacker_model
        self.default_judge_model = default_judge_model
        self._providers: dict[str, BaseLLMProvider] = {}

    # ── Construction ────────────────────────────────────────────────────────
    @classmethod
    def from_env(cls) -> "LLMRouter":
        """Build a router from environment variables / ``.env``."""
        return cls(
            default_provider=os.getenv("DEFAULT_LLM_PROVIDER", DEFAULT_PROVIDER),
            default_attacker_model=os.getenv("DEFAULT_ATTACKER_MODEL"),
            default_judge_model=os.getenv("DEFAULT_JUDGE_MODEL"),
        )

    # ── Provider resolution ──────────────────────────────────────────────────
    @staticmethod
    def _canonical(provider: str | None) -> str:
        if not provider:
            return DEFAULT_PROVIDER
        key = provider.strip().lower()
        canonical = _PROVIDER_ALIASES.get(key)
        if canonical is None:
            valid = ", ".join(sorted(set(_PROVIDER_ALIASES.values())))
            raise LLMConfigError(
                f"Provider desconocido: {provider!r}. Válidos: {valid}."
            )
        return canonical

    def _get_provider(self, name: str) -> BaseLLMProvider:
        if name in self._providers:
            return self._providers[name]

        # Providers are imported lazily so an optional/heavy provider never
        # breaks the others (e.g. LangChain not installed).
        if name == "nvidia":
            from llm.providers.nvidia import NvidiaProvider

            provider: BaseLLMProvider = NvidiaProvider()
        elif name == "openrouter":
            from llm.providers.openrouter import OpenRouterProvider

            provider = OpenRouterProvider()
        elif name == "langchain":
            from llm.providers.langchain_adapter import LangChainProvider

            provider = LangChainProvider()
        else:  # pragma: no cover - guarded by _canonical
            raise LLMConfigError(f"Provider no soportado: {name!r}.")

        self._providers[name] = provider
        return provider

    # ── Main entrypoint ──────────────────────────────────────────────────────
    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        provider: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """Run a chat completion through the selected provider/model."""
        provider_name = self._canonical(provider or self.default_provider)
        impl = self._get_provider(provider_name)
        return impl.generate(
            messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )
