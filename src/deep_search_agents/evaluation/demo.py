"""Deterministic offline workflows used by the documented evaluation command."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from deep_search_agents.domain import (
    Citation,
    Document,
    Evidence,
    ResearchReport,
    ResearchRun,
    SearchQuery,
    SearchResult,
)
from deep_search_agents.evaluation.baseline import OneShotBaseline
from deep_search_agents.evaluation.models import EvaluationCase, SystemConfiguration
from deep_search_agents.evidence import BoundedEvidenceSelector, DeterministicEvidenceAnalyzer
from deep_search_agents.planning import DeterministicSearchPlanner
from deep_search_agents.reporting import CitationBackedReportGenerator, CitationValidator
from deep_search_agents.search import (
    GapAssessment,
    IterativeSearchAgent,
    NoOpGapAnalyzer,
    ResearchGap,
    ResearchRunCoordinator,
    RunLimits,
)
from deep_search_agents.testing import FakePageFetcher
from deep_search_agents.ui.workflow import default_citation_builder


_TOKENS = re.compile(r"[a-z0-9]+")
_M6_REPORT_GENERATOR = CitationBackedReportGenerator()
_M6_CITATION_VALIDATOR = CitationValidator()
_M6_EVIDENCE_SELECTOR = BoundedEvidenceSelector()


def _tokens(value: str) -> set[str]:
    return set(_TOKENS.findall(value.casefold()))


def _documents(case: EvaluationCase) -> tuple[Document, ...]:
    documents = case.fixture.get("documents", ())
    return tuple(
        Document(
            item["url"],
            item["content"],
            title=item["title"],
            metadata={"retrieved_at": "2026-12-12T00:00:00Z", "fixture": "m8-v1"},
        )
        for item in documents
    )


class CorpusSearchProvider:
    """Rank only the case's frozen corpus; no live service or hidden state."""

    def __init__(self, documents: tuple[Document, ...], *, top_k: int = 1) -> None:
        self.documents = documents
        self.top_k = top_k

    def search(self, query: SearchQuery) -> tuple[SearchResult, ...]:
        query_tokens = _tokens(query.query)
        ranked = sorted(
            self.documents,
            key=lambda item: (
                -len(query_tokens & _tokens(f"{item.title} {item.content}")),
                item.url,
            ),
        )[: self.top_k]
        return tuple(
            SearchResult(
                item.url,
                item.title,
                item.content[:180],
                query_id=query.query_id,
                rank=index,
            )
            for index, item in enumerate(ranked, start=1)
        )


class MinimumSourcesGapAnalyzer:
    """Request one explicit follow-up until the source target is met."""

    def __init__(self, minimum_sources: int = 2) -> None:
        self.minimum_sources = minimum_sources

    def assess(self, run: ResearchRun) -> GapAssessment:
        if len({item.url for item in run.documents}) >= self.minimum_sources or run.plan is None:
            return GapAssessment()
        subquestion = run.plan.subquestions[0]
        return GapAssessment(
            (
                ResearchGap(
                    f"gap-more-sources-{subquestion.question_id}",
                    subquestion.question_id,
                    "weak",
                    "find an independent corroborating or conflicting source",
                ),
            )
        )


class FixtureReportGenerator:
    """Small evaluation-only generator shared by every offline configuration.

    Production integration should inject M6's generator and validator into the
    same boundaries. This generator makes no semantic verification claim.
    """

    def generate(self, question: Any, evidence: Any, citations: Any) -> ResearchReport:
        citation_by_url = {item.source_url: item.citation_id for item in citations}
        lines = [
            f"- {item.passage} [{citation_by_url[item.source_url]}]"
            for item in evidence
            if item.source_url in citation_by_url
        ]
        content = "\n".join(lines) if lines else "No evidence was retrieved."
        return ResearchReport(question, content, tuple(citations))


def _citations(_run: ResearchRun, evidence: Any) -> tuple[Citation, ...]:
    by_url: dict[str, Evidence] = {}
    for item in evidence:
        by_url.setdefault(item.source_url, item)
    return tuple(
        Citation(f"citation-{index}", url, item.source_title)
        for index, (url, item) in enumerate(sorted(by_url.items()), start=1)
    )


def _components(case: EvaluationCase, *, max_pages: int, max_rounds: int) -> tuple[Any, ...]:
    documents = _documents(case)
    provider = CorpusSearchProvider(documents)
    fetcher = FakePageFetcher({item.url: item for item in documents})
    coordinator = ResearchRunCoordinator(
        provider,
        fetcher,
        limits=RunLimits(
            max_rounds=max_rounds,
            max_queries=10,
            max_pages=max_pages,
            max_runtime_seconds=30,
        ),
    )
    return DeterministicSearchPlanner(), coordinator, DeterministicEvidenceAnalyzer()


def baseline_workflow(case: EvaluationCase) -> ResearchRun:
    planner, coordinator, analyzer = _components(case, max_pages=3, max_rounds=1)
    return OneShotBaseline(
        planner,
        coordinator,
        evidence_analyzer=analyzer,
        report_generator=_M6_REPORT_GENERATOR,
        citation_builder=default_citation_builder,
        report_validator=_M6_CITATION_VALIDATOR,
        evidence_selector=_M6_EVIDENCE_SELECTOR,
    ).run(case.question, run_id=f"baseline-{case.case_id}")


def _iterative_workflow(
    case: EvaluationCase, *, max_rounds: int, max_pages: int, gaps: bool
) -> ResearchRun:
    planner, coordinator, analyzer = _components(case, max_pages=max_pages, max_rounds=max_rounds)
    gap_analyzer = MinimumSourcesGapAnalyzer() if gaps else NoOpGapAnalyzer()
    run = IterativeSearchAgent(coordinator, gap_analyzer=gap_analyzer).run(
        planner.plan(case.question), run_id=f"agent-{case.case_id}"
    )
    evidence = tuple(analyzer.analyze(case.question, run.documents))
    selected = _M6_EVIDENCE_SELECTOR.select(case.question, evidence)
    citations = default_citation_builder(run, selected)
    report = _M6_REPORT_GENERATOR.generate(case.question, selected, citations)
    _M6_CITATION_VALIDATOR.validate(report, selected)
    return replace(run, evidence=evidence, report=report)


def default_systems() -> dict[SystemConfiguration, Any]:
    """Baseline, candidate, iteration ablation, and page-limit sensitivity."""

    return {
        SystemConfiguration(
            "one_shot", {"max_rounds": 1, "max_pages": 3, "corpus": "offline-v1"}, "baseline"
        ): baseline_workflow,
        SystemConfiguration(
            "iterative",
            {
                "max_rounds": 2,
                "max_pages": 3,
                "gap_follow_up": True,
                "corpus": "offline-v1",
            },
            "candidate",
        ): lambda case: _iterative_workflow(case, max_rounds=2, max_pages=3, gaps=True),
        SystemConfiguration(
            "no_iteration_ablation",
            {
                "max_rounds": 2,
                "max_pages": 3,
                "gap_follow_up": False,
                "corpus": "offline-v1",
            },
            "ablation",
        ): lambda case: _iterative_workflow(case, max_rounds=2, max_pages=3, gaps=False),
        SystemConfiguration(
            "page_limit_1",
            {
                "max_rounds": 2,
                "max_pages": 1,
                "gap_follow_up": True,
                "corpus": "offline-v1",
            },
            "sensitivity",
        ): lambda case: _iterative_workflow(case, max_rounds=2, max_pages=1, gaps=True),
    }


__all__ = ["CorpusSearchProvider", "default_systems"]
