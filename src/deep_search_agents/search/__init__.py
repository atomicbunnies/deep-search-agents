"""Search planning and retrieval components (future phases)."""

from deep_search_agents.search.collection import (
    CollectionBatch,
    CollectionFailure,
    CollectedDocument,
    NormalizedResult,
    canonicalize_url,
    collect_pages,
    normalize_and_deduplicate,
)
from deep_search_agents.search.fetcher import HttpPageFetcher, PageResponse
from deep_search_agents.search.provider import JsonSearchProvider

__all__ = [
    "CollectionBatch",
    "CollectionFailure",
    "CollectedDocument",
    "HttpPageFetcher",
    "JsonSearchProvider",
    "NormalizedResult",
    "PageResponse",
    "canonicalize_url",
    "collect_pages",
    "normalize_and_deduplicate",
]
