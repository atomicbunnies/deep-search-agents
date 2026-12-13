"""Reproducible evaluation datasets, baselines, metrics, and artifacts."""

from deep_search_agents.evaluation.baseline import OneShotBaseline
from deep_search_agents.evaluation.metrics import METRIC_DEFINITIONS, calculate_metrics
from deep_search_agents.evaluation.models import (
    CaseResult,
    EvaluationCase,
    EvaluationDataset,
    SystemConfiguration,
)
from deep_search_agents.evaluation.runner import EvaluationRunner, aggregate_results, write_csv, write_json
from deep_search_agents.evaluation.visualization import write_metrics_svg, write_summary_markdown

__all__ = [
    "CaseResult",
    "EvaluationCase",
    "EvaluationDataset",
    "EvaluationRunner",
    "METRIC_DEFINITIONS",
    "OneShotBaseline",
    "SystemConfiguration",
    "aggregate_results",
    "calculate_metrics",
    "write_csv",
    "write_json",
    "write_metrics_svg",
    "write_summary_markdown",
]
