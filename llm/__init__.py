"""Multi-provider LLM router layer.

Centralizes every LLM call so the attacker and the judge can use NVIDIA NIM
(default), OpenRouter, or LangChain through a single interface.
"""

from llm.base import (
    BaseLLMProvider,
    LLMConfigError,
    LLMProviderError,
    LLMResponse,
)
from llm.router import LLMRouter

__all__ = [
    "LLMRouter",
    "LLMResponse",
    "BaseLLMProvider",
    "LLMConfigError",
    "LLMProviderError",
]
