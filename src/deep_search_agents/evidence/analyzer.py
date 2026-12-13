"""Deterministic evidence extraction, ranking, and duplicate clustering."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence

from deep_search_agents.domain import (
    Claim,
    Document,
    Evidence,
    EvidenceAnalyzer,
    EvidenceBundle,
    ResearchQuestion,
    SourceRecord,
    ValidationError,
)
from deep_search_agents.search.collection import canonicalize_url


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_TOKEN = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {"a", "an", "and", "are", "as", "at", "by", "for", "from", "how", "in", "is", "of", "on", "or", "the", "to", "what", "with"}
)


def _tokens(text: str) -> frozenset[str]:
    return frozenset(token for token in _TOKEN.findall(text.casefold()) if token not in _STOPWORDS)


def _fingerprint(text: str) -> str:
    normalized = " ".join(_TOKEN.findall(text.casefold()))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]


def _similarity(left: frozenset[str], right: frozenset[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


class DeterministicEvidenceAnalyzer:
    """Extract and rank candidate passages with transparent lexical signals."""

    def __init__(self, *, near_duplicate_threshold: float = 0.85) -> None:
        if (
            isinstance(near_duplicate_threshold, bool)
            or not isinstance(near_duplicate_threshold, (int, float))
            or not 0.0 < near_duplicate_threshold <= 1.0
        ):
            raise ValidationError(
                "near_duplicate_threshold",
                "must be greater than 0 and at most 1",
                value=near_duplicate_threshold,
            )
        self.near_duplicate_threshold = float(near_duplicate_threshold)

    def analyze(self, question: ResearchQuestion, documents: Sequence[Document]) -> tuple[Evidence, ...]:
        """Return ranked representative evidence in deterministic order."""

        return self.analyze_bundle(question, documents).evidence

    def analyze_bundle(
        self,
        question: ResearchQuestion,
        documents: Sequence[Document],
    ) -> EvidenceBundle:
        if not isinstance(question, ResearchQuestion):
            raise ValidationError("question", "must be a ResearchQuestion")
        if isinstance(documents, (str, bytes)):
            raise ValidationError("documents", "must be a sequence of Document values")
        try:
            document_values = tuple(documents)
        except TypeError as error:
            raise ValidationError("documents", "must be a sequence of Document values") from error
        if not all(isinstance(document, Document) for document in document_values):
            raise ValidationError("documents", "must contain Document values")

        query_terms = _tokens(" ".join((question.text, question.objective, *question.evidence_targets)))
        source_records: dict[str, SourceRecord] = {}
        candidates: list[tuple[str, int, str, frozenset[str], SourceRecord]] = []
        for document in document_values:
            canonical_url = canonicalize_url(document.url)
            source_id = f"source-{_fingerprint(canonical_url)}"
            retrieved_at = document.metadata.get(
                "retrieved_at",
                document.metadata.get("retrieval_timestamp", "unknown"),
            )
            source_records.setdefault(
                source_id,
                SourceRecord(
                    source_id,
                    canonical_url,
                    title=document.title,
                    retrieved_at=retrieved_at,
                    metadata=dict(document.metadata),
                ),
            )
            sentences = [sentence.strip() for sentence in _SENTENCE_SPLIT.split(document.content)]
            sentences = [sentence for sentence in sentences if sentence]
            for index, sentence in enumerate(sentences, start=1):
                candidates.append((source_id, index, sentence, _tokens(sentence), source_records[source_id]))

        clusters: list[list[tuple[str, int, str, frozenset[str], SourceRecord]]] = []
        for candidate in candidates:
            matching_cluster = None
            for cluster in clusters:
                representative = cluster[0]
                if candidate[3] == representative[3] or _similarity(candidate[3], representative[3]) >= self.near_duplicate_threshold:
                    matching_cluster = cluster
                    break
            if matching_cluster is None:
                clusters.append([candidate])
            else:
                matching_cluster.append(candidate)

        evidence: list[Evidence] = []
        claims: list[Claim] = []
        for cluster in clusters:
            source_id, sentence_index, passage, passage_tokens, source = cluster[0]
            source_urls = tuple(dict.fromkeys(item[4].url for item in cluster))
            source_ids = tuple(dict.fromkeys(item[0] for item in cluster))
            overlap = query_terms & passage_tokens
            union = query_terms | passage_tokens
            relevance = len(overlap) / len(union) if union else 0.0
            coverage = len(overlap) / len(query_terms) if query_terms else 0.0
            specificity = min(1.0, len(passage_tokens) / 24.0)
            quality = 1.0 if source.title else 0.7
            freshness = 1.0 if source.retrieved_at != "unknown" else 0.5
            score = (
                0.45 * relevance
                + 0.20 * specificity
                + 0.15 * quality
                + 0.10 * freshness
                + 0.10 * coverage
            )
            claim_id = f"claim-{_fingerprint(passage)}"
            evidence_id = f"evidence-{_fingerprint(source_id + passage)}"
            duplicate_group_id = f"duplicate-{_fingerprint(passage)}"
            explanation = (
                f"score={score:.4f}; relevance={relevance:.4f}; specificity={specificity:.4f}; "
                f"quality={quality:.4f}; freshness={freshness:.4f}; coverage={coverage:.4f}; "
                f"cluster_size={len(cluster)}"
            )
            item = Evidence(
                evidence_id,
                passage,
                passage,
                source.url,
                source_location=f"sentence-{sentence_index}",
                relevance_score=relevance,
                status="candidate",
                claim_id=claim_id,
                objective_id=question.question_id,
                source_id=source_id,
                retrieved_at=source.retrieved_at,
                source_title=source.title,
                source_metadata=source.metadata,
                source_urls=source_urls,
                ranking_score=score,
                ranking_signals={
                    "relevance": relevance,
                    "specificity": specificity,
                    "quality": quality,
                    "freshness": freshness,
                    "coverage": coverage,
                },
                ranking_explanation=explanation,
                duplicate_group_id=duplicate_group_id,
            )
            evidence.append(item)
            claims.append(Claim(claim_id, passage, question.question_id, (evidence_id,)))

        evidence.sort(key=lambda item: (-item.ranking_score, item.evidence_id))
        claims.sort(key=lambda item: item.claim_id)
        return EvidenceBundle(tuple(source_records.values()), tuple(claims), tuple(evidence))


__all__ = ["DeterministicEvidenceAnalyzer"]
