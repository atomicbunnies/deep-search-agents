"""One-pass baseline that reuses production planning and pipeline contracts."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from deep_search_agents.domain import (
    Citation,
    Evidence,
    EvidenceAnalyzer,
    Planner,
    ReportGenerator,
    ResearchQuestion,
    ResearchRun,
)
from deep_search_agents.evidence import BoundedEvidenceSelector
from deep_search_agents.search import ResearchRunCoordinator


CitationBuilder = Callable[[ResearchRun, Sequence[Evidence]], Sequence[Citation]]
ReportValidator = Callable[[object], object]


class OneShotBaseline:
    """Plan once, search once, and optionally use shared M5/M6 components.

    The baseline deliberately does not call ``IterativeSearchAgent``. Injecting
    the same analyzer, report generator, citation builder, and validator used by
    the agentic workflow isolates iterative search as the main treatment.
    """

    def __init__(
        self,
        planner: Planner,
        coordinator: ResearchRunCoordinator,
        *,
        evidence_analyzer: EvidenceAnalyzer | None = None,
        report_generator: ReportGenerator | None = None,
        citation_builder: CitationBuilder | None = None,
        report_validator: ReportValidator | None = None,
        evidence_selector: BoundedEvidenceSelector | None = None,
    ) -> None:
        self.planner = planner
        self.coordinator = coordinator
        self.evidence_analyzer = evidence_analyzer
        self.report_generator = report_generator
        self.citation_builder = citation_builder
        self.report_validator = report_validator
        self.evidence_selector = evidence_selector or BoundedEvidenceSelector()
        if report_generator is not None and citation_builder is None:
            raise ValueError("citation_builder is required when report_generator is configured")

    def run(self, question: ResearchQuestion, run_id: str = "baseline-run") -> ResearchRun:
        plan = self.planner.plan(question)
        run = self.coordinator.execute(plan, run_id=run_id)
        evidence = tuple(run.evidence)
        if self.evidence_analyzer is not None:
            evidence = tuple(self.evidence_analyzer.analyze(question, run.documents))

        report = run.report
        if self.report_generator is not None:
            selected = self.evidence_selector.select(question, evidence)
            citations = tuple(self.citation_builder(run, selected))  # type: ignore[misc]
            report = self.report_generator.generate(question, selected, citations)
            if self.report_validator is not None:
                if hasattr(self.report_validator, "validate"):
                    self.report_validator.validate(report, selected)
                else:
                    self.report_validator(report)

        return ResearchRun(
            run_id=run.run_id,
            question=run.question,
            status=run.status,
            plan=run.plan,
            results=run.results,
            documents=run.documents,
            evidence=evidence,
            report=report,
            errors=run.errors,
            actions=run.actions,
            trace=run.trace,
        )

    execute = run


__all__ = ["CitationBuilder", "OneShotBaseline", "ReportValidator"]
