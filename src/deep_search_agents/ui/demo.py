"""Deterministic, no-network workflow for the local web demonstration."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from deep_search_agents.domain import (
    Citation,
    Document,
    Evidence,
    ProviderError,
    ResearchQuestion,
    ResearchReport,
    ResearchRun,
    SearchQuery,
    SearchResult,
)
from deep_search_agents.evidence import DeterministicEvidenceAnalyzer
from deep_search_agents.planning import DeterministicSearchPlanner
from deep_search_agents.search import ResearchRunCoordinator, RunLimits
from deep_search_agents.ui.workflow import FullResearchWorkflow, default_citation_builder


class DemoSearchProvider:
    """Return a frozen local result inventory for every validated query."""

    def __init__(self, documents: Sequence[Document]) -> None:
        self.documents = tuple(documents)

    def search(self, query: SearchQuery) -> tuple[SearchResult, ...]:
        return tuple(
            SearchResult(
                document.url,
                document.title,
                document.content[:180],
                query_id=query.query_id,
                rank=index,
                metadata={"provider": "deterministic-demo"},
            )
            for index, document in enumerate(self.documents, start=1)
        )


class DemoPageFetcher:
    """Resolve pages from the in-memory demo corpus."""

    def __init__(self, documents: Sequence[Document]) -> None:
        self.documents = {item.url: item for item in documents}

    def fetch(self, result: SearchResult) -> Document:
        try:
            return self.documents[result.url]
        except KeyError as error:
            raise ProviderError("demo-fetcher", "demo source was not found") from error


class DemoReportGenerator:
    """Render extracted passages without pretending to be M6 synthesis."""

    def generate(
        self,
        question: ResearchQuestion,
        evidence: Sequence[Evidence],
        citations: Sequence[Citation],
    ) -> ResearchReport:
        citation_ids = {item.source_url: item.citation_id for item in citations}
        findings = [
            f"{item.passage} [{citation_ids[item.source_url]}]"
            for item in evidence
            if item.source_url in citation_ids
        ]
        content = "\n\n".join(findings) if findings else "No evidence was available."
        unresolved = ()
        words = question.text.rstrip("?.!").split()
        if len(words) < 4 or (words and words[-1].casefold() in {"it", "this", "that"}):
            unresolved = ("The question contains an unclear scope or reference.",)
        return ResearchReport(question, content, tuple(citations), unresolved)


class DemoEvidenceAnalyzer:
    """Use the production lexical analyzer and retain explicit fixture stances."""

    def __init__(self) -> None:
        self.analyzer = DeterministicEvidenceAnalyzer()

    def analyze(
        self, question: ResearchQuestion, documents: Sequence[Document]
    ) -> tuple[Evidence, ...]:
        evidence = self.analyzer.analyze(question, documents)
        return tuple(
            replace(item, status=item.source_metadata.get("stance", item.status))
            for item in evidence
        )


class DemoResearchWorkflow:
    """Build a fresh deterministic pipeline for each submitted question."""

    def run(self, question: ResearchQuestion, run_id: str) -> ResearchRun:
        documents = [
            Document(
                "https://demo.example/research-process",
                (
                    f"The submitted question is: {question.text} "
                    "A bounded research process plans queries, retrieves sources, "
                    "extracts evidence, and preserves source provenance."
                ),
                title="Deterministic Research Process",
                metadata={"publisher": "Local demo", "retrieved_at": "2026-12-13T00:00:00Z"},
            ),
            Document(
                "https://independent.example/evidence-review",
                (
                    "An independent evidence review should distinguish retrieved passages "
                    "from verified facts and keep uncertainty visible in the final report."
                ),
                title="Evidence Review Guidance",
                metadata={"publisher": "Independent demo", "retrieved_at": "2026-12-13T00:00:00Z"},
            ),
            Document(
                "https://limitations.example/offline-demo",
                (
                    "This offline demonstration uses frozen synthetic sources. It proves the "
                    "application workflow but does not establish real-world factual accuracy."
                ),
                title="Offline Demo Limitation",
                metadata={"publisher": "Limitations register", "retrieved_at": "2026-12-13T00:00:00Z"},
            ),
        ]
        if "conflict" in question.text.casefold() or "always" in question.text.casefold():
            documents.extend(
                (
                    Document(
                        "https://perspective.example/supporting-view",
                        "One synthetic perspective supports the claim under narrow conditions.",
                        title="Supporting Demo Perspective",
                        metadata={
                            "publisher": "Perspective demo",
                            "retrieved_at": "2026-12-13T00:00:00Z",
                            "stance": "supporting",
                        },
                    ),
                    Document(
                        "https://perspective.example/conflicting-view",
                        "A conflicting synthetic perspective rejects an unconditional claim and keeps the disagreement unresolved.",
                        title="Conflicting Demo Perspective",
                        metadata={
                            "publisher": "Perspective demo",
                            "retrieved_at": "2026-12-13T00:00:00Z",
                            "stance": "contradicting",
                        },
                    ),
                )
            )
        coordinator = ResearchRunCoordinator(
            DemoSearchProvider(documents),
            DemoPageFetcher(documents),
            limits=RunLimits(max_rounds=1, max_queries=10, max_pages=6),
        )
        workflow = FullResearchWorkflow(
            DeterministicSearchPlanner(),
            coordinator,
            DemoEvidenceAnalyzer(),
            DemoReportGenerator(),
            default_citation_builder,
        )
        return workflow.run(question, run_id)

    execute = run


__all__ = ["DemoResearchWorkflow"]
