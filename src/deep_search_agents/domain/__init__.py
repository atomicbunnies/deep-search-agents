"""Shared domain models, contracts, and errors."""

from deep_search_agents.domain.contracts import (
    EvidenceAnalyzer,
    Evaluator,
    PageFetcher,
    Planner,
    QuestionDecomposer,
    ReportGenerator,
    SearchProvider,
)
from deep_search_agents.domain.errors import DeepSearchError, ErrorCode, ProviderError, ValidationError
from deep_search_agents.domain.models import (
    Citation,
    Document,
    Evidence,
    ResearchDecomposition,
    ResearchQuestion,
    ResearchReport,
    ResearchRun,
    RunAction,
    RunTraceEvent,
    SearchPlan,
    SearchQuery,
    SearchResult,
)

__all__ = [
    "Citation",
    "DeepSearchError",
    "Document",
    "ErrorCode",
    "Evidence",
    "EvidenceAnalyzer",
    "Evaluator",
    "PageFetcher",
    "Planner",
    "ProviderError",
    "QuestionDecomposer",
    "ReportGenerator",
    "ResearchQuestion",
    "ResearchDecomposition",
    "ResearchReport",
    "ResearchRun",
    "RunAction",
    "RunTraceEvent",
    "SearchPlan",
    "SearchProvider",
    "SearchQuery",
    "SearchResult",
    "ValidationError",
]
