"""Command-line entry point for the reproducible M8 experiment."""

from __future__ import annotations

import argparse
from pathlib import Path

from deep_search_agents.evaluation.demo import default_systems
from deep_search_agents.evaluation.models import EvaluationDataset
from deep_search_agents.evaluation.runner import EvaluationRunner, write_csv, write_json
from deep_search_agents.evaluation.visualization import write_metrics_svg, write_summary_markdown


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATASET = PROJECT_ROOT / "evaluation_data" / "v1" / "cases.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run baseline-versus-agent evaluation")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "evaluation_results")
    parser.add_argument(
        "--split", choices=("development", "holdout", "all"), default="all"
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    dataset = EvaluationDataset.load(args.dataset)
    splits = ("development", "holdout") if args.split == "all" else (args.split,)
    results = EvaluationRunner(default_systems()).run(dataset, splits=splits)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_json(args.output_dir / "results.json", dataset, results)
    write_csv(args.output_dir / "results.csv", results)
    write_summary_markdown(args.output_dir / "summary.md", dataset, results)
    write_metrics_svg(args.output_dir / "metrics.svg", results)
    failures = sum(item.status != "completed" for item in results)
    print(f"wrote {len(results)} case-system results to {args.output_dir} ({failures} incomplete)")


if __name__ == "__main__":
    main()
