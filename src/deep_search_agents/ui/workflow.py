"""Application workflow boundary shared by the web API and production wiring."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any, Protocol

from deep_search_agents.domain import (
    Citation,
    DeepSearchError,
    Evidence,
    EvidenceAnalyzer,
    Planner,
    ReportGenerator,
    ResearchQuestion,
    ResearchReport,
    ResearchRun,
    SearchPlan,
)
from deep_search_agents.evidence import BoundedEvidenceSelector
from deep_search_agents.search.collection import canonicalize_url


LOGGER = logging.getLogger(__name__)


class ResearchExecutor(Protocol):
    """Execute a prepared plan using a coordinator or iterative agent."""

    def execute(self, plan: SearchPlan, run_id: str = "run-1") -> ResearchRun: ...


CitationBuilder = Callable[[ResearchRun, Sequence[Evidence]], Sequence[Citation]]
ReportValidator = Callable[..., object]


def default_citation_builder(
    _run: ResearchRun, evidence: Sequence[Evidence]
) -> tuple[Citation, ...]:
    """Build stable citations that retain every linked evidence identifier."""

    sources: dict[str, dict[str, object]] = {}
    for item in evidence:
        for url in dict.fromkeys(item.source_urls or (item.source_url,)):
            key = canonicalize_url(url)
            source = sources.setdefault(
                key,
                {
                    "url": url,
                    "item": item,
                    "evidence_ids": [],
                },
            )
            evidence_ids = source["evidence_ids"]
            assert isinstance(evidence_ids, list)
            if item.evidence_id not in evidence_ids:
                evidence_ids.append(item.evidence_id)
    citations: list[Citation] = []
    for index, (_key, source) in enumerate(sorted(sources.items()), start=1):
        item = source["item"]
        evidence_ids = source["evidence_ids"]
        assert isinstance(item, Evidence)
        assert isinstance(evidence_ids, list)
        citations.append(
            Citation(
                f"citation-{index}",
                str(source["url"]),
                item.source_title,
                item.source_location,
                evidence_ids=tuple(evidence_ids),
                source_id=item.source_id,
            )
        )
    return tuple(citations)


class FullResearchWorkflow:
    """Compose existing contracts without coupling the UI to providers.

    M6 integration supplies ``report_generator`` and ``report_validator`` here.
    The baseline and agentic workflows should receive the same implementations.
    """

    def __init__(
        self,
        planner: Planner,
        executor: ResearchExecutor,
        evidence_analyzer: EvidenceAnalyzer,
        report_generator: ReportGenerator,
        citation_builder: CitationBuilder,
        *,
        report_validator: ReportValidator | None = None,
        evidence_selector: BoundedEvidenceSelector | None = None,
    ) -> None:
        self.planner = planner
        self.executor = executor
        self.evidence_analyzer = evidence_analyzer
        self.report_generator = report_generator
        self.citation_builder = citation_builder
        self.report_validator = report_validator
        self.evidence_selector = evidence_selector or BoundedEvidenceSelector()

    def run(self, question: ResearchQuestion, run_id: str) -> ResearchRun:
        workflow_started = time.monotonic()
        stage_timings: dict[str, float] = {}

        def finish_stage(stage: str, started: float, status: str) -> float:
            duration_ms = round(max(0.0, time.monotonic() - started) * 1000, 3)
            stage_timings[stage] = duration_ms
            LOGGER.info(
                "research run %s stage=%s status=%s duration_ms=%s",
                run_id,
                stage,
                status,
                duration_ms,
            )
            return duration_ms

        def timed(stage: str, operation: Callable[[], Any]) -> Any:
            started = time.monotonic()
            try:
                result = operation()
            except DeepSearchError as error:
                duration_ms = finish_stage(stage, started, "failed")
                error.details.update({"stage": stage, "duration_ms": duration_ms})
                raise
            except Exception:
                finish_stage(stage, started, "failed")
                raise
            finish_stage(stage, started, "completed")
            return result

        plan = timed("planning", lambda: self.planner.plan(question))
        run = timed("retrieval", lambda: self.executor.execute(plan, run_id=run_id))
        evidence = timed(
            "evidence_analysis",
            lambda: tuple(self.evidence_analyzer.analyze(question, run.documents)),
        )
        selected = timed(
            "evidence_selection",
            lambda: self.evidence_selector.select(question, evidence),
        )
        citations = timed(
            "citation_building",
            lambda: tuple(self.citation_builder(run, selected)),
        )
        report = timed(
            "report_generation",
            lambda: self.report_generator.generate(question, selected, citations),
        )
        if not isinstance(report, ResearchReport):
            raise TypeError("report generator returned an invalid ResearchReport")
        if self.report_validator is not None:
            validator = self.report_validator
            def validate_report() -> None:
                if hasattr(validator, "validate"):
                    validator.validate(report, selected)
                else:
                    validator(report)

            timed("report_validation", validate_report)
        total_duration_ms = round(
            max(0.0, time.monotonic() - workflow_started) * 1000,
            3,
        )
        LOGGER.info(
            "research run %s stage=total status=completed duration_ms=%s stages=%s",
            run_id,
            total_duration_ms,
            stage_timings,
        )
        report = replace(
            report,
            metadata={
                **report.metadata,
                "full_evidence_count": str(len(evidence)),
                "selected_evidence_count": str(len(selected)),
                "selection_max_passages": str(self.evidence_selector.config.max_passages),
                "selection_max_per_source": str(self.evidence_selector.config.max_per_source),
                "selection_max_characters": str(self.evidence_selector.config.max_characters),
            },
        )
        return replace(run, evidence=evidence, report=report)

    execute = run


__all__ = [
    "CitationBuilder",
    "FullResearchWorkflow",
    "ReportValidator",
    "ResearchExecutor",
    "default_citation_builder",
]
