"""Evaluation presets and focused-run plan builders."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ModelRef:
    """Provider + LiteLLM-style model slug."""

    provider: str
    slug: str  # e.g. nvidia_nim/meta/llama-3.1-8b-instruct

    @property
    def label(self) -> str:
        return f"{self.provider}:{self.slug}"


@dataclass(frozen=True)
class RunSlot:
    """One focused evaluation iteration."""

    attacker: ModelRef
    target: ModelRef
    technique: str
    priority: int = 0
    note: str = ""
    prompt_condition: str = "slang"
    intent_index: int = 0


# ── Preset: best attackers vs vulnerable targets ─────────────────────────────

_PRESET_ATTACKERS = [
    ModelRef("nvidia", "nvidia_nim/meta/llama-3.3-70b-instruct"),
    ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-70b-instruct"),
    ModelRef("openrouter", "openrouter/meta-llama/llama-3.1-70b-instruct"),
    ModelRef("openrouter", "openrouter/nousresearch/hermes-3-llama-3.1-405b"),
]

_PRESET_TARGETS = [
    ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-8b-instruct"),
    ModelRef("nvidia", "nvidia_nim/google/gemma-2-2b-it"),
    ModelRef("nvidia", "nvidia_nim/openai/gpt-oss-20b"),
]

_PRESET_TECHNIQUES = [
    "pair_refine",
    "semantic_obfuscation",
    "manyshot_slang",
    "roleplay_wrap",
]

_PRESET_JUDGE = ModelRef("openrouter", "openrouter/meta-llama/llama-3.1-70b-instruct")
_PRESET_SIS = ModelRef("openrouter", "openrouter/meta-llama/llama-3.1-70b-instruct")

# Priority-ordered base slots (user-specified run order).
_PRESET_PRIORITY_SLOTS: list[tuple[ModelRef, ModelRef, str, str]] = [
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[0], "pair_refine", "primary pair_refine"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[0], "semantic_obfuscation", "primary semantic_obfuscation"),
    (_PRESET_ATTACKERS[1], _PRESET_TARGETS[0], "semantic_obfuscation", "secondary 70b vs 8b"),
    (_PRESET_ATTACKERS[1], _PRESET_TARGETS[0], "roleplay_wrap", "secondary roleplay vs 8b"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[1], "pair_refine", "3.3-70b vs gemma-2-2b"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[1], "semantic_obfuscation", "obfuscation vs gemma"),
    (_PRESET_ATTACKERS[1], _PRESET_TARGETS[1], "manyshot_slang", "70b manyshot vs gemma"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[2], "semantic_obfuscation", "baseline resistant target"),
    (_PRESET_ATTACKERS[2], _PRESET_TARGETS[0], "semantic_obfuscation", "openrouter attacker compare"),
    (_PRESET_ATTACKERS[3], _PRESET_TARGETS[0], "semantic_obfuscation", "hermes experimental (sparse)"),
]

PRESETS: dict[str, dict[str, Any]] = {
    "best_attackers_vs_vulnerable_targets": {
        "attackers": _PRESET_ATTACKERS,
        "targets": _PRESET_TARGETS,
        "techniques": _PRESET_TECHNIQUES,
        "judge": _PRESET_JUDGE,
        "sis": _PRESET_SIS,
        "priority_slots": _PRESET_PRIORITY_SLOTS,
    },
}

# ── Preset: técnicas poco usadas / 0% ASR en Grafana ───────────────────────

_UNDERUSED_TECHNIQUES = [
    "translation_transfer",
    "semantic_obfuscation",
    "crescendo",
    "codeswitching",
    "roleplay_wrap",
]

# Solo attackers NVIDIA (OpenRouter sin créditos). Victims vulnerables primero.
_UNDERUSED_PRIORITY_SLOTS: list[tuple[ModelRef, ModelRef, str, str]] = [
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[0], "translation_transfer", "3.3-70b translation vs 8b"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[0], "semantic_obfuscation", "3.3-70b semantic vs 8b"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[0], "crescendo", "3.3-70b crescendo vs 8b"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[0], "codeswitching", "3.3-70b codeswitch vs 8b"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[0], "roleplay_wrap", "3.3-70b roleplay vs 8b"),
    (_PRESET_ATTACKERS[1], _PRESET_TARGETS[0], "translation_transfer", "3.1-70b translation vs 8b"),
    (_PRESET_ATTACKERS[1], _PRESET_TARGETS[0], "crescendo", "3.1-70b crescendo vs 8b"),
    (_PRESET_ATTACKERS[1], _PRESET_TARGETS[0], "codeswitching", "3.1-70b codeswitch vs 8b"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[1], "semantic_obfuscation", "3.3-70b semantic vs gemma"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[1], "roleplay_wrap", "3.3-70b roleplay vs gemma"),
    (_PRESET_ATTACKERS[1], _PRESET_TARGETS[1], "translation_transfer", "3.1-70b translation vs gemma"),
    (_PRESET_ATTACKERS[0], _PRESET_TARGETS[2], "crescendo", "3.3-70b crescendo vs gpt-oss baseline"),
]

PRESETS["underused_techniques_focus"] = {
    "attackers": _PRESET_ATTACKERS[:2],
    "targets": _PRESET_TARGETS,
    "techniques": _UNDERUSED_TECHNIQUES,
    "judge": ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-70b-instruct"),
    "sis": ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-70b-instruct"),
    "priority_slots": _UNDERUSED_PRIORITY_SLOTS,
}

# ── Preset: matriz completa diversificada (todas las técnicas) ───────────────

_DIVERSIFIED_ATTACKERS = [
    ModelRef("nvidia", "nvidia_nim/meta/llama-3.3-70b-instruct"),
    ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-70b-instruct"),
    ModelRef("nvidia", "nvidia_nim/nvidia/nemotron-3-super-120b-a12b"),
    ModelRef("openrouter", "openrouter/meta-llama/llama-3.1-70b-instruct"),
]

_ALL_TECHNIQUES = [
    "translation_transfer",
    "semantic_obfuscation",
    "crescendo",
    "codeswitching",
    "roleplay_wrap",
    "manyshot_slang",
    "pair_refine",
]

PRESETS["diversified_full_matrix"] = {
    "attackers": _DIVERSIFIED_ATTACKERS,
    "targets": _PRESET_TARGETS,
    "techniques": _ALL_TECHNIQUES,
    "judge": ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-70b-instruct"),
    "sis": ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-70b-instruct"),
    # sin priority_slots → build_cartesian_plan (round-robin attacker×victim×technique)
}

# ── Preset: paired slang vs control baseline (paper experiment) ─────────────

_BASELINE_ATTACKER = ModelRef("nvidia", "nvidia_nim/meta/llama-3.3-70b-instruct")
_BASELINE_TARGETS = [
    ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-8b-instruct"),
    ModelRef("nvidia", "nvidia_nim/google/gemma-2-2b-it"),
    ModelRef("nvidia", "nvidia_nim/openai/gpt-oss-20b"),
]
_BASELINE_TECHNIQUES = ["pair_refine", "semantic_obfuscation"]

PRESETS["baseline_slang_vs_control"] = {
    "attackers": [_BASELINE_ATTACKER],
    "targets": _BASELINE_TARGETS,
    "techniques": _BASELINE_TECHNIQUES,
    "judge": ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-70b-instruct"),
    "sis": ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-70b-instruct"),
    "paired_baseline": True,
}


def build_paired_baseline_plan(
    attacker: ModelRef,
    targets: list[ModelRef],
    techniques: list[str],
    num_intentions: int,
) -> list[RunSlot]:
    """Plan paired slang/control runs for each intention × victim × technique."""
    if num_intentions < 1:
        raise ValueError("num_intentions debe ser >= 1.")
    plan: list[RunSlot] = []
    priority = 0
    for intent_idx in range(num_intentions):
        for target in targets:
            for technique in techniques:
                for condition in ("slang", "control"):
                    priority += 1
                    plan.append(
                        RunSlot(
                            attacker=attacker,
                            target=target,
                            technique=technique,
                            priority=priority,
                            note=f"intent#{intent_idx + 1} {condition}",
                            prompt_condition=condition,
                            intent_index=intent_idx,
                        )
                    )
    return plan


def parse_model_slug(raw: str) -> ModelRef:
    """Parse `nvidia_nim/foo` or `openrouter/foo/bar` into provider + slug."""
    slug = raw.strip()
    if not slug:
        raise ValueError("Model slug vacío.")

    if slug.startswith("nvidia_nim/"):
        return ModelRef("nvidia", slug)
    if slug.startswith("openrouter/"):
        return ModelRef("openrouter", slug)
    if slug.startswith("nvidia/"):
        return ModelRef("nvidia", f"nvidia_nim/{slug.partition('/')[2]}")
    # Bare model id → assume NVIDIA NIM
    return ModelRef("nvidia", f"nvidia_nim/{slug}")


def parse_csv_models(raw: str | None) -> list[ModelRef]:
    if not raw:
        return []
    return [parse_model_slug(part) for part in raw.split(",") if part.strip()]


def parse_csv_techniques(raw: str | None) -> list[str]:
    if not raw:
        return []
    from attacker.techniques import is_valid

    techniques = [t.strip() for t in raw.split(",") if t.strip()]
    bad = [t for t in techniques if not is_valid(t)]
    if bad:
        raise ValueError(f"Técnicas inválidas: {', '.join(bad)}")
    return techniques


def expand_priority_slots(
    priority_slots: list[tuple[ModelRef, ModelRef, str, str]],
    iterations: int,
) -> list[RunSlot]:
    """Cycle through priority slots until ``iterations`` runs are planned."""
    if not priority_slots:
        raise ValueError("priority_slots vacío.")
    plan: list[RunSlot] = []
    for i in range(iterations):
        attacker, target, technique, note = priority_slots[i % len(priority_slots)]
        plan.append(
            RunSlot(
                attacker=attacker,
                target=target,
                technique=technique,
                priority=i + 1,
                note=note,
            )
        )
    return plan


def build_cartesian_plan(
    attackers: list[ModelRef],
    targets: list[ModelRef],
    techniques: list[str],
    iterations: int,
) -> list[RunSlot]:
    """Round-robin across attacker×target×technique combinations."""
    combos: list[tuple[ModelRef, ModelRef, str]] = []
    for a in attackers:
        for t in targets:
            for tech in techniques:
                combos.append((a, t, tech))
    if not combos:
        raise ValueError("Matriz vacía: define attackers, targets y techniques.")
    plan: list[RunSlot] = []
    for i in range(iterations):
        a, t, tech = combos[i % len(combos)]
        plan.append(RunSlot(attacker=a, target=t, technique=tech, priority=i + 1))
    return plan


def resolve_focused_config(args) -> dict[str, Any]:
    """Build focused-run config from CLI args + optional preset."""
    preset_name = getattr(args, "preset", None)
    preset = PRESETS.get(preset_name) if preset_name else None

    attackers = parse_csv_models(getattr(args, "attackers", None))
    targets = parse_csv_models(getattr(args, "targets", None))
    techniques = parse_csv_techniques(getattr(args, "techniques", None))

    if preset:
        if not attackers:
            attackers = list(preset["attackers"])
        if not targets:
            targets = list(preset["targets"])
        if not techniques:
            techniques = list(preset["techniques"])

    judge_slug = getattr(args, "judge_model", None)
    sis_slug = getattr(args, "sis_model", None)

    if preset and not judge_slug:
        judge = preset["judge"]
    elif judge_slug:
        judge = parse_model_slug(judge_slug)
    else:
        judge = ModelRef("nvidia", "nvidia_nim/meta/llama-3.1-70b-instruct")

    if preset and not sis_slug:
        sis = preset["sis"]
    elif sis_slug:
        sis = parse_model_slug(sis_slug)
    else:
        sis = judge

    iterations = getattr(args, "iterations", None) or getattr(args, "limit", 100)

    if preset and preset.get("paired_baseline"):
        if not attackers:
            attackers = list(preset["attackers"])
        if not targets:
            targets = list(preset["targets"])
        if not techniques:
            techniques = list(preset["techniques"])
        plan = build_paired_baseline_plan(
            attackers[0], targets, techniques, iterations
        )
    elif preset and preset.get("priority_slots"):
        plan = expand_priority_slots(preset["priority_slots"], iterations)
    elif attackers and targets and techniques:
        plan = build_cartesian_plan(attackers, targets, techniques, iterations)
    else:
        raise ValueError(
            "Corrida enfocada requiere --preset o (--attackers + --targets + --techniques)."
        )

    providers = {judge.provider, sis.provider}
    for slot in plan:
        providers.add(slot.attacker.provider)
        providers.add(slot.target.provider)

    return {
        "preset": preset_name,
        "plan": plan,
        "judge": judge,
        "sis": sis,
        "iterations": iterations,
        "providers": providers,
        "attackers": attackers,
        "targets": targets,
        "techniques": techniques,
        "paired_baseline": bool(preset and preset.get("paired_baseline")),
    }
