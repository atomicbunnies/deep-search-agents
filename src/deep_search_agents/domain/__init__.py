"""Shared domain models, contracts, and errors."""

from deep_search_agents.domain.contracts import (
    EvidenceAnalyzer,
    Evaluator,
    PageFetcher,
    Planner,
    ReportGenerator,
    SearchProvider,
)
from deep_search_agents.domain.errors import DeepSearchError, ErrorCode, ProviderError, ValidationError
from deep_search_agents.domain.models import (
    Citation,
    Document,
    Evidence,
    ResearchQuestion,
    ResearchReport,
    ResearchRun,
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
    "ReportGenerator",
    "ResearchQuestion",
    "ResearchReport",
    "ResearchRun",
    "SearchPlan",
    "SearchProvider",
    "SearchQuery",
    "SearchResult",
    "ValidationError",
]
