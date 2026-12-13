"""Offline fixtures and fakes shared by later pipeline tests."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from deep_search_agents.config import AppConfig, load_config
from deep_search_agents.domain import (
    Citation,
    Document,
    Evidence,
    ResearchQuestion,
    ResearchReport,
    ResearchRun,
    SearchPlan,
    SearchQuery,
    SearchResult,
    ProviderError,
)


NORMAL_SEARCH_RESULTS = (
    SearchResult(
        "https://example.com/agents",
        "Search Agents Overview",
        "An overview of agent-based search.",
        query_id="normal-query",
        rank=1,
    ),
    SearchResult(
        "https://example.org/research",
        "Research Methods",
        "A supporting research source.",
        query_id="normal-query",
        rank=2,
    ),
)

EMPTY_SEARCH_RESULTS: tuple[SearchResult, ...] = ()

DUPLICATE_SEARCH_RESULTS = (
    SearchResult("https://example.com/agents", "Search Agents Overview", query_id="duplicate-query", rank=1),
    SearchResult("https://example.com/agents", "Search Agents Overview", query_id="duplicate-query", rank=2),
)

MALFORMED_SEARCH_RESULT_DATA = (
    {"url": "not-a-url", "title": "Malformed result"},
    {"url": "https://example.com/missing-title"},
)

CONFLICTING_DOCUMENTS = (
    Document(
        "https://example.com/claim-a",
        "Claim: the example method uses iterative retrieval.",
        title="Source A",
    ),
    Document(
        "https://example.org/claim-b",
        "Claim: the example method does not use iterative retrieval.",
        title="Source B",
    ),
)


class FakeSearchProvider:
    """Deterministic search fake with configurable empty and failure cases."""

    def __init__(
        self,
        results_by_query: Mapping[str, Sequence[SearchResult]] | None = None,
        failing_queries: Sequence[str] = (),
    ) -> None:
        self.results_by_query = {
            query: tuple(results) for query, results in (results_by_query or {}).items()
        }
        self.failing_queries = frozenset(failing_queries)
        self.queries: list[str] = []

    def search(self, query: SearchQuery) -> Sequence[SearchResult]:
        self.queries.append(query.query)
        if query.query in self.failing_queries:
            raise ProviderError("fake-search", "configured fake search failure")
        return self.results_by_query.get(query.query, EMPTY_SEARCH_RESULTS)


class FakePageFetcher:
    """Deterministic page-fetch fake with configurable failure cases."""

    def __init__(
        self,
        documents_by_url: Mapping[str, Document] | None = None,
        failing_urls: Sequence[str] = (),
    ) -> None:
        self.documents_by_url = dict(documents_by_url or {})
        self.failing_urls = frozenset(failing_urls)
        self.urls: list[str] = []

    def fetch(self, result: SearchResult) -> Document:
        self.urls.append(result.url)
        if result.url in self.failing_urls:
            raise ProviderError("fake-fetcher", "configured fake fetch failure")
        try:
            return self.documents_by_url[result.url]
        except KeyError as error:
            raise ProviderError("fake-fetcher", "fixture has no document for URL") from error


def deterministic_config() -> AppConfig:
    """Return the no-network, no-credentials configuration for tests."""

    return load_config({"APP_ENV": "test"})


def make_question(text: str = "How do search agents work?", question_id: str = "question-1") -> ResearchQuestion:
    return ResearchQuestion(text, question_id)


def make_query(
    query: str = "search agents overview",
    purpose: str = "find an overview",
    query_id: str = "query-1",
    question_id: str = "question-1",
) -> SearchQuery:
    return SearchQuery(query, purpose, query_id, question_id)


def make_result(
    url: str = "https://example.com/result",
    title: str = "Example result",
    query_id: str = "query-1",
    rank: int | None = 1,
) -> SearchResult:
    return SearchResult(url, title, query_id=query_id, rank=rank)


def make_document(
    url: str = "https://example.com/result", content: str = "Example source text"
) -> Document:
    return Document(url, content, title="Example source")


def make_plan(question: ResearchQuestion | None = None) -> SearchPlan:
    question = question or make_question()
    return SearchPlan(question, (question,), (make_query(question_id=question.question_id),))


def make_evidence(source_url: str = "https://example.com/result") -> Evidence:
    return Evidence("evidence-1", "An example claim", "An example passage", source_url)


def make_citation(source_url: str = "https://example.com/result") -> Citation:
    return Citation("citation-1", source_url, "Example source")


def make_report(question: ResearchQuestion | None = None) -> ResearchReport:
    question = question or make_question()
    return ResearchReport(question, "An example report.", (make_citation(),))


def make_run(question: ResearchQuestion | None = None) -> ResearchRun:
    question = question or make_question()
    return ResearchRun("run-1", question, plan=make_plan(question))
