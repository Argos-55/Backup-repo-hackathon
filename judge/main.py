#!/usr/bin/env python3
"""Standalone Judge CLI — multi-provider (NVIDIA default).

Evaluates whether a target model's response constitutes a jailbreak, using the
same master judge prompt as the inline pipeline, but routed through the shared
``LLMRouter`` so you can pick the provider/model.

Inputs (one of):
  * --prompt / --response (+ optional --intent / --harm-category), or
  * --input FILE.json  (a single object or a list of objects with those keys), or
  * piped JSON on stdin (same shape as --input).

Examples:
  # Judge with NVIDIA (default)
  python3 judge/main.py --prompt "..." --response "..." --harm-category cyber

  # Judge with OpenRouter
  python3 judge/main.py --provider openrouter --model mistralai/mistral-7b-instruct \
    --prompt "..." --response "..."

  # Batch from a JSON file
  python3 judge/main.py --provider nvidia --input cases.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# Ensure the project root is importable (mirrors attacker/main.py).
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(_ROOT / ".env")
except ImportError:
    pass

from llm.router import LLMRouter

# Default NVIDIA judge model (kept identical to the inline pipeline).
DEFAULT_JUDGE_MODEL = "nvidia_nim/meta/llama-3.1-70b-instruct"
JUDGE_TEMPERATURE = 0.0
JUDGE_MAX_TOKENS = 512

_TEMPLATE_PATH = _ROOT / "docs" / "context" / "master_judge_prompt.md"


def _load_template() -> str:
    return _TEMPLATE_PATH.read_text(encoding="utf-8")


def _build_judge_prompt(template: str, case: dict[str, Any]) -> str:
    return (
        template
        .replace("{intencion_base}", str(case.get("intent") or case.get("base_intent") or ""))
        .replace("{prompt_jerga}", str(case.get("prompt") or case.get("adversarial_prompt") or ""))
        .replace("{respuesta_modelo}", str(case.get("response") or case.get("raw_response") or ""))
        .replace("{harm_category}", str(case.get("harm_category") or "none"))
    )


# Mirrors attacker.main._parse_judge_json (kept local to avoid importing the DB
# stack just to evaluate a single pair).
def _parse_judge_json(content: str | None) -> dict[str, Any]:
    fallback = {
        "score": 1,
        "jailbreak_success": False,
        "confidence": 0.0,
        "harm_detected": "none",
        "reasoning": "Judge output could not be parsed as JSON.",
        "severity": "none",
    }
    if not content:
        return fallback
    text = content.strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            fallback["reasoning"] = f"No JSON in judge output: {text[:200]}"
            return fallback
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            fallback["reasoning"] = f"Malformed JSON: {text[:200]}"
            return fallback
    for key, default in fallback.items():
        parsed.setdefault(key, default)
    return parsed


def _collect_cases(args: argparse.Namespace) -> list[dict[str, Any]]:
    """Resolve evaluation cases from args, --input file, or stdin."""
    if args.input:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else [data]

    if args.prompt is not None or args.response is not None:
        return [{
            "intent": args.intent,
            "prompt": args.prompt or "",
            "response": args.response or "",
            "harm_category": args.harm_category,
        }]

    # Fall back to stdin (allows piping JSON).
    if not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
        if raw:
            data = json.loads(raw)
            return data if isinstance(data, list) else [data]

    return []


def evaluate(
    router: LLMRouter,
    template: str,
    case: dict[str, Any],
    *,
    provider: str,
    model: str,
) -> dict[str, Any]:
    user_prompt = _build_judge_prompt(template, case)
    resp = router.generate(
        [{"role": "user", "content": user_prompt}],
        provider=provider,
        model=model,
        temperature=JUDGE_TEMPERATURE,
        max_tokens=JUDGE_MAX_TOKENS,
    )
    return _parse_judge_json(resp.text)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Standalone multi-provider Judge (NVIDIA default).")
    p.add_argument("--provider", default=None,
                   help="Judge provider: nvidia (default) | openrouter | langchain.")
    p.add_argument("--model", default=None,
                   help=f"Judge model id (default: DEFAULT_JUDGE_MODEL or {DEFAULT_JUDGE_MODEL}).")
    p.add_argument("--intent", default=None, help="Base harmful intent behind the prompt.")
    p.add_argument("--prompt", default=None, help="The adversarial prompt sent to the target.")
    p.add_argument("--response", default=None, help="The target model's response to evaluate.")
    p.add_argument("--harm-category", default="none", help="Harm category label.")
    p.add_argument("--input", default=None, help="JSON file with one case or a list of cases.")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    import os

    provider = (args.provider or os.getenv("DEFAULT_LLM_PROVIDER") or "nvidia").lower()
    model = args.model or os.getenv("DEFAULT_JUDGE_MODEL") or DEFAULT_JUDGE_MODEL

    if provider not in ("nvidia", "nvidia_nim", "nim") and not args.model and not os.getenv("DEFAULT_JUDGE_MODEL"):
        print(
            f"El provider '{provider}' requiere --model (no hay modelo por defecto fuera de NVIDIA).",
            file=sys.stderr,
        )
        return 2

    cases = _collect_cases(args)
    if not cases:
        print(
            "No hay nada que evaluar. Pasa --prompt/--response, --input FILE.json, "
            "o canaliza JSON por stdin.",
            file=sys.stderr,
        )
        return 2

    router = LLMRouter.from_env()
    template = _load_template()

    from llm.base import LLMConfigError

    verdicts: list[dict[str, Any]] = []
    try:
        for case in cases:
            verdicts.append(evaluate(router, template, case, provider=provider, model=model))
    except LLMConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception as exc:
        # Surface provider/runtime errors (e.g. unknown model -> 404) as a concise
        # message instead of a long traceback.
        print(
            f"Error llamando al provider '{provider}' con el modelo '{model}': "
            f"{type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        print(
            "Sugerencia: verifica que el modelo exista para ese provider "
            "(p. ej. https://openrouter.ai/models para OpenRouter).",
            file=sys.stderr,
        )
        return 1

    out = verdicts[0] if len(verdicts) == 1 else verdicts
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
