"""Bounded deterministic research-question decomposition.

This module intentionally provides a transparent offline fallback. It uses
explicit lexical cues and does not claim to provide semantic LLM reasoning.
An LLM-backed implementation can satisfy the same ``QuestionDecomposer``
contract later without changing the domain model or the planner boundary.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from deep_search_agents.domain import ResearchDecomposition, ResearchQuestion, ValidationError


_WHITESPACE: Final[re.Pattern[str]] = re.compile(r"\s+")
_QUESTION_MARK: Final[re.Pattern[str]] = re.compile(r"[^?]+\?")
_LIST_PREFIX: Final[re.Pattern[str]] = re.compile(
    r"^(what are|which are|identify|list)\s+(?P<items>.+?)\s+(?P<tail>of|for|in)\s+(?P<context>.+)$",
    re.IGNORECASE,
)
_VAGUE_REFERENCES: Final[frozenset[str]] = frozenset(
    {"it", "this", "that", "these", "those", "thing", "stuff"}
)


@dataclass(frozen=True)
class DecompositionConfig:
    """Limits for the deterministic decomposition fallback."""

    max_subquestions: int = 5

    def __post_init__(self) -> None:
        if (
            isinstance(self.max_subquestions, bool)
            or not isinstance(self.max_subquestions, int)
            or self.max_subquestions < 1
        ):
            raise ValidationError(
                "max_subquestions",
                "must be a positive integer",
                value=self.max_subquestions,
            )


def _clean_text(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


def _without_terminal_punctuation(text: str) -> str:
    return text.rstrip(" ").rstrip("?.!").strip()


def _is_ambiguous(text: str) -> bool:
    words = text.rstrip("?.!").split()
    return len(words) < 3 or bool(words and words[-1].casefold() in _VAGUE_REFERENCES)


def _candidate_questions(text: str) -> list[str]:
    explicit_questions = [_clean_text(item) for item in _QUESTION_MARK.findall(text)]
    if len(explicit_questions) > 1:
        return [_without_terminal_punctuation(item) for item in explicit_questions]

    list_match = _LIST_PREFIX.match(_without_terminal_punctuation(text))
    if list_match:
        items = re.split(r",|\band\b|\bor\b", list_match.group("items"), flags=re.IGNORECASE)
        items = [_clean_text(item) for item in items if _clean_text(item)]
        if 1 < len(items) <= 8:
            shared_article = "the " if items[0].casefold().startswith("the ") else ""
            items = [
                item if not shared_article or item.casefold().startswith(shared_article) else shared_article + item
                for item in items
            ]
            tail = f"{list_match.group('tail')} {list_match.group('context')}"
            return [f"{list_match.group(1).capitalize()} {item} {tail}" for item in items]

    clauses = [
        _without_terminal_punctuation(_clean_text(item))
        for item in re.split(r";|\n", text)
        if _clean_text(item)
    ]
    return clauses or [_without_terminal_punctuation(text)]


def _objective_for(text: str) -> tuple[str, tuple[str, ...]]:
    lowered = text.casefold()
    if "compare" in lowered or "versus" in lowered or " vs " in f" {lowered} ":
        return (
            "Compare the alternatives using consistent criteria.",
            ("definition of each alternative", "comparison criteria", "supporting evidence"),
        )
    if lowered.startswith("why ") or " causes " in f" {lowered} ":
        return (
            "Explain causes and contributing factors.",
            ("causes", "mechanism", "supporting evidence"),
        )
    if lowered.startswith("how ") or " impact " in f" {lowered} ":
        return (
            "Explain the mechanism, context, and observed effects.",
            ("mechanism", "context", "observed effects"),
        )
    if lowered.startswith(("who ", "what ", "which ")):
        return (
            "Establish a well-supported definition and key characteristics.",
            ("definition", "key characteristics", "authoritative sources"),
        )
    return (
        "Answer the sub-question with relevant, authoritative evidence.",
        ("key claims", "supporting evidence", "source context"),
    )


class DeterministicQuestionDecomposer:
    """Create bounded question structures without network or model access."""

    def __init__(self, config: DecompositionConfig | None = None) -> None:
        self.config = config or DecompositionConfig()

    def decompose(self, question: ResearchQuestion | str) -> ResearchDecomposition:
        """Decompose a question using transparent lexical rules."""

        if isinstance(question, str):
            question = ResearchQuestion(question)
        if not isinstance(question, ResearchQuestion):
            raise ValidationError("question", "must be a ResearchQuestion or string")

        text = _clean_text(question.text)
        ambiguous = _is_ambiguous(text)
        notes: list[str] = []
        if ambiguous:
            notes.append(
                "The question is broad or contains an unresolved reference; treat the scope as provisional."
            )

        candidates = _candidate_questions(text)
        if len(candidates) > self.config.max_subquestions:
            candidates = candidates[: self.config.max_subquestions]
            notes.append("The decomposition was bounded by max_subquestions.")

        subquestions: list[ResearchQuestion] = []
        for index, candidate in enumerate(candidates, start=1):
            objective, evidence_targets = _objective_for(candidate)
            if ambiguous:
                objective = "Clarify the scope before researching the question."
                evidence_targets = ("scope", "definitions", "authoritative context")
            subquestions.append(
                ResearchQuestion(
                    candidate,
                    question_id=f"{question.question_id}-sub-{index}",
                    objective=objective,
                    evidence_targets=evidence_targets,
                )
            )

        return ResearchDecomposition(
            question=question,
            subquestions=tuple(subquestions),
            ambiguous=ambiguous,
            notes=tuple(notes),
            max_subquestions=self.config.max_subquestions,
        )

    def decompose_text(self, text: str) -> ResearchDecomposition:
        """Validate and decompose raw user text at the application boundary."""

        return self.decompose(text)
