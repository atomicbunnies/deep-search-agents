"""Application workflow boundary shared by the web API and production wiring."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Protocol

from deep_search_agents.domain import (
    Citation,
    Evidence,
    EvidenceAnalyzer,
    Planner,
    ReportGenerator,
    ResearchQuestion,
    ResearchRun,
    SearchPlan,
)


class ResearchExecutor(Protocol):
    """Execute a prepared plan using a coordinator or iterative agent."""

    def execute(self, plan: SearchPlan, run_id: str = "run-1") -> ResearchRun: ...


CitationBuilder = Callable[[ResearchRun, Sequence[Evidence]], Sequence[Citation]]
ReportValidator = Callable[[object], object]


def default_citation_builder(
    _run: ResearchRun, evidence: Sequence[Evidence]
) -> tuple[Citation, ...]:
    """Build one stable citation per unique evidence source URL."""

    sources: dict[str, Evidence] = {}
    for item in evidence:
        sources.setdefault(item.source_url, item)
    return tuple(
        Citation(f"citation-{index}", url, item.source_title, item.source_location)
        for index, (url, item) in enumerate(sorted(sources.items()), start=1)
    )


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
    ) -> None:
        self.planner = planner
        self.executor = executor
        self.evidence_analyzer = evidence_analyzer
        self.report_generator = report_generator
        self.citation_builder = citation_builder
        self.report_validator = report_validator

    def run(self, question: ResearchQuestion, run_id: str) -> ResearchRun:
        plan = self.planner.plan(question)
        run = self.executor.execute(plan, run_id=run_id)
        evidence = tuple(self.evidence_analyzer.analyze(question, run.documents))
        citations = tuple(self.citation_builder(run, evidence))
        report = self.report_generator.generate(question, evidence, citations)
        if self.report_validator is not None:
            self.report_validator(report)
        return replace(run, evidence=evidence, report=report)

    execute = run


__all__ = [
    "CitationBuilder",
    "FullResearchWorkflow",
    "ReportValidator",
    "ResearchExecutor",
    "default_citation_builder",
]
