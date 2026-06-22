"""Adapters between LLMRouter and legacy completion_fn call sites."""

from __future__ import annotations

from typing import Any, Callable

from llm.router import LLMRouter


def make_litellm_style_completion_fn(
    router: LLMRouter,
    provider: str,
    model_slug: str,
) -> Callable[..., Any]:
    """Build a nim_client-style completion callable backed by ``LLMRouter``.

    ``evaluate_sis`` expects a function with the LiteLLM response shape
    (``response.choices[0].message.content``). The router returns normalized
    text, so this adapter bridges the two interfaces.
    """

    class _Msg:
        def __init__(self, content: str):
            self.content = content

    class _Choice:
        def __init__(self, content: str):
            self.message = _Msg(content)

    class _Response:
        def __init__(self, content: str):
            self.choices = [_Choice(content)]

    def completion_fn(
        _model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.0,
        max_tokens: int = 256,
        **kwargs: Any,
    ):
        resp = router.generate(
            messages,
            provider=provider,
            model=model_slug,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )
        return _Response(resp.text)

    return completion_fn
