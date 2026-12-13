"""Search-result normalization, deduplication, and page collection."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from deep_search_agents.domain import (
    DeepSearchError,
    Document,
    PageFetcher,
    SearchResult,
    ValidationError,
)


def canonicalize_url(url: str) -> str:
    """Normalize an HTTP(S) URL for deterministic exact-duplicate matching."""

    parts = urlsplit(url)
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        raise ValidationError("url", "must be an absolute HTTP(S) URL")
    try:
        hostname = parts.hostname
        port = parts.port
    except ValueError as error:
        raise ValidationError("url", "contains an invalid port") from error
    if not hostname:
        raise ValidationError("url", "must include a host")
    netloc = hostname.lower()
    if port is not None and not ((parts.scheme.lower() == "http" and port == 80) or (parts.scheme.lower() == "https" and port == 443)):
        netloc = f"{netloc}:{port}"
    path = parts.path or "/"
    query = urlencode(sorted(parse_qsl(parts.query, keep_blank_values=True)))
    return urlunsplit((parts.scheme.lower(), netloc, path, query, ""))


@dataclass(frozen=True)
class NormalizedResult:
    """A result with its canonical URL and all originating query IDs."""

    result: SearchResult
    canonical_url: str
    query_ids: tuple[str, ...]


@dataclass(frozen=True)
class CollectedDocument:
    """A fetched document retaining query and canonical-source provenance."""

    result: SearchResult
    document: Document
    canonical_url: str
    query_ids: tuple[str, ...]


@dataclass(frozen=True)
class CollectionFailure:
    """A source that failed while other sources remained usable."""

    result: SearchResult
    canonical_url: str
    query_ids: tuple[str, ...]
    error: Mapping[str, object]


@dataclass(frozen=True)
class CollectionBatch:
    """Successful documents and structured failures from one collection pass."""

    documents: tuple[CollectedDocument, ...] = ()
    failures: tuple[CollectionFailure, ...] = ()


def normalize_and_deduplicate(
    results: Sequence[SearchResult],
) -> tuple[NormalizedResult, ...]:
    """Canonicalize URLs and merge duplicate results in first-seen order."""

    grouped: dict[str, list[SearchResult]] = {}
    for result in results:
        canonical_url = canonicalize_url(result.url)
        grouped.setdefault(canonical_url, []).append(result)

    normalized: list[NormalizedResult] = []
    for canonical_url, duplicates in grouped.items():
        query_ids = tuple(sorted({item.query_id for item in duplicates}))
        representative = min(
            enumerate(duplicates),
            key=lambda item: (
                item[1].rank is None,
                item[1].rank if item[1].rank is not None else 0,
                item[0],
            ),
        )[1]
        metadata = dict(representative.metadata)
        if representative.url != canonical_url:
            metadata["original_url"] = representative.url
        metadata.update(
            {
                "canonical_url": canonical_url,
                "source_query_ids": ",".join(query_ids),
                "duplicate_count": str(len(duplicates)),
            }
        )
        normalized.append(
            NormalizedResult(
                SearchResult(
                    url=canonical_url,
                    title=representative.title,
                    snippet=representative.snippet,
                    query_id=representative.query_id,
                    rank=representative.rank,
                    metadata=metadata,
                ),
                canonical_url,
                query_ids,
            )
        )
    return tuple(normalized)


def collect_pages(
    results: Sequence[NormalizedResult], fetcher: PageFetcher
) -> CollectionBatch:
    """Fetch normalized results while retaining successes after failures."""

    documents: list[CollectedDocument] = []
    failures: list[CollectionFailure] = []
    for normalized in results:
        try:
            document = fetcher.fetch(normalized.result)
        except DeepSearchError as error:
            failures.append(
                CollectionFailure(
                    normalized.result,
                    normalized.canonical_url,
                    normalized.query_ids,
                    error.as_dict(),
                )
            )
            continue

        metadata = dict(document.metadata)
        metadata.update(
            {
                "canonical_url": normalized.canonical_url,
                "source_query_ids": ",".join(normalized.query_ids),
                "requested_url": metadata.get("requested_url", normalized.result.url),
            }
        )
        enriched = Document(
            document.url,
            document.content,
            title=document.title,
            content_type=document.content_type,
            metadata=metadata,
        )
        documents.append(
            CollectedDocument(
                normalized.result,
                enriched,
                normalized.canonical_url,
                normalized.query_ids,
            )
        )
    return CollectionBatch(tuple(documents), tuple(failures))
