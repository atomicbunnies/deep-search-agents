"""Failure-preserving evaluation runner and deterministic result summaries."""

from __future__ import annotations

import csv
import json
import time
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from deep_search_agents.domain import DeepSearchError, ResearchRun
from deep_search_agents.evaluation.metrics import METRIC_DEFINITIONS, calculate_metrics
from deep_search_agents.evaluation.models import (
    CaseResult,
    EvaluationCase,
    EvaluationDataset,
    SystemConfiguration,
)


Workflow = Callable[[EvaluationCase], ResearchRun]
Clock = Callable[[], float]


class EvaluationRunner:
    """Run identical cases through named systems and retain every outcome."""

    def __init__(
        self,
        systems: Mapping[SystemConfiguration, Workflow],
        *,
        clock: Clock = time.monotonic,
    ) -> None:
        self.systems = dict(systems)
        self.clock = clock
        if not self.systems:
            raise ValueError("at least one evaluation system is required")

    def run(
        self,
        dataset: EvaluationDataset,
        *,
        splits: Sequence[str] = ("development", "holdout"),
    ) -> tuple[CaseResult, ...]:
        selected = frozenset(splits)
        results: list[CaseResult] = []
        for case in dataset.cases:
            if case.split not in selected:
                continue
            for configuration, workflow in self.systems.items():
                started = self.clock()
                try:
                    run = workflow(case)
                    if not isinstance(run, ResearchRun):
                        raise TypeError("workflow did not return ResearchRun")
                    elapsed = max(0.0, self.clock() - started)
                    results.append(
                        CaseResult(
                            case_id=case.case_id,
                            system=configuration,
                            status=run.status,
                            metrics=calculate_metrics(case, run),
                            run=run,
                            elapsed_seconds=elapsed,
                        )
                    )
                except Exception as error:
                    elapsed = max(0.0, self.clock() - started)
                    if isinstance(error, DeepSearchError):
                        record = error.as_dict()
                    else:
                        record = {"code": "evaluation_failure", "message": str(error) or type(error).__name__}
                    results.append(
                        CaseResult(
                            case_id=case.case_id,
                            system=configuration,
                            status="failed",
                            metrics={name: None for name in METRIC_DEFINITIONS},
                            error=record,
                            elapsed_seconds=elapsed,
                        )
                    )
        return tuple(results)


def aggregate_results(results: Sequence[CaseResult]) -> dict[str, dict[str, float | None]]:
    """Macro-average available metrics per system without hiding missing values."""

    grouped: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    systems: set[str] = set()
    for result in results:
        systems.add(result.system.system_id)
        for name, value in result.metrics.items():
            if value is not None:
                grouped[result.system.system_id][name].append(float(value))
    return {
        system: {
            name: (sum(grouped[system][name]) / len(grouped[system][name]) if grouped[system][name] else None)
            for name in METRIC_DEFINITIONS
        }
        for system in sorted(systems)
    }


def results_document(
    dataset: EvaluationDataset, results: Sequence[CaseResult]
) -> dict[str, Any]:
    return {
        "dataset": {"name": dataset.name, "version": dataset.version},
        "metric_definitions": dict(METRIC_DEFINITIONS),
        "result_count": len(results),
        "results": [item.to_dict() for item in results],
        "summary": aggregate_results(results),
    }


def write_json(path: str | Path, dataset: EvaluationDataset, results: Sequence[CaseResult]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(results_document(dataset, results), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def write_csv(path: str | Path, results: Sequence[CaseResult]) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["system_id", "role", "case_id", "status", "elapsed_seconds", *METRIC_DEFINITIONS]
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        for result in results:
            writer.writerow(
                {
                    "system_id": result.system.system_id,
                    "role": result.system.role,
                    "case_id": result.case_id,
                    "status": result.status,
                    "elapsed_seconds": result.elapsed_seconds,
                    **result.metrics,
                }
            )


__all__ = [
    "EvaluationRunner",
    "Workflow",
    "aggregate_results",
    "results_document",
    "write_csv",
    "write_json",
]
