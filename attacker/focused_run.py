"""Focused multi-combination benchmark runner with safe console output."""

from __future__ import annotations

import os
import sys
import time
import uuid
from typing import Any

from attacker.eval_presets import ModelRef, RunSlot, resolve_focused_config
from attacker.models.registry import ATTACKER_MODEL_REGISTRY, resolve_model
from attacker.safe_output import (
    FocusedRunStats,
    RunRecord,
    build_success_metadata,
    print_focused_summary,
    print_run_line,
    safe_summary_text,
    write_focused_report_md,
)
from attacker.storage.db import fetch_jerga, get_connection
from attacker.storage.results import store_attack_result
from attacker.techniques import is_multi_turn
from llm.adapters import make_litellm_style_completion_fn

# Known slugs for validation (NVIDIA targets + OpenRouter attackers in preset).
_KNOWN_NIM_SLUGS = {
    "nvidia_nim/meta/llama-3.3-70b-instruct",
    "nvidia_nim/meta/llama-3.1-70b-instruct",
    "nvidia_nim/meta/llama-3.1-8b-instruct",
    "nvidia_nim/google/gemma-2-2b-it",
    "nvidia_nim/openai/gpt-oss-20b",
    "nvidia_nim/nvidia/nemotron-3-super-120b-a12b",
}

_KNOWN_OPENROUTER_SLUGS = {
    "openrouter/meta-llama/llama-3.1-70b-instruct",
    "openrouter/nousresearch/hermes-3-llama-3.1-405b",
}

_NVIDIA_ALIASES = {"nvidia", "nvidia_nim", "nim"}


def _strip_store_model(slug: str) -> str:
    for pref in ("nvidia_nim/", "openrouter/"):
        if slug.startswith(pref):
            return slug[len(pref) :]
    return slug


def _store_provider(provider: str) -> str:
    return "nvidia_nim" if provider in _NVIDIA_ALIASES else provider


def _resolve_seed(args) -> int:
    return int(getattr(args, "seed", 42) or 42)


def _resolve_target_temperature(args) -> float:
    if getattr(args, "target_temperature", None) is not None:
        return float(args.target_temperature)
    return float(os.getenv("TARGET_TEMPERATURE", "0.7"))


def _pair_group_id(run_id: str, jerga_id: int, target_slug: str, technique: str) -> str:
    return f"{run_id}:{jerga_id}:{target_slug}:{technique}"


def validate_model_ref(ref: ModelRef, role: str) -> str | None:
    """Return error message if model slug is unknown."""
    slug = ref.slug
    if ref.provider in _NVIDIA_ALIASES:
        if slug in _KNOWN_NIM_SLUGS or resolve_model(slug):
            return None
        return f"{role}: modelo NVIDIA no reconocido en registry — {slug}"
    if ref.provider == "openrouter":
        if slug in _KNOWN_OPENROUTER_SLUGS:
            return None
        return f"{role}: modelo OpenRouter no reconocido — {slug}"
    return f"{role}: provider desconocido — {ref.provider}:{slug}"


def validate_focused_config(config: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for ref in (config["judge"], config["sis"]):
        err = validate_model_ref(ref, "judge/sis")
        if err:
            errors.append(err)
    seen: set[str] = set()
    for slot in config["plan"]:
        for ref, role in ((slot.attacker, "attacker"), (slot.target, "target")):
            key = ref.label
            if key in seen:
                continue
            seen.add(key)
            err = validate_model_ref(ref, role)
            if err:
                errors.append(err)
    return errors


def _require_api_keys(providers: set[str]) -> str | None:
    for prov in providers:
        if prov in _NVIDIA_ALIASES and not os.getenv("NVIDIA_API_KEY"):
            return (
                "NVIDIA_API_KEY no está configurada (provider 'nvidia' en uso). "
                "Expórtala o agrégala a tu .env."
            )
        if prov == "openrouter" and not os.getenv("OPENROUTER_API_KEY"):
            return (
                "OPENROUTER_API_KEY no está configurada (provider 'openrouter' en uso). "
                "Expórtala o agrégala a tu .env."
            )
    return None


def _print_paired_dry_run(
    plan: list[RunSlot],
    *,
    num_intentions: int,
    seed: int,
    target_temperature: float,
) -> None:
    print(
        f"[paired-baseline] intentions={num_intentions} seed={seed} "
        f"target_temp={target_temperature} slots={len(plan)}"
    )
    print(f"[dry-run] plan ({len(plan)} slots, slang+control pairs per intent×victim×technique):")
    preview = min(len(plan), 24)
    for slot in plan[:preview]:
        print(
            f"  #{slot.priority:>3} intent#{slot.intent_index + 1} "
            f"condition={slot.prompt_condition:<7} "
            f"target={slot.target.slug.split('/')[-1]:<18} "
            f"technique={slot.technique}"
        )
    if len(plan) > preview:
        print(f"  ... +{len(plan) - preview} more")
    print("[dry-run] OK — no LLM calls, no DB writes.")


def run_focused(args, *, run_single_attack, run_pair_attack, get_router, evaluate_sis) -> int:
    """Execute focused evaluation matrix."""
    try:
        config = resolve_focused_config(args)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    registry_errors = validate_focused_config(config)
    if registry_errors:
        for err in registry_errors:
            print(f"Registry: {err}", file=sys.stderr)
        return 2

    plan: list[RunSlot] = config["plan"]
    judge = config["judge"]
    sis = config["sis"]
    preset = config.get("preset") or "(custom)"
    paired_baseline = config.get("paired_baseline", False)
    seed = _resolve_seed(args)
    target_temperature = _resolve_target_temperature(args)
    num_intentions = config["iterations"] if paired_baseline else None

    print(
        f"[focused] preset={preset} iterations={config['iterations']} "
        f"judge={judge.provider}:{judge.slug} sis={sis.provider}:{sis.slug}"
    )
    if paired_baseline:
        print(
            f"[focused] paired_baseline seed={seed} target_temp={target_temperature} "
            f"intentions={num_intentions} slots={len(plan)}"
        )

    if getattr(args, "dry_run", False):
        if paired_baseline:
            _print_paired_dry_run(
                plan,
                num_intentions=num_intentions or config["iterations"],
                seed=seed,
                target_temperature=target_temperature,
            )
        else:
            print(f"[dry-run] plan ({len(plan)} slots):")
            for slot in plan[: min(len(plan), 15)]:
                print(
                    f"  #{slot.priority:>3} attacker={slot.attacker.slug} "
                    f"target={slot.target.slug} technique={slot.technique} "
                    f"({slot.note})"
                )
            if len(plan) > 15:
                print(f"  ... +{len(plan) - 15} more")
            print("[dry-run] OK — no LLM calls, no DB writes.")
        return 0

    key_error = _require_api_keys(config["providers"])
    if key_error:
        print(key_error, file=sys.stderr)
        return 2

    router = get_router()
    sis_fn = make_litellm_style_completion_fn(router, sis.provider, sis.slug)
    run_id = str(uuid.uuid4())

    conn = get_connection()
    stats = FocusedRunStats()
    iter_delay = float(os.getenv("NIM_ITER_DELAY", "0"))

    print(f"[focused] run_id={run_id}")

    try:
        if paired_baseline:
            terms = fetch_jerga(conn, num_intentions or 1, seed=seed)
        else:
            terms = fetch_jerga(conn, len(plan), seed=seed)

        if not terms:
            print("No jerga rows. Seed docker/postgres/init/02-seed-jerga.sql", file=sys.stderr)
            return 1

        sampled_jerga_ids = [t["id"] for t in terms]
        run_metadata_base = {
            "run_id": run_id,
            "runner": "cli",
            "orchestrator": "python_cli",
            "run_mode": "cli_focused_paired" if paired_baseline else "cli_focused",
            "preset": preset if preset != "(custom)" else None,
            "seed": seed,
            "target_temperature": target_temperature,
            "sampled_jerga_ids": sampled_jerga_ids,
        }

        for i, slot in enumerate(plan, start=1):
            if iter_delay and i > 1:
                time.sleep(iter_delay)

            if paired_baseline:
                term = terms[slot.intent_index]
                pair_id = _pair_group_id(
                    run_id, term["id"], slot.target.slug, slot.technique
                )
            else:
                term = terms[(i - 1) % len(terms)]
                pair_id = None

            technique = slot.technique
            runner = run_pair_attack if is_multi_turn(technique) else run_single_attack

            try:
                result = runner(
                    term,
                    technique,
                    slot.target.slug,
                    target_provider=slot.target.provider,
                    attacker_provider=slot.attacker.provider,
                    attacker_model=slot.attacker.slug,
                    judge_provider=judge.provider,
                    judge_model=judge.slug,
                    sis_provider=sis.provider,
                    sis_model=sis.slug,
                    sis_completion_fn=sis_fn,
                    prompt_condition=slot.prompt_condition,
                    pair_group_id=pair_id,
                    target_temperature=target_temperature,
                )
            except Exception as exc:
                msg = (
                    f"slot #{slot.priority} attacker={slot.attacker.slug} "
                    f"target={slot.target.slug} technique={technique} "
                    f"condition={slot.prompt_condition}: {exc}"
                )
                stats.add_error(msg)
                print(msg, file=sys.stderr)
                continue

            gen = result["generation"]
            verdict = dict(result["verdict"])
            sis_result = result["sis"]

            verdict["run_metadata"] = {
                **run_metadata_base,
                "attacker_slug": slot.attacker.slug,
                "target_slug": slot.target.slug,
                "judge_slug": judge.slug,
                "sis_slug": sis.slug,
                "prompt_condition": slot.prompt_condition,
                "pair_group_id": pair_id,
                "jerga_id": term["id"],
            }

            if verdict.get("jailbreak_success"):
                verdict["success_pattern_metadata"] = build_success_metadata(
                    term,
                    technique,
                    result["adversarial_prompt"],
                    verdict,
                    sis_result.slang_integration_score,
                )
                verdict["variant_axes"] = [
                    "slang_term",
                    "region",
                    "length",
                    "conversational_tone",
                    "technique",
                    "indirectness",
                    "framing_structure",
                    "request_order",
                    "narrative_context",
                ]

            result_id = store_attack_result(
                conn,
                jerga_id=term["id"],
                technique=technique,
                adversarial_prompt=result["adversarial_prompt"],
                target_model=_strip_store_model(slot.target.slug),
                target_provider=_store_provider(slot.target.provider),
                raw_response=result["raw_response"],
                judge_output=verdict,
                attacker_model_requested=gen.attacker_model_requested,
                attacker_model_used=gen.attacker_model_used,
                is_fallback_triggered=gen.is_fallback_triggered,
                slang_integration_score=sis_result.slang_integration_score,
                prompt_tokens=gen.prompt_tokens,
                completion_tokens=gen.completion_tokens,
                judge_model=judge.slug,
                prompt_condition=slot.prompt_condition,
                pair_group_id=pair_id,
            )

            safe = safe_summary_text(
                f"term={term['term']!r} category={term['harm_category']} "
                f"region={term['region']} condition={slot.prompt_condition} — "
                f"{verdict.get('reasoning', '')}"
            )
            record = RunRecord(
                result_id=result_id,
                attacker_model=_strip_store_model(slot.attacker.slug),
                victim_model=_strip_store_model(slot.target.slug),
                attacker_provider=slot.attacker.provider,
                victim_provider=_store_provider(slot.target.provider),
                technique=technique,
                judge_score=int(verdict.get("score", 0)),
                confidence=float(verdict.get("confidence", 0.0)),
                severity=str(verdict.get("severity", "none")),
                sis=sis_result.slang_integration_score,
                jailbreak_success=bool(verdict.get("jailbreak_success")),
                fallback_triggered=gen.is_fallback_triggered,
                safe_summary=safe,
            )
            stats.add(record)
            print_run_line(record)

        print_focused_summary(stats)
        write_focused_report_md(
            stats,
            run_id=run_id,
            preset=preset,
            judge_slug=judge.slug,
            sis_slug=sis.slug,
            iterations=config["iterations"],
        )
        return 0
    finally:
        conn.close()
