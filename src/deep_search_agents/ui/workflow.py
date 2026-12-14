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
    ResearchReport,
    ResearchRun,
    SearchPlan,
)
from deep_search_agents.evidence import BoundedEvidenceSelector
from deep_search_agents.search.collection import canonicalize_url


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
        plan = self.planner.plan(question)
        run = self.executor.execute(plan, run_id=run_id)
        evidence = tuple(self.evidence_analyzer.analyze(question, run.documents))
        selected = self.evidence_selector.select(question, evidence)
        citations = tuple(self.citation_builder(run, selected))
        report = self.report_generator.generate(question, selected, citations)
        if not isinstance(report, ResearchReport):
            raise TypeError("report generator returned an invalid ResearchReport")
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
        if self.report_validator is not None:
            validator = self.report_validator
            if hasattr(validator, "validate"):
                validator.validate(report, selected)
            else:
                validator(report)
        return replace(run, evidence=evidence, report=report)

    execute = run


__all__ = [
    "CitationBuilder",
    "FullResearchWorkflow",
    "ReportValidator",
    "ResearchExecutor",
    "default_citation_builder",
]
