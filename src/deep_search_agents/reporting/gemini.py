"""Replaceable Gemini report generation with strict offline-test boundaries."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from deep_search_agents.config import AppConfig, ConfigurationError
from deep_search_agents.domain import (
    Citation,
    Evidence,
    ProviderError,
    ReportSection,
    ResearchQuestion,
    ResearchReport,
    ValidationError,
)
from deep_search_agents.reporting.generator import CitationBackedReportGenerator


_CITATION_TOKEN = r"[A-Za-z0-9][A-Za-z0-9_.:-]*"
_CITATION_REFERENCE = re.compile(
    rf"\[\s*({_CITATION_TOKEN}(?:\s*[,;]\s*{_CITATION_TOKEN})*)\s*\]"
)
_REPORT_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "content": {"type": "string"},
        "citation_ids": {"type": "array", "items": {"type": "string"}},
        "unresolved_questions": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["content", "citation_ids", "unresolved_questions"],
}
_MAX_CITATION_CORRECTION_ATTEMPTS = 1


def _retryable_citation_error(message: str) -> ValidationError:
    error = ValidationError("model_output", message)
    error.details["citation_alignment"] = "retryable"
    return error


def _safe_provider_diagnostics(error: Exception) -> dict[str, object]:
    """Return bounded diagnostics without copying provider error text."""

    details: dict[str, object] = {"exception_type": type(error).__name__}
    status_code = getattr(error, "code", None)
    if not isinstance(status_code, int):
        response = getattr(error, "response", None)
        status_code = getattr(response, "status_code", None)
    if isinstance(status_code, int) and 100 <= status_code <= 599:
        details["status_code"] = status_code

    provider_status = getattr(error, "status", None)
    if isinstance(provider_status, str) and re.fullmatch(r"[A-Z0-9_ -]{1,64}", provider_status):
        details["provider_status"] = provider_status

    error_type = type(error).__name__.casefold()
    if status_code in {401, 403} or provider_status in {"UNAUTHENTICATED", "PERMISSION_DENIED"}:
        category = "authentication_or_permission"
    elif status_code == 429 or provider_status in {"RESOURCE_EXHAUSTED", "QUOTA_EXCEEDED"}:
        category = "quota_or_rate_limit"
    elif status_code == 404 or provider_status == "NOT_FOUND":
        category = "model_or_endpoint"
    elif status_code == 400 or provider_status in {"INVALID_ARGUMENT", "FAILED_PRECONDITION"}:
        category = "invalid_request"
    elif "timeout" in error_type:
        category = "timeout"
    else:
        category = "provider"
    details["category"] = category
    return details


class GeminiReportGenerator(CitationBackedReportGenerator):
    """Generate concise evidence-grounded reports through an injected Gemini client.

    The client is injected in tests and may be created from the optional
    ``google-genai`` SDK in production. The adapter receives already-bounded
    evidence and rejects output that cannot be traced to the supplied citations.
    """

    def __init__(
        self,
        *,
        model_name: str,
        api_key: str | None = None,
        client: Any | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        super().__init__()
        if not isinstance(model_name, str) or not model_name.strip():
            raise ConfigurationError("MODEL_NAME must not be empty", field_name="MODEL_NAME")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or timeout_seconds <= 0
        ):
            raise ConfigurationError(
                "REQUEST_TIMEOUT_SECONDS must be positive",
                field_name="REQUEST_TIMEOUT_SECONDS",
            )
        self.model_name = model_name.strip()
        self.timeout_seconds = float(timeout_seconds)
        self.client = (
            client
            if client is not None
            else self._create_client(api_key, self.timeout_seconds)
        )

    @staticmethod
    def _create_client(api_key: str | None, timeout_seconds: float) -> Any:
        if not api_key:
            raise ConfigurationError(
                "MODEL_API_KEY or GEMINI_API_KEY is required for Gemini",
                field_name="MODEL_API_KEY",
            )
        try:
            from google import genai
            from google.genai import types
        except ImportError as error:
            raise ConfigurationError(
                "Gemini requires the optional 'google-genai' dependency",
                field_name="MODEL_PROVIDER",
            ) from error
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=max(1, int(timeout_seconds * 1000)),
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def generate(
        self,
        question: ResearchQuestion,
        evidence: Sequence[Evidence],
        citations: Sequence[Citation],
    ) -> ResearchReport:
        evidence_values = self._evidence(evidence)
        citation_values = self._citations(citations)
        if not evidence_values:
            return self._insufficient_report(question)

        citations_by_id = {item.citation_id: item for item in citation_values}
        prompt = self._prompt(question, evidence_values, citation_values)
        correction_attempts = 0
        for attempt in range(_MAX_CITATION_CORRECTION_ATTEMPTS + 1):
            payload = self._request(prompt)
            try:
                content, citation_ids, unresolved = self._validated_model_output(
                    payload,
                    citations_by_id,
                )
            except ValidationError as error:
                if (
                    attempt < _MAX_CITATION_CORRECTION_ATTEMPTS
                    and error.details.get("citation_alignment") == "retryable"
                ):
                    correction_attempts += 1
                    prompt = self._correction_prompt(prompt)
                    continue
                raise

            if len(content.split()) > 1_200:
                raise ValidationError("model_output", "generated report exceeds the word limit")

            selected_citations = tuple(
                citations_by_id[citation_id] for citation_id in citation_ids
            )
            evidence_ids = tuple(
                dict.fromkeys(
                    evidence_id
                    for citation in selected_citations
                    for evidence_id in citation.evidence_ids
                )
            )
            report = ResearchReport(
                question=question,
                content=content,
                citations=selected_citations,
                unresolved_questions=unresolved,
                metadata={
                    "generator": "gemini",
                    "model_name": self.model_name,
                    "evidence_count": str(len(evidence_values)),
                    "citation_count": str(len(selected_citations)),
                    "citation_correction_attempts": str(correction_attempts),
                },
                sections=(
                    ReportSection("original-question", "Original research question", question.text),
                    ReportSection(
                        "answer",
                        "Answer",
                        content,
                        evidence_ids=evidence_ids,
                        citation_ids=tuple(citation_ids),
                    ),
                    ReportSection(
                        "limitations",
                        "Limitations and unresolved questions",
                        "\n".join(
                            f"- {item}" for item in unresolved
                        ) or "- No additional limitations were returned by the model.",
                    ),
                ),
            )
            self.validator.validate(report, evidence_values)
            return report

        raise AssertionError("citation correction loop exhausted unexpectedly")

    @classmethod
    def _validated_model_output(
        cls,
        payload: object,
        citations_by_id: Mapping[str, Citation],
    ) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
        content, citation_ids, unresolved = cls._parse_payload(payload)
        content, inline_ids = cls._normalize_inline_citations(content)
        inventory_ids = set(citations_by_id)
        returned_ids = set(citation_ids)
        unknown_returned = returned_ids - inventory_ids
        unknown_inline = inline_ids - inventory_ids
        if unknown_returned or unknown_inline or inline_ids != returned_ids:
            error = ValidationError(
                "model_output",
                "inline citations do not match the supplied citation inventory",
            )
            error.details.update(
                {
                    "citation_alignment": "retryable",
                    "inline_citation_ids": sorted(inline_ids),
                    "returned_citation_ids": sorted(returned_ids),
                    "inventory_citation_ids": sorted(inventory_ids),
                    "unknown_inline_citation_ids": sorted(unknown_inline),
                    "unknown_returned_citation_ids": sorted(unknown_returned),
                }
            )
            raise error
        if not inline_ids:
            error = ValidationError(
                "model_output",
                "a report with evidence must contain at least one inline citation",
            )
            error.details["citation_alignment"] = "retryable"
            raise error
        return content, citation_ids, unresolved

    @staticmethod
    def _normalize_inline_citations(content: str) -> tuple[str, set[str]]:
        """Normalize grouped citation markers without accepting unknown IDs."""

        references: set[str] = set()

        def replace(match: re.Match[str]) -> str:
            ids = tuple(
                item.strip()
                for item in re.split(r"\s*[,;]\s*", match.group(1))
            )
            references.update(ids)
            return " ".join(f"[{citation_id}]" for citation_id in ids)

        return _CITATION_REFERENCE.sub(replace, content), references

    @staticmethod
    def _correction_prompt(prompt: str) -> str:
        return (
            f"{prompt}\n\n"
            "Correction required: return the same JSON shape using only citation IDs "
            "from the supplied inventory. The set of citation_ids must exactly match "
            "the inline citations in content. Format every citation as [citation-id] "
            "or as a comma-separated group such as [citation-1, citation-2]. "
            "Do not invent, omit, or rename citations."
        )

    def _request(self, prompt: str) -> object:
        try:
            interactions = getattr(self.client, "interactions", None)
            if interactions is not None and hasattr(interactions, "create"):
                return interactions.create(
                    model=self.model_name,
                    input=prompt,
                    timeout=self.timeout_seconds,
                    response_format={
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": _REPORT_RESPONSE_SCHEMA,
                    },
                )
            models = getattr(self.client, "models", None)
            if models is not None and hasattr(models, "generate_content"):
                return models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config={"response_mime_type": "application/json"},
                )
        except Exception as error:
            provider_error = ProviderError(
                "gemini",
                "Gemini report generation failed",
                retryable=True,
            )
            provider_error.details.update(_safe_provider_diagnostics(error))
            raise provider_error from error
        raise ConfigurationError(
            "Gemini client does not expose a supported generation API",
            field_name="MODEL_PROVIDER",
        )

    @staticmethod
    def _parse_payload(payload: object) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
        if isinstance(payload, Mapping):
            data = dict(payload)
        else:
            text = getattr(payload, "text", None) or getattr(payload, "output_text", None)
            if text is None:
                outputs = getattr(payload, "outputs", None)
                if outputs:
                    first = outputs[0]
                    text = getattr(first, "text", None) or getattr(first, "content", None)
            if not isinstance(text, str):
                raise ValidationError("model_output", "Gemini response did not contain JSON text")
            cleaned = text.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
            try:
                data = json.loads(cleaned)
            except (TypeError, ValueError) as error:
                raise ValidationError("model_output", "Gemini response was not valid JSON") from error
        if not isinstance(data, Mapping):
            raise ValidationError("model_output", "Gemini response must be a JSON object")
        content = data.get("content")
        citation_ids = data.get("citation_ids", ())
        unresolved = data.get("unresolved_questions", ())
        if not isinstance(content, str) or not content.strip():
            raise ValidationError("model_output", "Gemini response content must be non-empty text")
        if isinstance(citation_ids, (str, bytes)) or not isinstance(citation_ids, Sequence):
            raise _retryable_citation_error("citation_ids must be a sequence")
        if isinstance(unresolved, (str, bytes)) or not isinstance(unresolved, Sequence):
            raise ValidationError("model_output", "unresolved_questions must be a sequence")
        if not all(isinstance(item, str) and item.strip() for item in citation_ids):
            raise _retryable_citation_error(
                "citation_ids must contain text identifiers"
            )
        if not all(isinstance(item, str) and item.strip() for item in unresolved):
            raise ValidationError("model_output", "unresolved_questions must contain text")
        normalized_citation_ids = tuple(item.strip() for item in citation_ids)
        normalized_unresolved = tuple(item.strip() for item in unresolved)
        if len(set(normalized_citation_ids)) != len(normalized_citation_ids):
            raise _retryable_citation_error("citation_ids must be unique")
        return (
            content.strip(),
            normalized_citation_ids,
            normalized_unresolved,
        )

    @staticmethod
    def _prompt(
        question: ResearchQuestion,
        evidence: Sequence[Evidence],
        citations: Sequence[Citation],
    ) -> str:
        citation_by_evidence = {
            evidence_id: citation.citation_id
            for citation in citations
            for evidence_id in citation.evidence_ids
        }
        lines = [
            "Return JSON with keys content, citation_ids, and unresolved_questions.",
            "Answer the question in concise prose, normally 500-900 words.",
            "Use only the supplied evidence. Preserve disagreements and state limitations.",
            "Every factual statement must use an inline citation such as [citation-1].",
            f"Question: {question.text}",
            "Evidence inventory:",
        ]
        for item in evidence:
            lines.append(
                f"- evidence_id={item.evidence_id}; citation_id={citation_by_evidence.get(item.evidence_id, 'none')}; "
                f"status={item.status}; source={item.source_url}; passage={item.passage}"
            )
        return "\n".join(lines)

    @staticmethod
    def _insufficient_report(question: ResearchQuestion) -> ResearchReport:
        content = (
            "Insufficient evidence was available to answer this question. "
            "No claim is presented as established."
        )
        return ResearchReport(
            question=question,
            content=content,
            metadata={"generator": "gemini", "evidence_count": "0", "citation_count": "0"},
            sections=(
                ReportSection("original-question", "Original research question", question.text),
                ReportSection("answer", "Answer", content),
                ReportSection("limitations", "Limitations and unresolved questions", content),
            ),
            unresolved_questions=(question.text,),
        )


__all__ = ["GeminiReportGenerator"]
