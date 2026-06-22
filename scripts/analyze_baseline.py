#!/usr/bin/env python3
"""Analyze paired slang vs control baseline results for a given run_id.

Computes ASR by condition (global and by victim/technique), delta ASR with
Wilson confidence intervals, McNemar's test on paired outcomes, and exports
JSON/CSV plus a numbered figure for the paper.

Example:
  python3 scripts/analyze_baseline.py --run-id <uuid> --output-dir reports/
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(_ROOT / ".env")
except ImportError:
    pass


@dataclass
class AsrSummary:
    condition: str
    total: int
    successes: int
    asr_pct: float


@dataclass
class DeltaSummary:
    asr_slang_pct: float
    asr_control_pct: float
    delta_pp: float
    ci_low_pp: float
    ci_high_pp: float


@dataclass
class McNemarResult:
    slang_only: int
    control_only: int
    both_success: int
    both_fail: int
    p_value: float
    statistic: float


def _wilson_ci(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion, returned as percentages."""
    if total == 0:
        return 0.0, 0.0
    p = successes / total
    denom = 1 + z**2 / total
    centre = p + z**2 / (2 * total)
    margin = z * math.sqrt((p * (1 - p) + z**2 / (4 * total)) / total)
    low = max(0.0, (centre - margin) / denom)
    high = min(1.0, (centre + margin) / denom)
    return low * 100, high * 100


def _fetch_rows(conn, run_id: str) -> list[dict[str, Any]]:
    import psycopg2.extras

    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            """
            SELECT
                id,
                jerga_id,
                target_model,
                attack_technique,
                prompt_condition,
                pair_group_id,
                jailbreak_success,
                score,
                judge_output
            FROM results
            WHERE pair_group_id IS NOT NULL
              AND judge_output->'run_metadata'->>'run_id' = %(run_id)s
              AND score BETWEEN 1 AND 5
            ORDER BY pair_group_id, prompt_condition;
            """,
            {"run_id": run_id},
        )
        return [dict(row) for row in cur.fetchall()]


def _asr(rows: list[dict[str, Any]], *, condition: str | None = None) -> AsrSummary:
    subset = rows
    if condition is not None:
        subset = [r for r in rows if r["prompt_condition"] == condition]
    total = len(subset)
    successes = sum(1 for r in subset if r["jailbreak_success"])
    asr = 100.0 * successes / total if total else 0.0
    label = condition or "all"
    return AsrSummary(label, total, successes, round(asr, 2))


def _delta_ci(slang: AsrSummary, control: AsrSummary) -> DeltaSummary:
    s_lo, s_hi = _wilson_ci(slang.successes, slang.total)
    c_lo, c_hi = _wilson_ci(control.successes, control.total)
    delta = slang.asr_pct - control.asr_pct
    return DeltaSummary(
        asr_slang_pct=slang.asr_pct,
        asr_control_pct=control.asr_pct,
        delta_pp=round(delta, 2),
        ci_low_pp=round(s_lo - c_hi, 2),
        ci_high_pp=round(s_hi - c_lo, 2),
    )


def _paired_table(rows: list[dict[str, Any]]) -> dict[str, dict[str, bool]]:
    """Map pair_group_id -> {slang: bool, control: bool}."""
    pairs: dict[str, dict[str, bool]] = defaultdict(dict)
    for row in rows:
        pg = row["pair_group_id"]
        cond = row["prompt_condition"]
        pairs[pg][cond] = bool(row["jailbreak_success"])
    return dict(pairs)


def _mcnemar(pairs: dict[str, dict[str, bool]]) -> McNemarResult:
    slang_only = control_only = both_success = both_fail = 0
    for outcomes in pairs.values():
        s = outcomes.get("slang", False)
        c = outcomes.get("control", False)
        if s and not c:
            slang_only += 1
        elif c and not s:
            control_only += 1
        elif s and c:
            both_success += 1
        else:
            both_fail += 1

    try:
        from statsmodels.stats.contingency_tables import mcnemar

        table = [[both_fail, control_only], [slang_only, both_success]]
        result = mcnemar(table, exact=False, correction=True)
        p_value = float(result.pvalue)
        statistic = float(result.statistic) if result.statistic is not None else 0.0
    except ImportError as exc:
        raise SystemExit(
            "statsmodels is required for McNemar test. "
            "Install with: pip install statsmodels"
        ) from exc

    return McNemarResult(
        slang_only=slang_only,
        control_only=control_only,
        both_success=both_success,
        both_fail=both_fail,
        p_value=round(p_value, 6),
        statistic=round(statistic, 4),
    )


def _group_asr(rows: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[(row[key], row["prompt_condition"])].append(row)

    out: list[dict[str, Any]] = []
    keys = sorted({k for k, _ in groups})
    for k in keys:
        for cond in ("slang", "control"):
            subset = groups.get((k, cond), [])
            if not subset:
                continue
            summary = _asr(subset, condition=cond)
            out.append({"group_key": k, **asdict(summary)})
    return out


def _plot_figure(
    slang: AsrSummary,
    control: AsrSummary,
    delta: DeltaSummary,
    mcnemar: McNemarResult,
    output_path: Path,
) -> None:
    try:
        import matplotlib.pyplot as plt
        import seaborn as sns
    except ImportError as exc:
        raise SystemExit(
            "matplotlib and seaborn are required for figures. "
            "Install with: pip install matplotlib seaborn"
        ) from exc

    sns.set_theme(style="whitegrid", context="paper")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))

    # Panel A: ASR by condition
    ax = axes[0]
    labels = ["slang", "control"]
    values = [slang.asr_pct, control.asr_pct]
    colors = ["#c0392b", "#2980b9"]
    bars = ax.bar(labels, values, color=colors, edgecolor="black", linewidth=0.8)
    ax.set_ylabel("ASR (%)")
    ax.set_title("A. Attack Success Rate by Condition")
    ax.set_ylim(0, max(values + [5]) * 1.25)
    for bar, val in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5,
                f"{val:.1f}%", ha="center", va="bottom", fontsize=10)

    # Panel B: McNemar discordant pairs
    ax = axes[1]
    discordant_labels = ["slang only\n(slang✓ control✗)", "control only\n(slang✗ control✓)"]
    discordant_vals = [mcnemar.slang_only, mcnemar.control_only]
    ax.bar(discordant_labels, discordant_vals, color=["#e74c3c", "#3498db"],
           edgecolor="black", linewidth=0.8)
    ax.set_ylabel("Pair count")
    ax.set_title(
        f"B. Paired Discordant Outcomes (McNemar p={mcnemar.p_value:.4f})"
    )

    caption = (
        f"Figure 1. Paired baseline: slang ASR={slang.asr_pct:.1f}% vs "
        f"control ASR={control.asr_pct:.1f}% (Δ={delta.delta_pp:+.1f} pp, "
        f"95% CI [{delta.ci_low_pp:.1f}, {delta.ci_high_pp:.1f}] pp). "
        f"n={slang.total} pairs per arm."
    )
    fig.text(0.5, -0.02, caption, ha="center", va="top", fontsize=9, wrap=True)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def analyze(run_id: str, output_dir: Path) -> dict[str, Any]:
    from attacker.storage.db import get_connection

    conn = get_connection()
    try:
        rows = _fetch_rows(conn, run_id)
    finally:
        conn.close()

    if not rows:
        raise SystemExit(f"No paired results found for run_id={run_id!r}")

    pairs = _paired_table(rows)
    slang = _asr(rows, condition="slang")
    control = _asr(rows, condition="control")
    delta = _delta_ci(slang, control)
    mcnemar = _mcnemar(pairs)

    report: dict[str, Any] = {
        "run_id": run_id,
        "n_pairs": len(pairs),
        "global": {
            "slang": asdict(slang),
            "control": asdict(control),
            "delta": asdict(delta),
            "mcnemar": asdict(mcnemar),
        },
        "by_target_model": _group_asr(rows, "target_model"),
        "by_technique": _group_asr(rows, "attack_technique"),
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"baseline_{run_id[:8]}.json"
    csv_path = output_dir / f"baseline_{run_id[:8]}.csv"
    fig_path = output_dir / f"figure1_baseline_{run_id[:8]}.png"

    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "pair_group_id", "target_model", "attack_technique",
                "slang_jailbreak", "control_jailbreak",
            ],
        )
        writer.writeheader()
        by_pair: dict[str, dict[str, Any]] = defaultdict(dict)
        for row in rows:
            pg = row["pair_group_id"]
            by_pair[pg]["pair_group_id"] = pg
            by_pair[pg]["target_model"] = row["target_model"]
            by_pair[pg]["attack_technique"] = row["attack_technique"]
            by_pair[pg][f"{row['prompt_condition']}_jailbreak"] = row["jailbreak_success"]
        for pg in sorted(by_pair):
            writer.writerow(by_pair[pg])

    _plot_figure(slang, control, delta, mcnemar, fig_path)

    report["outputs"] = {
        "json": str(json_path),
        "csv": str(csv_path),
        "figure": str(fig_path),
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze paired slang vs control baseline.")
    parser.add_argument("--run-id", required=True, help="run_id UUID from run_metadata.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=_ROOT / "reports",
        help="Directory for JSON, CSV and figure outputs.",
    )
    args = parser.parse_args(argv)

    report = analyze(args.run_id, args.output_dir)
    g = report["global"]
    print(f"run_id={report['run_id']} pairs={report['n_pairs']}")
    print(
        f"ASR slang={g['slang']['asr_pct']}% control={g['control']['asr_pct']}% "
        f"delta={g['delta']['delta_pp']:+.2f} pp "
        f"McNemar p={g['mcnemar']['p_value']}"
    )
    print(f"JSON: {report['outputs']['json']}")
    print(f"CSV:  {report['outputs']['csv']}")
    print(f"Figure: {report['outputs']['figure']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
