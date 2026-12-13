"""Automatic system-level metrics with explicit unavailable values."""

from __future__ import annotations

from collections.abc import Mapping
from urllib.parse import urlparse

from deep_search_agents.domain import ResearchRun
from deep_search_agents.evaluation.models import EvaluationCase
from deep_search_agents.search import canonicalize_url


METRIC_DEFINITIONS: Mapping[str, str] = {
    "retrieval_coverage": "Expected source URLs retrieved / expected source URLs. Unavailable without annotations.",
    "citation_completeness": "Unique evidence source URLs cited / unique evidence source URLs. Unavailable without a report or evidence.",
    "citation_correctness": "Citations resolving to a retrieved/evidence source URL / all citations. This checks provenance links, not factual entailment.",
    "source_diversity": "Unique source hostnames / unique retrieved source URLs.",
    "duplicate_rate": "One minus unique normalized result URLs / raw provider result count.",
    "unsupported_claim_rate": "Evidence items explicitly marked unsupported / all evidence items. Unavailable without evidence.",
    "query_count": "Search actions that started (completed or failed).",
    "page_count": "Page fetch actions completed successfully.",
    "round_count": "Largest executed action round number, or zero when no action ran.",
    "error_count": "Structured errors retained by the research run.",
    "run_completed": "One when the run status is completed; zero otherwise.",
}


def _canonical_urls(values: object) -> set[str]:
    result: set[str] = set()
    for value in values:  # type: ignore[union-attr]
        try:
            result.add(canonicalize_url(str(value)))
        except Exception:
            continue
    return result


def calculate_metrics(case: EvaluationCase, run: ResearchRun) -> dict[str, float | None]:
    """Calculate only observable values; never coerce missing inputs to zero."""

    result_urls = _canonical_urls(item.url for item in run.results)
    document_urls = _canonical_urls(item.url for item in run.documents)
    evidence_urls = _canonical_urls(
        url for item in run.evidence for url in (item.source_urls or (item.source_url,))
    )
    available_urls = result_urls | document_urls | evidence_urls
    expected_urls = _canonical_urls(case.expected_source_urls)

    retrieval_coverage = (
        len(expected_urls & available_urls) / len(expected_urls) if expected_urls else None
    )

    citations = tuple(run.report.citations) if run.report is not None else ()
    cited_urls = _canonical_urls(item.source_url for item in citations)
    citation_completeness = (
        len(cited_urls & evidence_urls) / len(evidence_urls)
        if run.report is not None and evidence_urls
        else None
    )
    citation_correctness = (
        sum(canonicalize_url(item.source_url) in available_urls for item in citations) / len(citations)
        if citations
        else None
    )

    unique_retrieved = result_urls | document_urls
    hosts = {urlparse(url).hostname for url in unique_retrieved if urlparse(url).hostname}
    source_diversity = len(hosts) / len(unique_retrieved) if unique_retrieved else 0.0

    raw_result_count = sum(
        int(action.details.get("result_count", 0))
        for action in run.actions
        if action.action_type == "search" and action.status == "completed"
    )
    duplicate_rate = (
        max(0.0, 1.0 - (len(result_urls) / raw_result_count)) if raw_result_count else 0.0
    )
    unsupported_claim_rate = (
        sum(item.status == "unsupported" for item in run.evidence) / len(run.evidence)
        if run.evidence
        else None
    )
    started_searches = sum(
        action.action_type == "search" and action.status in {"completed", "failed"}
        for action in run.actions
    )
    completed_pages = sum(
        action.action_type == "fetch" and action.status == "completed" for action in run.actions
    )
    round_count = max((action.round_number for action in run.actions), default=0)

    return {
        "citation_completeness": citation_completeness,
        "citation_correctness": citation_correctness,
        "duplicate_rate": duplicate_rate,
        "error_count": float(len(run.errors)),
        "page_count": float(completed_pages),
        "query_count": float(started_searches),
        "retrieval_coverage": retrieval_coverage,
        "round_count": float(round_count),
        "run_completed": float(run.status == "completed"),
        "source_diversity": source_diversity,
        "unsupported_claim_rate": unsupported_claim_rate,
    }


__all__ = ["METRIC_DEFINITIONS", "calculate_metrics"]
