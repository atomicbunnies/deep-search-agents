"""Validated, serializable domain models for research runs."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, ClassVar, Mapping
from urllib.parse import urlparse

from deep_search_agents.domain.errors import ValidationError


def _require_text(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(field_name, "must be a non-empty string", value=value)
    return value.strip()


def _optional_text(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise ValidationError(field_name, "must be a string")
    return value.strip()


def _string_mapping(value: Mapping[str, str], field_name: str) -> dict[str, str]:
    if not isinstance(value, Mapping):
        raise ValidationError(field_name, "must be a mapping of strings")
    if not all(isinstance(key, str) and isinstance(item, str) for key, item in value.items()):
        raise ValidationError(field_name, "must be a mapping of strings")
    return dict(value)


def _number_mapping(value: Mapping[str, float], field_name: str) -> dict[str, float]:
    if not isinstance(value, Mapping):
        raise ValidationError(field_name, "must be a mapping of numbers")
    normalized: dict[str, float] = {}
    for key, item in value.items():
        if not isinstance(key, str) or isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValidationError(field_name, "must be a mapping of numbers")
        normalized[key] = float(item)
    return normalized


def _tuple_value(value: Any, field_name: str) -> tuple[Any, ...]:
    if isinstance(value, (str, bytes)):
        raise ValidationError(field_name, "must be a sequence, not a string")
    try:
        return tuple(value)
    except TypeError as error:
        raise ValidationError(field_name, "must be a sequence") from error


def _text_tuple(value: Any, field_name: str) -> tuple[str, ...]:
    return tuple(_require_text(item, field_name) for item in _tuple_value(value, field_name))


def _error_record(value: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValidationError("errors", "must contain structured error mappings")
    if not isinstance(value.get("code"), str) or not value["code"].strip():
        raise ValidationError("errors", "each error must contain a non-empty code")
    if not isinstance(value.get("message"), str) or not value["message"].strip():
        raise ValidationError("errors", "each error must contain a non-empty message")
    if "details" in value and not isinstance(value["details"], Mapping):
        raise ValidationError("errors", "error details must be a mapping")
    return dict(value)


def _validate_url(value: str, field_name: str = "url") -> str:
    value = _require_text(value, field_name)
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValidationError(field_name, "must be an absolute HTTP(S) URL", value=value)
    return value


def _json_value(value: Any) -> Any:
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if isinstance(value, Mapping):
        return {str(key): _json_value(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    return value


class Serializable:
    """Mixin providing deterministic dictionary and JSON serialization."""

    def to_dict(self) -> dict[str, Any]:
        return {
            key: _json_value(value)
            for key, value in sorted(self.__dict__.items())
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class ResearchQuestion(Serializable):
    text: str
    question_id: str = "question-1"
    objective: str = ""
    evidence_targets: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "text", _require_text(self.text, "text"))
        object.__setattr__(self, "question_id", _require_text(self.question_id, "question_id"))
        object.__setattr__(self, "objective", _optional_text(self.objective, "objective"))
        object.__setattr__(
            self,
            "evidence_targets",
            _text_tuple(self.evidence_targets, "evidence_targets"),
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ResearchQuestion":
        return cls(**dict(data))


@dataclass(frozen=True)
class SearchQuery(Serializable):
    query: str
    purpose: str
    query_id: str = "query-1"
    question_id: str = "question-1"
    objective_id: str = ""

    def __post_init__(self) -> None:
        for name in ("query", "purpose", "query_id", "question_id"):
            object.__setattr__(self, name, _require_text(getattr(self, name), name))
        objective_id = self.objective_id or self.question_id
        object.__setattr__(self, "objective_id", _require_text(objective_id, "objective_id"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SearchQuery":
        return cls(**dict(data))


@dataclass(frozen=True)
class SearchPlan(Serializable):
    question: ResearchQuestion
    subquestions: tuple[ResearchQuestion, ...]
    queries: tuple[SearchQuery, ...]
    assumptions: tuple[str, ...] = ()
    stopping_conditions: tuple[str, ...] = ()
    risks: tuple[str, ...] = ()
    max_queries: int = 10
    max_query_length: int = 160

    def __post_init__(self) -> None:
        if not isinstance(self.question, ResearchQuestion):
            raise ValidationError("question", "must be a ResearchQuestion")
        object.__setattr__(self, "subquestions", _tuple_value(self.subquestions, "subquestions"))
        object.__setattr__(self, "queries", _tuple_value(self.queries, "queries"))
        object.__setattr__(self, "assumptions", _text_tuple(self.assumptions, "assumptions"))
        object.__setattr__(
            self,
            "stopping_conditions",
            _text_tuple(self.stopping_conditions, "stopping_conditions"),
        )
        object.__setattr__(self, "risks", _text_tuple(self.risks, "risks"))
        if (
            isinstance(self.max_queries, bool)
            or not isinstance(self.max_queries, int)
            or self.max_queries < 1
        ):
            raise ValidationError("max_queries", "must be a positive integer", value=self.max_queries)
        if (
            isinstance(self.max_query_length, bool)
            or not isinstance(self.max_query_length, int)
            or self.max_query_length < 1
        ):
            raise ValidationError(
                "max_query_length",
                "must be a positive integer",
                value=self.max_query_length,
            )
        if not self.subquestions:
            raise ValidationError("subquestions", "must contain at least one question")
        if not self.queries:
            raise ValidationError("queries", "must contain at least one search query")
        if not all(isinstance(item, ResearchQuestion) for item in self.subquestions):
            raise ValidationError("subquestions", "must contain ResearchQuestion values")
        if not all(isinstance(item, SearchQuery) for item in self.queries):
            raise ValidationError("queries", "must contain SearchQuery values")
        question_ids = {item.question_id for item in self.subquestions}
        if len(question_ids) != len(self.subquestions):
            raise ValidationError("subquestions", "question IDs must be unique")
        if len(self.queries) > self.max_queries:
            raise ValidationError("queries", "exceeds max_queries", value=len(self.queries))
        if any(len(item.query) > self.max_query_length for item in self.queries):
            raise ValidationError("queries", "contains a query longer than max_query_length")
        allowed_objective_ids = question_ids | {self.question.question_id}
        if any(item.objective_id not in allowed_objective_ids for item in self.queries):
            raise ValidationError("queries", "each query must reference a sub-question objective")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SearchPlan":
        values = dict(data)
        values["question"] = ResearchQuestion.from_dict(values["question"])
        values["subquestions"] = tuple(
            ResearchQuestion.from_dict(item) for item in values["subquestions"]
        )
        values["queries"] = tuple(SearchQuery.from_dict(item) for item in values["queries"])
        return cls(**values)


@dataclass(frozen=True)
class ResearchDecomposition(Serializable):
    """A bounded, inspectable decomposition of an original research question."""

    question: ResearchQuestion
    subquestions: tuple[ResearchQuestion, ...]
    ambiguous: bool = False
    notes: tuple[str, ...] = ()
    max_subquestions: int = 5

    def __post_init__(self) -> None:
        if not isinstance(self.question, ResearchQuestion):
            raise ValidationError("question", "must be a ResearchQuestion")
        object.__setattr__(self, "subquestions", _tuple_value(self.subquestions, "subquestions"))
        object.__setattr__(self, "notes", _text_tuple(self.notes, "notes"))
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
        if not isinstance(self.ambiguous, bool):
            raise ValidationError("ambiguous", "must be a boolean")
        if not self.subquestions:
            raise ValidationError("subquestions", "must contain at least one question")
        if len(self.subquestions) > self.max_subquestions:
            raise ValidationError(
                "subquestions",
                "exceeds max_subquestions",
                value=len(self.subquestions),
            )
        if not all(isinstance(item, ResearchQuestion) for item in self.subquestions):
            raise ValidationError("subquestions", "must contain ResearchQuestion values")
        if any(not item.objective or not item.evidence_targets for item in self.subquestions):
            raise ValidationError(
                "subquestions",
                "each sub-question must define an objective and evidence targets",
            )
        question_ids = {item.question_id for item in self.subquestions}
        if len(question_ids) != len(self.subquestions):
            raise ValidationError("subquestions", "question IDs must be unique")
        if self.ambiguous and not self.notes:
            raise ValidationError("notes", "ambiguous decompositions require an explanatory note")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ResearchDecomposition":
        values = dict(data)
        values["question"] = ResearchQuestion.from_dict(values["question"])
        values["subquestions"] = tuple(
            ResearchQuestion.from_dict(item) for item in values["subquestions"]
        )
        return cls(**values)


@dataclass(frozen=True)
class SourceRecord(Serializable):
    """A source identity and retrieval snapshot retained by evidence models."""

    source_id: str
    url: str
    title: str = ""
    retrieved_at: str = "unknown"
    metadata: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "source_id", _require_text(self.source_id, "source_id"))
        object.__setattr__(self, "url", _validate_url(self.url))
        object.__setattr__(self, "title", _optional_text(self.title, "title"))
        object.__setattr__(self, "retrieved_at", _require_text(self.retrieved_at, "retrieved_at"))
        object.__setattr__(self, "metadata", _string_mapping(self.metadata, "metadata"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SourceRecord":
        return cls(**dict(data))


@dataclass(frozen=True)
class Claim(Serializable):
    """A claim with explicit links to the evidence used to assess it."""

    claim_id: str
    text: str
    objective_id: str = ""
    evidence_ids: tuple[str, ...] = ()
    verification_state: str = "inconclusive"

    VALID_STATES: ClassVar[frozenset[str]] = frozenset(
        {"supported", "contradicted", "inconclusive", "unsupported"}
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "claim_id", _require_text(self.claim_id, "claim_id"))
        object.__setattr__(self, "text", _require_text(self.text, "text"))
        object.__setattr__(self, "objective_id", _optional_text(self.objective_id, "objective_id"))
        object.__setattr__(self, "evidence_ids", _text_tuple(self.evidence_ids, "evidence_ids"))
        object.__setattr__(
            self,
            "verification_state",
            _require_text(self.verification_state, "verification_state"),
        )
        if self.verification_state not in self.VALID_STATES:
            raise ValidationError("verification_state", "is not a supported claim state")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Claim":
        return cls(**dict(data))


@dataclass(frozen=True)
class VerificationResult(Serializable):
    """A transparent comparison of one claim with its available evidence."""

    claim_id: str
    claim: str
    state: str
    reason_code: str
    supporting_evidence_ids: tuple[str, ...] = ()
    contradicting_evidence_ids: tuple[str, ...] = ()
    inconclusive_evidence_ids: tuple[str, ...] = ()
    source_urls: tuple[str, ...] = ()
    explanation: str = ""

    VALID_STATES: ClassVar[frozenset[str]] = Claim.VALID_STATES
    VALID_REASONS: ClassVar[frozenset[str]] = frozenset(
        {
            "corroborated",
            "contradicted",
            "mixed_evidence",
            "not_found",
            "unsupported_claim",
            "inconclusive_evidence",
        }
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "claim_id", _require_text(self.claim_id, "claim_id"))
        object.__setattr__(self, "claim", _require_text(self.claim, "claim"))
        object.__setattr__(self, "state", _require_text(self.state, "state"))
        object.__setattr__(self, "reason_code", _require_text(self.reason_code, "reason_code"))
        if self.state not in self.VALID_STATES:
            raise ValidationError("state", "is not a supported verification state")
        if self.reason_code not in self.VALID_REASONS:
            raise ValidationError("reason_code", "is not a supported verification reason")
        for name in (
            "supporting_evidence_ids",
            "contradicting_evidence_ids",
            "inconclusive_evidence_ids",
        ):
            object.__setattr__(self, name, _text_tuple(getattr(self, name), name))
        object.__setattr__(
            self,
            "source_urls",
            tuple(
                _validate_url(url, "source_urls")
                for url in _tuple_value(self.source_urls, "source_urls")
            ),
        )
        object.__setattr__(self, "explanation", _require_text(self.explanation, "explanation"))

    def to_report_context(self) -> dict[str, Any]:
        """Return a stable mapping suitable for report-generation input."""

        return self.to_dict()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "VerificationResult":
        return cls(**dict(data))


@dataclass(frozen=True)
class VerificationReport(Serializable):
    """Deterministic claim verification results and their source inventory."""

    results: tuple[VerificationResult, ...] = ()
    source_urls: tuple[str, ...] = ()
    summary: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "results", _tuple_value(self.results, "results"))
        if not all(isinstance(item, VerificationResult) for item in self.results):
            raise ValidationError("results", "must contain VerificationResult values")
        object.__setattr__(
            self,
            "source_urls",
            tuple(
                _validate_url(url, "source_urls")
                for url in _tuple_value(self.source_urls, "source_urls")
            ),
        )
        object.__setattr__(self, "summary", _optional_text(self.summary, "summary"))

    def to_report_context(self) -> dict[str, Any]:
        """Return verification data without claiming independent fact checking."""

        return self.to_dict()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "VerificationReport":
        values = dict(data)
        values["results"] = tuple(
            VerificationResult.from_dict(item) for item in values.get("results", ())
        )
        return cls(**values)


@dataclass(frozen=True)
class RunAction(Serializable):
    """The inspectable final state of one bounded search-run action."""

    action_id: str
    action_type: str
    target_id: str
    status: str
    round_number: int = 1
    message: str = ""
    details: Mapping[str, Any] = field(default_factory=dict)

    VALID_TYPES: ClassVar[frozenset[str]] = frozenset({"search", "fetch"})
    VALID_STATUSES: ClassVar[frozenset[str]] = frozenset(
        {"pending", "running", "completed", "failed", "skipped"}
    )

    def __post_init__(self) -> None:
        for name in ("action_id", "action_type", "target_id", "status"):
            object.__setattr__(self, name, _require_text(getattr(self, name), name))
        object.__setattr__(self, "message", _optional_text(self.message, "message"))
        if self.action_type not in self.VALID_TYPES:
            raise ValidationError("action_type", "is not a supported run action type")
        if self.status not in self.VALID_STATUSES:
            raise ValidationError("status", "is not a supported run action status")
        if (
            isinstance(self.round_number, bool)
            or not isinstance(self.round_number, int)
            or self.round_number < 1
        ):
            raise ValidationError("round_number", "must be a positive integer", value=self.round_number)
        if not isinstance(self.details, Mapping):
            raise ValidationError("details", "must be a mapping")
        object.__setattr__(self, "details", dict(self.details))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RunAction":
        return cls(**dict(data))


@dataclass(frozen=True)
class RunTraceEvent(Serializable):
    """A continuation or stopping decision recorded by an iterative agent."""

    round_number: int
    decision: str
    reason: str
    gap_ids: tuple[str, ...] = ()
    query_ids: tuple[str, ...] = ()

    VALID_DECISIONS: ClassVar[frozenset[str]] = frozenset({"continue", "stop"})

    def __post_init__(self) -> None:
        if (
            isinstance(self.round_number, bool)
            or not isinstance(self.round_number, int)
            or self.round_number < 1
        ):
            raise ValidationError("round_number", "must be a positive integer", value=self.round_number)
        object.__setattr__(self, "decision", _require_text(self.decision, "decision"))
        object.__setattr__(self, "reason", _require_text(self.reason, "reason"))
        object.__setattr__(self, "gap_ids", _text_tuple(self.gap_ids, "gap_ids"))
        object.__setattr__(self, "query_ids", _text_tuple(self.query_ids, "query_ids"))
        if self.decision not in self.VALID_DECISIONS:
            raise ValidationError("decision", "is not a supported trace decision")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RunTraceEvent":
        return cls(**dict(data))


@dataclass(frozen=True)
class SearchResult(Serializable):
    url: str
    title: str
    snippet: str = ""
    query_id: str = "query-1"
    rank: int | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "url", _validate_url(self.url))
        object.__setattr__(self, "title", _require_text(self.title, "title"))
        object.__setattr__(self, "snippet", _optional_text(self.snippet, "snippet"))
        object.__setattr__(self, "query_id", _require_text(self.query_id, "query_id"))
        if self.rank is not None and (
            isinstance(self.rank, bool) or not isinstance(self.rank, int) or self.rank < 1
        ):
            raise ValidationError("rank", "must be a positive integer when provided", value=self.rank)
        object.__setattr__(self, "metadata", _string_mapping(self.metadata, "metadata"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SearchResult":
        return cls(**dict(data))


@dataclass(frozen=True)
class Document(Serializable):
    url: str
    content: str
    title: str = ""
    content_type: str = "text/html"
    metadata: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "url", _validate_url(self.url))
        if not isinstance(self.content, str):
            raise ValidationError("content", "must be a string")
        object.__setattr__(self, "title", _optional_text(self.title, "title"))
        object.__setattr__(self, "content_type", _require_text(self.content_type, "content_type"))
        object.__setattr__(self, "metadata", _string_mapping(self.metadata, "metadata"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Document":
        return cls(**dict(data))


@dataclass(frozen=True)
class Evidence(Serializable):
    evidence_id: str
    claim: str
    passage: str
    source_url: str
    source_location: str = ""
    relevance_score: float = 0.0
    status: str = "candidate"
    claim_id: str = ""
    objective_id: str = ""
    source_id: str = ""
    retrieved_at: str = "unknown"
    source_title: str = ""
    source_metadata: Mapping[str, str] = field(default_factory=dict)
    source_urls: tuple[str, ...] = ()
    ranking_score: float = 0.0
    ranking_signals: Mapping[str, float] = field(default_factory=dict)
    ranking_explanation: str = ""
    duplicate_group_id: str = ""

    VALID_STATUSES: ClassVar[frozenset[str]] = frozenset(
        {"candidate", "supporting", "contradicting", "inconclusive", "unsupported"}
    )

    def __post_init__(self) -> None:
        for name in ("evidence_id", "claim", "passage"):
            object.__setattr__(self, name, _require_text(getattr(self, name), name))
        object.__setattr__(self, "source_url", _validate_url(self.source_url, "source_url"))
        object.__setattr__(
            self,
            "source_location",
            _require_text(self.source_location or "document", "source_location"),
        )
        if (
            isinstance(self.relevance_score, bool)
            or not isinstance(self.relevance_score, (int, float))
            or not 0.0 <= self.relevance_score <= 1.0
        ):
            raise ValidationError("relevance_score", "must be between 0 and 1", value=self.relevance_score)
        object.__setattr__(self, "status", _require_text(self.status, "status"))
        if self.status not in self.VALID_STATUSES:
            raise ValidationError("status", "is not a supported evidence state")
        object.__setattr__(self, "claim_id", _optional_text(self.claim_id, "claim_id"))
        object.__setattr__(self, "objective_id", _optional_text(self.objective_id, "objective_id"))
        source_id = _optional_text(self.source_id, "source_id") or self.source_url
        object.__setattr__(self, "source_id", source_id)
        object.__setattr__(self, "retrieved_at", _require_text(self.retrieved_at, "retrieved_at"))
        object.__setattr__(self, "source_title", _optional_text(self.source_title, "source_title"))
        object.__setattr__(
            self,
            "source_metadata",
            _string_mapping(self.source_metadata, "source_metadata"),
        )
        source_urls = self.source_urls or (self.source_url,)
        normalized_urls = tuple(_validate_url(url, "source_urls") for url in source_urls)
        object.__setattr__(self, "source_urls", normalized_urls)
        if (
            isinstance(self.ranking_score, bool)
            or not isinstance(self.ranking_score, (int, float))
            or not 0.0 <= self.ranking_score <= 1.0
        ):
            raise ValidationError("ranking_score", "must be between 0 and 1", value=self.ranking_score)
        object.__setattr__(self, "ranking_signals", _number_mapping(self.ranking_signals, "ranking_signals"))
        object.__setattr__(
            self,
            "ranking_explanation",
            _optional_text(self.ranking_explanation, "ranking_explanation"),
        )
        object.__setattr__(
            self,
            "duplicate_group_id",
            _optional_text(self.duplicate_group_id, "duplicate_group_id"),
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Evidence":
        return cls(**dict(data))


@dataclass(frozen=True)
class EvidenceBundle(Serializable):
    """Serializable source, claim, and evidence records for downstream consumers."""

    sources: tuple[SourceRecord, ...] = ()
    claims: tuple[Claim, ...] = ()
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "sources", _tuple_value(self.sources, "sources"))
        object.__setattr__(self, "claims", _tuple_value(self.claims, "claims"))
        object.__setattr__(self, "evidence", _tuple_value(self.evidence, "evidence"))
        if not all(isinstance(item, SourceRecord) for item in self.sources):
            raise ValidationError("sources", "must contain SourceRecord values")
        if not all(isinstance(item, Claim) for item in self.claims):
            raise ValidationError("claims", "must contain Claim values")
        if not all(isinstance(item, Evidence) for item in self.evidence):
            raise ValidationError("evidence", "must contain Evidence values")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EvidenceBundle":
        values = dict(data)
        values["sources"] = tuple(SourceRecord.from_dict(item) for item in values.get("sources", ()))
        values["claims"] = tuple(Claim.from_dict(item) for item in values.get("claims", ()))
        values["evidence"] = tuple(Evidence.from_dict(item) for item in values.get("evidence", ()))
        return cls(**values)


@dataclass(frozen=True)
class ReportSection(Serializable):
    """A structured report section with explicit evidence and citation links."""

    section_id: str
    title: str
    content: str
    objective_id: str = ""
    evidence_ids: tuple[str, ...] = ()
    citation_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "section_id", _require_text(self.section_id, "section_id"))
        object.__setattr__(self, "title", _require_text(self.title, "title"))
        object.__setattr__(self, "content", _require_text(self.content, "content"))
        object.__setattr__(self, "objective_id", _optional_text(self.objective_id, "objective_id"))
        object.__setattr__(self, "evidence_ids", _text_tuple(self.evidence_ids, "evidence_ids"))
        object.__setattr__(self, "citation_ids", _text_tuple(self.citation_ids, "citation_ids"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ReportSection":
        return cls(**dict(data))


@dataclass(frozen=True)
class Citation(Serializable):
    citation_id: str
    source_url: str
    title: str = ""
    locator: str = ""
    evidence_ids: tuple[str, ...] = ()
    source_id: str = ""
    claim_id: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "citation_id", _require_text(self.citation_id, "citation_id"))
        object.__setattr__(self, "source_url", _validate_url(self.source_url, "source_url"))
        object.__setattr__(self, "title", _optional_text(self.title, "title"))
        object.__setattr__(self, "locator", _optional_text(self.locator, "locator"))
        object.__setattr__(self, "evidence_ids", _text_tuple(self.evidence_ids, "evidence_ids"))
        object.__setattr__(self, "source_id", _optional_text(self.source_id, "source_id"))
        object.__setattr__(self, "claim_id", _optional_text(self.claim_id, "claim_id"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Citation":
        return cls(**dict(data))


@dataclass(frozen=True)
class ResearchReport(Serializable):
    question: ResearchQuestion
    content: str
    citations: tuple[Citation, ...] = ()
    unresolved_questions: tuple[str, ...] = ()
    metadata: Mapping[str, str] = field(default_factory=dict)
    sections: tuple[ReportSection, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.question, ResearchQuestion):
            raise ValidationError("question", "must be a ResearchQuestion")
        if not isinstance(self.content, str):
            raise ValidationError("content", "must be a string")
        object.__setattr__(self, "citations", _tuple_value(self.citations, "citations"))
        object.__setattr__(
            self,
            "unresolved_questions",
            _text_tuple(self.unresolved_questions, "unresolved_questions"),
        )
        object.__setattr__(self, "metadata", _string_mapping(self.metadata, "metadata"))
        object.__setattr__(self, "sections", _tuple_value(self.sections, "sections"))
        if not all(isinstance(item, Citation) for item in self.citations):
            raise ValidationError("citations", "must contain Citation values")
        if not all(isinstance(item, ReportSection) for item in self.sections):
            raise ValidationError("sections", "must contain ReportSection values")
        section_ids = [item.section_id for item in self.sections]
        if len(section_ids) != len(set(section_ids)):
            raise ValidationError("sections", "section IDs must be unique")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ResearchReport":
        values = dict(data)
        values["question"] = ResearchQuestion.from_dict(values["question"])
        values["citations"] = tuple(Citation.from_dict(item) for item in values.get("citations", ()))
        values["sections"] = tuple(
            ReportSection.from_dict(item) for item in values.get("sections", ())
        )
        return cls(**values)


@dataclass(frozen=True)
class ResearchRun(Serializable):
    run_id: str
    question: ResearchQuestion
    status: str = "pending"
    plan: SearchPlan | None = None
    results: tuple[SearchResult, ...] = ()
    documents: tuple[Document, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    report: ResearchReport | None = None
    errors: tuple[Mapping[str, Any], ...] = ()
    actions: tuple[RunAction, ...] = ()
    trace: tuple[RunTraceEvent, ...] = ()

    VALID_STATUSES: ClassVar[frozenset[str]] = frozenset(
        {"pending", "running", "completed", "failed"}
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "run_id", _require_text(self.run_id, "run_id"))
        if not isinstance(self.question, ResearchQuestion):
            raise ValidationError("question", "must be a ResearchQuestion")
        if not isinstance(self.status, str) or self.status not in self.VALID_STATUSES:
            raise ValidationError("status", "is not a supported run status", value=self.status)
        if self.plan is not None and not isinstance(self.plan, SearchPlan):
            raise ValidationError("plan", "must be a SearchPlan when provided")
        object.__setattr__(self, "results", _tuple_value(self.results, "results"))
        object.__setattr__(self, "documents", _tuple_value(self.documents, "documents"))
        object.__setattr__(self, "evidence", _tuple_value(self.evidence, "evidence"))
        object.__setattr__(
            self,
            "errors",
            tuple(_error_record(error) for error in _tuple_value(self.errors, "errors")),
        )
        object.__setattr__(
            self,
            "actions",
            _tuple_value(self.actions, "actions"),
        )
        object.__setattr__(self, "trace", _tuple_value(self.trace, "trace"))
        if not all(isinstance(item, SearchResult) for item in self.results):
            raise ValidationError("results", "must contain SearchResult values")
        if not all(isinstance(item, Document) for item in self.documents):
            raise ValidationError("documents", "must contain Document values")
        if not all(isinstance(item, Evidence) for item in self.evidence):
            raise ValidationError("evidence", "must contain Evidence values")
        if not all(isinstance(item, RunAction) for item in self.actions):
            raise ValidationError("actions", "must contain RunAction values")
        if not all(isinstance(item, RunTraceEvent) for item in self.trace):
            raise ValidationError("trace", "must contain RunTraceEvent values")
        if self.report is not None and not isinstance(self.report, ResearchReport):
            raise ValidationError("report", "must be a ResearchReport when provided")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ResearchRun":
        values = dict(data)
        values["question"] = ResearchQuestion.from_dict(values["question"])
        if values.get("plan") is not None:
            values["plan"] = SearchPlan.from_dict(values["plan"])
        values["results"] = tuple(SearchResult.from_dict(item) for item in values.get("results", ()))
        values["documents"] = tuple(Document.from_dict(item) for item in values.get("documents", ()))
        values["evidence"] = tuple(Evidence.from_dict(item) for item in values.get("evidence", ()))
        values["actions"] = tuple(RunAction.from_dict(item) for item in values.get("actions", ()))
        values["trace"] = tuple(RunTraceEvent.from_dict(item) for item in values.get("trace", ()))
        if values.get("report") is not None:
            values["report"] = ResearchReport.from_dict(values["report"])
        return cls(**values)
