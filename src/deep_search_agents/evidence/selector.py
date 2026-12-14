"""Bounded, source-diverse evidence selection for model/report context."""

from __future__ import annotations

import re
from dataclasses import dataclass
from collections.abc import Sequence

from deep_search_agents.domain import Evidence, ResearchQuestion, ValidationError


_TOKEN = re.compile(r"[a-z0-9]+")
_BOILERPLATE = (
    "table of contents",
    "references",
    "privacy policy",
    "cookie settings",
    "subscribe to our newsletter",
    "skip to content",
    "all rights reserved",
    "sign in",
    "navigation",
)


def _tokens(value: str) -> frozenset[str]:
    return frozenset(_TOKEN.findall(value.casefold()))


@dataclass(frozen=True)
class EvidenceSelectionConfig:
    """Explicit limits applied before report/model generation."""

    max_passages: int = 32
    max_per_source: int = 6
    max_characters: int = 24_000

    def __post_init__(self) -> None:
        for name in ("max_passages", "max_per_source", "max_characters"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValidationError(name, "must be a positive integer")


class BoundedEvidenceSelector:
    """Select relevant, diverse evidence while retaining the full run inventory."""

    STATUS_PRIORITY = {
        "contradicting": 1.0,
        "supporting": 0.8,
        "inconclusive": 0.4,
        "candidate": 0.2,
        "unsupported": 0.1,
    }

    def __init__(self, config: EvidenceSelectionConfig | None = None) -> None:
        self.config = config or EvidenceSelectionConfig()

    def select(
        self,
        question: ResearchQuestion,
        evidence: Sequence[Evidence],
    ) -> tuple[Evidence, ...]:
        if not isinstance(question, ResearchQuestion):
            raise ValidationError("question", "must be a ResearchQuestion")
        if isinstance(evidence, (str, bytes)):
            raise ValidationError("evidence", "must be a sequence of Evidence values")
        try:
            values = tuple(evidence)
        except TypeError as error:
            raise ValidationError("evidence", "must be a sequence of Evidence values") from error
        if not all(isinstance(item, Evidence) for item in values):
            raise ValidationError("evidence", "must contain Evidence values")

        query_terms = _tokens(
            " ".join((question.text, question.objective, *question.evidence_targets))
        )
        candidates = [
            item
            for item in values
            if item.status == "contradicting" or not self._is_boilerplate(item.passage)
        ]
        ranked = sorted(
            candidates,
            key=lambda item: (
                -self._score(item, query_terms),
                item.source_id or item.source_url,
                item.evidence_id,
            ),
        )
        by_source: dict[str, list[Evidence]] = {}
        for item in ranked:
            by_source.setdefault(item.source_id or item.source_url, []).append(item)

        selected: list[Evidence] = []
        selected_sources: dict[str, int] = {}
        used_characters = 0
        source_keys = sorted(by_source)
        while len(selected) < self.config.max_passages:
            made_progress = False
            for source_key in source_keys:
                if selected_sources.get(source_key, 0) >= self.config.max_per_source:
                    continue
                remaining = by_source[source_key]
                if not remaining:
                    continue
                item = remaining.pop(0)
                item_characters = len(item.claim) + len(item.passage) + 32
                if used_characters + item_characters > self.config.max_characters:
                    continue
                selected.append(item)
                selected_sources[source_key] = selected_sources.get(source_key, 0) + 1
                used_characters += item_characters
                made_progress = True
                if len(selected) >= self.config.max_passages:
                    break
            if not made_progress:
                break
        return tuple(selected)

    def _score(self, item: Evidence, query_terms: frozenset[str]) -> float:
        passage_terms = _tokens(f"{item.claim} {item.passage}")
        relevance = len(query_terms & passage_terms) / len(query_terms) if query_terms else 0.0
        return (
            0.55 * item.ranking_score
            + 0.25 * relevance
            + 0.20 * self.STATUS_PRIORITY.get(item.status, 0.0)
        )

    @staticmethod
    def _is_boilerplate(passage: str) -> bool:
        normalized = " ".join(passage.casefold().split())
        return len(normalized) < 220 and any(marker in normalized for marker in _BOILERPLATE)


__all__ = ["BoundedEvidenceSelector", "EvidenceSelectionConfig"]
