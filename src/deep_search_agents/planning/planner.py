"""Deterministic search-plan and query generation."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Final

from deep_search_agents.domain import (
    ResearchQuestion,
    SearchPlan,
    SearchQuery,
    ValidationError,
)
from deep_search_agents.planning.decomposition import (
    DecompositionConfig,
    DeterministicQuestionDecomposer,
)


_QUERY_PUNCTUATION: Final[re.Pattern[str]] = re.compile(r"[^\w\s-]", re.UNICODE)
_WHITESPACE: Final[re.Pattern[str]] = re.compile(r"\s+")


@dataclass(frozen=True)
class PlanningConfig:
    """Safety limits for deterministic plan and query generation."""

    max_subquestions: int = 5
    max_queries: int = 10
    max_query_length: int = 160

    def __post_init__(self) -> None:
        for name in ("max_subquestions", "max_queries", "max_query_length"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValidationError(name, "must be a positive integer", value=value)
        if self.max_queries < self.max_subquestions:
            raise ValidationError(
                "max_queries",
                "must allow at least one query per sub-question",
                value=self.max_queries,
            )


def normalize_query(value: str) -> str:
    """Return a stable, case-insensitive query form for generation and deduplication."""

    if not isinstance(value, str):
        raise ValidationError("query", "must be a string")
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = _QUERY_PUNCTUATION.sub(" ", normalized)
    normalized = _WHITESPACE.sub(" ", normalized).strip()
    if not normalized:
        raise ValidationError("query", "must contain searchable text")
    return normalized


def _bounded_query(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    shortened = value[:limit].rsplit(" ", 1)[0].strip()
    return shortened or value[:limit].strip()


class DeterministicSearchPlanner:
    """Build inspectable plans without network calls or external model access."""

    def __init__(
        self,
        config: PlanningConfig | None = None,
        *,
        decomposer: DeterministicQuestionDecomposer | None = None,
    ) -> None:
        self.config = config or PlanningConfig()
        self.decomposer = decomposer or DeterministicQuestionDecomposer(
            DecompositionConfig(max_subquestions=self.config.max_subquestions)
        )

    def plan(self, question: ResearchQuestion | str) -> SearchPlan:
        """Create a bounded plan with traceable, deduplicated search queries."""

        decomposition = self.decomposer.decompose(question)
        queries: list[SearchQuery] = []
        seen_queries: set[str] = set()

        for subquestion in decomposition.subquestions:
            self._add_query(
                queries,
                seen_queries,
                subquestion,
                subquestion.text,
                "Directly investigate the research sub-question.",
            )

        for subquestion in decomposition.subquestions:
            if len(queries) >= self.config.max_queries:
                break
            target = subquestion.evidence_targets[0]
            self._add_query(
                queries,
                seen_queries,
                subquestion,
                f"{subquestion.text} {target}",
                f"Find evidence about the objective's {target}.",
            )

        if len(queries) > self.config.max_queries:
            queries = queries[: self.config.max_queries]
        objective_ids = {item.question_id for item in decomposition.subquestions}
        if {item.objective_id for item in queries} != objective_ids:
            raise ValidationError("queries", "could not generate a query for every objective")

        assumptions = [
            "Queries are deterministic lexical formulations of the planned objectives.",
            "The search provider is responsible for interpreting and ranking returned results.",
        ]
        risks = [
            "Lexical query generation may miss semantic paraphrases or domain-specific terminology.",
        ]
        if decomposition.ambiguous:
            risks.append("The question scope is ambiguous and should be confirmed before final reporting.")
        stopping_conditions = [
            "Stop after every planned objective has at least one query.",
            "Stop when max_queries is reached.",
        ]
        return SearchPlan(
            question=decomposition.question,
            subquestions=decomposition.subquestions,
            queries=tuple(queries),
            assumptions=tuple(assumptions),
            stopping_conditions=tuple(stopping_conditions),
            risks=tuple(risks),
            max_queries=self.config.max_queries,
            max_query_length=self.config.max_query_length,
        )

    def _add_query(
        self,
        queries: list[SearchQuery],
        seen_queries: set[str],
        subquestion: ResearchQuestion,
        raw_query: str,
        purpose: str,
    ) -> None:
        if len(queries) >= self.config.max_queries:
            return
        query_text = _bounded_query(normalize_query(raw_query), self.config.max_query_length)
        query_key = normalize_query(query_text)
        if query_key in seen_queries:
            return
        seen_queries.add(query_key)
        queries.append(
            SearchQuery(
                query=query_text,
                purpose=purpose,
                query_id=f"query-{len(queries) + 1}",
                question_id=subquestion.question_id,
                objective_id=subquestion.question_id,
            )
        )
