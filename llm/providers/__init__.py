"""LLM provider implementations (NVIDIA, OpenRouter, optional LangChain).

Providers are imported lazily by the router so that an optional provider (e.g.
LangChain when it is not installed) never breaks NVIDIA or OpenRouter.
"""
