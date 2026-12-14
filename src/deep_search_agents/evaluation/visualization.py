"""Dependency-free tables and SVG plots generated from evaluation results."""

from __future__ import annotations

from collections.abc import Sequence
from html import escape
from pathlib import Path

from deep_search_agents.evaluation.models import CaseResult, EvaluationDataset
from deep_search_agents.evaluation.runner import aggregate_results


PLOTTED_METRICS = (
    "retrieval_coverage",
    "citation_completeness",
    "citation_correctness",
    "source_diversity",
    "duplicate_rate",
    "unsupported_claim_rate",
)


def write_summary_markdown(
    path: str | Path, dataset: EvaluationDataset, results: Sequence[CaseResult]
) -> None:
    """Write traceable findings and failure cases without superiority claims."""

    summary = aggregate_results(results)
    systems = sorted(summary)
    lines = [
        "# Evaluation summary",
        "",
        f"Dataset: `{dataset.name}` version `{dataset.version}`.",
        "",
        "Values below are macro-averages over available case metrics. `n/a` means the required artifact was absent; it is not treated as zero.",
        "",
        "| System | " + " | ".join(PLOTTED_METRICS) + " |",
        "|---|" + "---:|" * len(PLOTTED_METRICS),
    ]
    for system in systems:
        values = [
            "n/a" if summary[system][metric] is None else f"{summary[system][metric]:.3f}"
            for metric in PLOTTED_METRICS
        ]
        lines.append(f"| {system} | " + " | ".join(values) + " |")

    failures = [item for item in results if item.status != "completed"]
    lines.extend(["", "## Failure and incomplete-run analysis", ""])
    if failures:
        for item in failures:
            reason = (item.error or {}).get("message", "research run did not complete")
            lines.append(f"- `{item.system.system_id}` / `{item.case_id}`: {reason}")
    else:
        lines.append("No failed or incomplete runs were recorded.")

    lines.extend(
        [
            "",
            "## Interpretation guardrails",
            "",
            "- These measurements describe the checked-in deterministic corpus unless a different dataset/result file is named.",
            "- Citation correctness validates source linkage only; human review is required for entailment and factual accuracy.",
            "- Differences are descriptive. No superiority claim is justified without repeated live runs and uncertainty analysis.",
            "- Execution time depends on the machine and providers and is retained per case rather than used as a quality score.",
        ]
    )
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_metrics_svg(path: str | Path, results: Sequence[CaseResult]) -> None:
    """Create a labeled grouped bar chart directly from aggregated results."""

    summary = aggregate_results(results)
    systems = sorted(summary)
    width = 1100
    left, top, plot_height = 220, 55, 360
    group_width = 125
    bar_width = max(10, min(28, 85 // max(1, len(systems))))
    plot_width = group_width * len(PLOTTED_METRICS)
    height = 560
    colors = ("#2563eb", "#16a34a", "#ea580c", "#7c3aed", "#0891b2")
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="24" y="28" font-family="sans-serif" font-size="20" font-weight="bold">Evaluation metrics (macro-average)</text>',
    ]
    for tick in range(6):
        value = tick / 5
        y = top + plot_height - value * plot_height
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_width}" y2="{y:.1f}" stroke="#d1d5db"/>')
        parts.append(f'<text x="{left - 10}" y="{y + 4:.1f}" text-anchor="end" font-family="sans-serif" font-size="12">{value:.1f}</text>')

    for metric_index, metric in enumerate(PLOTTED_METRICS):
        group_x = left + metric_index * group_width
        for system_index, system in enumerate(systems):
            value = summary[system][metric]
            x = group_x + 14 + system_index * bar_width
            if value is None:
                parts.append(f'<text x="{x + bar_width / 2:.1f}" y="{top + plot_height - 5}" text-anchor="middle" font-family="sans-serif" font-size="9">n/a</text>')
                continue
            bounded = min(1.0, max(0.0, value))
            bar_height = bounded * plot_height
            y = top + plot_height - bar_height
            parts.append(f'<rect x="{x}" y="{y:.1f}" width="{bar_width - 2}" height="{bar_height:.1f}" fill="{colors[system_index % len(colors)]}"/>')
        label = escape(metric.replace("_", " "))
        parts.append(f'<text x="{group_x + group_width / 2:.1f}" y="{top + plot_height + 22}" text-anchor="middle" font-family="sans-serif" font-size="11" transform="rotate(25 {group_x + group_width / 2:.1f} {top + plot_height + 22})">{label}</text>')

    legend_y = 500
    for index, system in enumerate(systems):
        x = left + index * 180
        parts.append(f'<rect x="{x}" y="{legend_y}" width="14" height="14" fill="{colors[index % len(colors)]}"/>')
        parts.append(f'<text x="{x + 20}" y="{legend_y + 12}" font-family="sans-serif" font-size="12">{escape(system)}</text>')
    parts.append("</svg>")
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(parts) + "\n", encoding="utf-8")


__all__ = ["PLOTTED_METRICS", "write_metrics_svg", "write_summary_markdown"]
