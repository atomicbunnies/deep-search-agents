"""Replaceable component contracts for the research pipeline."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol, runtime_checkable

from deep_search_agents.domain.models import (
    Citation,
    Document,
    Evidence,
    ResearchDecomposition,
    ResearchQuestion,
    ResearchReport,
    SearchPlan,
    SearchQuery,
    SearchResult,
)


@runtime_checkable
class SearchProvider(Protocol):
    """Search the web for a normalized query."""

    def search(self, query: SearchQuery) -> Sequence[SearchResult]: ...


@runtime_checkable
class PageFetcher(Protocol):
    """Fetch and normalize a source page."""

    def fetch(self, result: SearchResult) -> Document: ...


@runtime_checkable
class Planner(Protocol):
    """Create a bounded plan for a research question."""

    def plan(self, question: ResearchQuestion) -> SearchPlan: ...


@runtime_checkable
class QuestionDecomposer(Protocol):
    """Break a research question into bounded, evidence-oriented objectives."""

    def decompose(self, question: ResearchQuestion) -> ResearchDecomposition: ...


@runtime_checkable
class EvidenceAnalyzer(Protocol):
    """Extract evidence from documents for a research question."""

    def analyze(
        self, question: ResearchQuestion, documents: Sequence[Document]
    ) -> Sequence[Evidence]: ...


@runtime_checkable
class ReportGenerator(Protocol):
    """Generate a report from a question, evidence set, and citations."""

    def generate(
        self,
        question: ResearchQuestion,
        evidence: Sequence[Evidence],
        citations: Sequence[Citation],
    ) -> ResearchReport: ...


@runtime_checkable
class Evaluator(Protocol):
    """Evaluate a report and return named numeric metrics."""

    def evaluate(
        self, question: ResearchQuestion, report: ResearchReport
    ) -> Mapping[str, float]: ...
