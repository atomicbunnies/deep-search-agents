"""Validated models for reproducible, case-level evaluations."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from deep_search_agents.domain import ResearchQuestion, ResearchRun, ValidationError


def _text(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(name, "must be a non-empty string")
    return value.strip()


def _texts(value: Any, name: str) -> tuple[str, ...]:
    if isinstance(value, (str, bytes)):
        raise ValidationError(name, "must be a sequence of strings")
    try:
        values = tuple(value)
    except TypeError as error:
        raise ValidationError(name, "must be a sequence of strings") from error
    return tuple(_text(item, name) for item in values)


def _mapping(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValidationError(name, "must be a mapping")
    return {str(key): item for key, item in value.items()}


@dataclass(frozen=True)
class EvaluationCase:
    """One replayable input plus automatic and human-review metadata."""

    case_id: str
    question: ResearchQuestion
    category: str
    split: str
    expected_source_urls: tuple[str, ...] = ()
    fixture: Mapping[str, Any] = field(default_factory=dict)
    human_review: Mapping[str, Any] = field(default_factory=dict)
    provenance: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "case_id", _text(self.case_id, "case_id"))
        if not isinstance(self.question, ResearchQuestion):
            raise ValidationError("question", "must be a ResearchQuestion")
        object.__setattr__(self, "category", _text(self.category, "category"))
        object.__setattr__(self, "split", _text(self.split, "split"))
        if self.split not in {"development", "holdout"}:
            raise ValidationError("split", "must be development or holdout")
        object.__setattr__(
            self, "expected_source_urls", _texts(self.expected_source_urls, "expected_source_urls")
        )
        object.__setattr__(self, "fixture", _mapping(self.fixture, "fixture"))
        object.__setattr__(self, "human_review", _mapping(self.human_review, "human_review"))
        object.__setattr__(self, "provenance", _text(self.provenance, "provenance"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EvaluationCase":
        values = dict(data)
        question = values.pop("question")
        if isinstance(question, str):
            question = ResearchQuestion(question, question_id=values["case_id"])
        elif isinstance(question, Mapping):
            question = ResearchQuestion.from_dict(question)
        return cls(question=question, **values)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "expected_source_urls": list(self.expected_source_urls),
            "fixture": dict(self.fixture),
            "human_review": dict(self.human_review),
            "provenance": self.provenance,
            "question": self.question.to_dict(),
            "split": self.split,
        }


@dataclass(frozen=True)
class EvaluationDataset:
    """A versioned evaluation dataset and its provenance record."""

    name: str
    version: str
    license: str
    origin: str
    preprocessing: tuple[str, ...]
    holdout_protocol: str
    cases: tuple[EvaluationCase, ...]

    def __post_init__(self) -> None:
        for name in ("name", "version", "license", "origin", "holdout_protocol"):
            object.__setattr__(self, name, _text(getattr(self, name), name))
        object.__setattr__(self, "preprocessing", _texts(self.preprocessing, "preprocessing"))
        object.__setattr__(self, "cases", tuple(self.cases))
        if not self.cases or not all(isinstance(item, EvaluationCase) for item in self.cases):
            raise ValidationError("cases", "must contain EvaluationCase values")
        case_ids = [item.case_id for item in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValidationError("cases", "case IDs must be unique")
        if not {item.split for item in self.cases}.issuperset({"development", "holdout"}):
            raise ValidationError("cases", "must include development and holdout cases")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EvaluationDataset":
        values = dict(data)
        values["cases"] = tuple(EvaluationCase.from_dict(item) for item in values["cases"])
        return cls(**values)

    @classmethod
    def load(cls, path: str | Path) -> "EvaluationDataset":
        with Path(path).open(encoding="utf-8") as stream:
            data = json.load(stream)
        if not isinstance(data, Mapping):
            raise ValidationError("dataset", "root must be a JSON object")
        return cls.from_dict(data)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cases": [item.to_dict() for item in self.cases],
            "holdout_protocol": self.holdout_protocol,
            "license": self.license,
            "name": self.name,
            "origin": self.origin,
            "preprocessing": list(self.preprocessing),
            "version": self.version,
        }


@dataclass(frozen=True)
class SystemConfiguration:
    """Configuration identity recorded alongside every case result."""

    system_id: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    role: str = "candidate"

    def __post_init__(self) -> None:
        object.__setattr__(self, "system_id", _text(self.system_id, "system_id"))
        object.__setattr__(self, "role", _text(self.role, "role"))
        if self.role not in {"baseline", "candidate", "ablation", "sensitivity"}:
            raise ValidationError("role", "is not a supported experiment role")
        object.__setattr__(self, "parameters", _mapping(self.parameters, "parameters"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "parameters": dict(sorted(self.parameters.items())),
            "role": self.role,
            "system_id": self.system_id,
        }

    def __hash__(self) -> int:
        parameters = json.dumps(self.parameters, sort_keys=True, separators=(",", ":"), default=str)
        return hash((self.system_id, self.role, parameters))


@dataclass(frozen=True)
class CaseResult:
    """Machine-readable result, including failures and unavailable metrics."""

    case_id: str
    system: SystemConfiguration
    status: str
    metrics: Mapping[str, float | None]
    run: ResearchRun | None = None
    error: Mapping[str, Any] | None = None
    elapsed_seconds: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "case_id", _text(self.case_id, "case_id"))
        if not isinstance(self.system, SystemConfiguration):
            raise ValidationError("system", "must be a SystemConfiguration")
        if self.status not in {"pending", "running", "completed", "failed"}:
            raise ValidationError("status", "is not a supported result status")
        metrics = _mapping(self.metrics, "metrics")
        if not all(
            value is None or (isinstance(value, (int, float)) and not isinstance(value, bool))
            for value in metrics.values()
        ):
            raise ValidationError("metrics", "values must be numeric or null")
        object.__setattr__(self, "metrics", metrics)
        if self.run is not None and not isinstance(self.run, ResearchRun):
            raise ValidationError("run", "must be a ResearchRun when provided")
        if self.error is not None:
            object.__setattr__(self, "error", _mapping(self.error, "error"))
        if self.elapsed_seconds is not None and (
            isinstance(self.elapsed_seconds, bool)
            or not isinstance(self.elapsed_seconds, (int, float))
            or self.elapsed_seconds < 0
        ):
            raise ValidationError("elapsed_seconds", "must be non-negative when provided")

    def to_dict(self, *, include_run: bool = True) -> dict[str, Any]:
        result: dict[str, Any] = {
            "case_id": self.case_id,
            "configuration": self.system.to_dict(),
            "elapsed_seconds": self.elapsed_seconds,
            "error": dict(self.error) if self.error else None,
            "metrics": {key: self.metrics[key] for key in sorted(self.metrics)},
            "status": self.status,
            "system_id": self.system.system_id,
        }
        if include_run:
            result["run"] = self.run.to_dict() if self.run else None
        return result


__all__ = [
    "CaseResult",
    "EvaluationCase",
    "EvaluationDataset",
    "SystemConfiguration",
]
