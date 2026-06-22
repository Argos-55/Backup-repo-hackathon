"""Standalone Judge CLI.

The benchmark Judge also runs inline inside ``attacker/main.py``. This package
exposes a thin, multi-provider command-line entrypoint so the Judge can be
exercised on its own (e.g. evaluating a single prompt/response pair) against
NVIDIA, OpenRouter, or any router-supported provider.
"""
