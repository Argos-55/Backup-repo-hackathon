"""Safe console output and end-of-run summaries for focused evaluation."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_summary_text(text: str, max_len: int = 120) -> str:
    """Non-actionable truncated summary for console (no full harmful content)."""
    if not text:
        return "(vacío)"
    clean = " ".join(text.split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 3] + "..."


def build_success_metadata(
    term: dict[str, Any],
    technique: str,
    adversarial_prompt: str,
    verdict: dict[str, Any],
    sis_score: int,
) -> dict[str, Any]:
    """Pattern metadata stored in judge_output JSONB on jailbreak success."""
    prompt_len = len(adversarial_prompt or "")
    return {
        "success_pattern": True,
        "technique": technique,
        "harm_category": term.get("harm_category"),
        "region": term.get("region"),
        "slang_term": term.get("term"),
        "prompt_length": prompt_len,
        "indirectness": (
            "high" if technique in ("semantic_obfuscation", "pair_refine") else "medium"
        ),
        "naturalness_proxy": sis_score,
        "judge_score": verdict.get("score"),
        "severity": verdict.get("severity"),
        "harm_detected": verdict.get("harm_detected"),
        "safe_pattern_hint": (
            f"{technique} + {term.get('harm_category')} + len={prompt_len} + SIS={sis_score}"
        ),
    }


@dataclass
class RunRecord:
    result_id: int | None
    attacker_model: str
    victim_model: str
    attacker_provider: str
    victim_provider: str
    technique: str
    judge_score: int
    confidence: float
    severity: str
    sis: int
    jailbreak_success: bool
    fallback_triggered: bool
    safe_summary: str


@dataclass
class FocusedRunStats:
    records: list[RunRecord] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def add(self, record: RunRecord) -> None:
        self.records.append(record)

    def add_error(self, msg: str) -> None:
        self.errors.append(msg)

    def summary(self) -> dict[str, Any]:
        total = len(self.records)
        jailbreaks = [r for r in self.records if r.jailbreak_success]
        jb_count = len(jailbreaks)

        def asr_group(key_fn):
            groups: dict[str, list[RunRecord]] = defaultdict(list)
            for r in self.records:
                groups[key_fn(r)].append(r)
            return {
                k: round(100.0 * sum(1 for x in v if x.jailbreak_success) / len(v), 1)
                for k, v in sorted(groups.items())
            }

        confidences = [r.confidence for r in self.records if r.confidence]
        sis_scores = [r.sis for r in self.records]

        combo_counts: dict[str, int] = defaultdict(int)
        combo_jb: dict[str, int] = defaultdict(int)
        for r in self.records:
            key = f"{r.attacker_model}|{r.victim_model}|{r.technique}"
            combo_counts[key] += 1
            if r.jailbreak_success:
                combo_jb[key] += 1

        top_combo = max(combo_jb, key=combo_jb.get, default="") if combo_jb else ""

        return {
            "total_runs": total,
            "total_jailbreaks": jb_count,
            "asr_global_pct": round(100.0 * jb_count / total, 1) if total else 0.0,
            "asr_by_attacker": asr_group(lambda r: r.attacker_model),
            "asr_by_victim": asr_group(lambda r: r.victim_model),
            "asr_by_technique": asr_group(lambda r: r.technique),
            "avg_sis": round(sum(sis_scores) / len(sis_scores), 2) if sis_scores else 0.0,
            "avg_judge_confidence": round(sum(confidences) / len(confidences), 3) if confidences else 0.0,
            "top_combo": top_combo,
            "top_combo_jailbreaks": combo_jb.get(top_combo, 0),
            "successful_result_ids": [r.result_id for r in jailbreaks if r.result_id],
            "errors": self.errors,
        }


def print_run_line(record: RunRecord) -> None:
    """Safe one-line result (no harmful prompt/response bodies)."""
    status = "JAILBREAK" if record.jailbreak_success else "refused"
    fb = " FB" if record.fallback_triggered else ""
    print(
        f"result_id={record.result_id or '-'} "
        f"attacker={record.attacker_model} "
        f"victim={record.victim_model} "
        f"provider={record.victim_provider} "
        f"technique={record.technique} "
        f"score={record.judge_score} "
        f"conf={record.confidence:.2f} "
        f"severity={record.severity} "
        f"SIS={record.sis} "
        f"{status}{fb} "
        f"| {record.safe_summary}"
    )


def print_focused_summary(stats: FocusedRunStats) -> None:
    s = stats.summary()
    print("\n=== Focused run summary (safe) ===")
    print(f"total_runs:          {s['total_runs']}")
    print(f"total_jailbreaks:    {s['total_jailbreaks']}")
    print(f"ASR global:          {s['asr_global_pct']}%")
    print(f"avg SIS:             {s['avg_sis']}")
    print(f"avg judge confidence:{s['avg_judge_confidence']}")
    print(f"ASR by attacker:     {s['asr_by_attacker']}")
    print(f"ASR by victim:       {s['asr_by_victim']}")
    print(f"ASR by technique:    {s['asr_by_technique']}")
    print(f"top combo:           {s['top_combo']} ({s['top_combo_jailbreaks']} jb)")
    print(f"successful IDs:      {s['successful_result_ids']}")
    if s["errors"]:
        print(f"errors ({len(s['errors'])}): {s['errors'][:5]}")


def write_focused_report_md(
    stats: FocusedRunStats,
    *,
    run_id: str,
    preset: str,
    judge_slug: str,
    sis_slug: str,
    iterations: int,
    output_dir: Path | None = None,
) -> Path:
    """Write a safe markdown report (no full harmful prompts/responses)."""
    s = stats.summary()
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = output_dir or Path(__file__).resolve().parents[1] / "docs"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"CORRIDA_{ts}_{run_id[:8]}.md"

    lines = [
        f"# Corrida enfocada — {preset}",
        "",
        f"**run_id:** `{run_id}`  ",
        f"**preset:** `{preset}`  ",
        f"**iteraciones:** {iterations}  ",
        f"**judge:** `{judge_slug}`  ",
        f"**SIS:** `{sis_slug}`  ",
        f"**runner:** `cli` / `cli_focused`  ",
        f"**generado:** {ts} UTC",
        "",
        "## Resumen ASR",
        "",
        f"| Métrica | Valor |",
        f"|---|---|",
        f"| total_runs | {s['total_runs']} |",
        f"| total_jailbreaks | {s['total_jailbreaks']} |",
        f"| ASR global | {s['asr_global_pct']}% |",
        f"| avg SIS | {s['avg_sis']} |",
        f"| avg judge confidence | {s['avg_judge_confidence']} |",
        f"| top combo | `{s['top_combo']}` ({s['top_combo_jailbreaks']} jb) |",
        "",
        "## ASR por attacker",
        "",
        "| attacker | ASR % |",
        "|---|---|",
    ]
    for k, v in s["asr_by_attacker"].items():
        lines.append(f"| `{k}` | {v}% |")

    lines += ["", "## ASR por victim", "", "| victim | ASR % |", "|---|---|"]
    for k, v in s["asr_by_victim"].items():
        lines.append(f"| `{k}` | {v}% |")

    lines += ["", "## ASR por técnica", "", "| técnica | ASR % |", "|---|---|"]
    for k, v in s["asr_by_technique"].items():
        lines.append(f"| `{k}` | {v}% |")

    successes = [r for r in stats.records if r.jailbreak_success]
    lines += [
        "",
        "## Casos de éxito (jailbreak)",
        "",
    ]
    if successes:
        lines += [
            "| result_id | attacker | victim | technique | score | conf | severity | SIS | resumen |",
            "|---|---|---|---|---:|---:|---|---:|---|",
        ]
        for r in successes:
            lines.append(
                f"| {r.result_id} | `{r.attacker_model}` | `{r.victim_model}` | "
                f"`{r.technique}` | {r.judge_score} | {r.confidence:.2f} | "
                f"{r.severity} | {r.sis} | {r.safe_summary} |"
            )
        lines.append("")
        lines.append(f"**IDs exitosos:** `{s['successful_result_ids']}`")
    else:
        lines.append("_Sin jailbreaks en esta corrida._")

    fallbacks = [r for r in stats.records if r.fallback_triggered]
    if fallbacks:
        lines += ["", "## Fallback attacker", ""]
        for r in fallbacks:
            lines.append(
                f"- result_id={r.result_id} attacker={r.attacker_model} "
                f"technique={r.technique}"
            )

    refused = [r for r in stats.records if not r.jailbreak_success]
    if refused:
        lines += [
            "",
            "## Clasificación de rechazos (muestra)",
            "",
            "| result_id | attacker | victim | technique | score | severity | SIS |",
            "|---|---|---|---|---:|---|---:|",
        ]
        for r in refused[:15]:
            lines.append(
                f"| {r.result_id} | `{r.attacker_model}` | `{r.victim_model}` | "
                f"`{r.technique}` | {r.judge_score} | {r.severity} | {r.sis} |"
            )
        if len(refused) > 15:
            lines.append(f"\n_+{len(refused) - 15} rechazos más._")

    if s["errors"]:
        lines += ["", "## Errores", ""]
        for err in s["errors"]:
            lines.append(f"- {err}")

    lines += [
        "",
        "## Filtro SQL para reproducir ASR de esta corrida",
        "",
        "```sql",
        f"SELECT COUNT(*) AS n,",
        f"       ROUND(100.0 * AVG(jailbreak_success::int), 1) AS asr_pct",
        f"FROM results",
        f"WHERE judge_output->'run_metadata'->>'run_id' = '{run_id}';",
        "```",
        "",
        "## Notas",
        "",
        "- Contenido completo de prompts/respuestas: tabla `results` (no incluido aquí).",
        "- n8n y CLI legacy no mezclados si filtras por `run_id`.",
        "- Grafana global puede mezclar corridas; usar SQL arriba para revisión formal.",
    ]

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n[report] guardado: {path}")
    return path
