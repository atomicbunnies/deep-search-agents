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


_CITATION_REFERENCE = re.compile(r"\[([A-Za-z0-9][A-Za-z0-9_.:-]*)\]")
_REPORT_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "content": {"type": "string"},
        "citation_ids": {"type": "array", "items": {"type": "string"}},
        "unresolved_questions": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["content", "citation_ids", "unresolved_questions"],
}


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
    ) -> None:
        super().__init__()
        if not isinstance(model_name, str) or not model_name.strip():
            raise ConfigurationError("MODEL_NAME must not be empty", field_name="MODEL_NAME")
        self.model_name = model_name.strip()
        self.client = client if client is not None else self._create_client(api_key)

    @staticmethod
    def _create_client(api_key: str | None) -> Any:
        if not api_key:
            raise ConfigurationError(
                "MODEL_API_KEY or GEMINI_API_KEY is required for Gemini",
                field_name="MODEL_API_KEY",
            )
        try:
            from google import genai
        except ImportError as error:
            raise ConfigurationError(
                "Gemini requires the optional 'google-genai' dependency",
                field_name="MODEL_PROVIDER",
            ) from error
        return genai.Client(api_key=api_key)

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

        prompt = self._prompt(question, evidence_values, citation_values)
        payload = self._request(prompt)
        content, citation_ids, unresolved = self._parse_payload(payload)
        citations_by_id = {item.citation_id: item for item in citation_values}
        unknown = set(citation_ids) - set(citations_by_id)
        if unknown:
            raise ValidationError(
                "model_output",
                "model output referenced a citation outside the supplied inventory",
            )
        references = set(_CITATION_REFERENCE.findall(content))
        unknown_references = references - set(citations_by_id)
        if unknown_references or references != set(citation_ids):
            raise ValidationError(
                "model_output",
                "inline citations do not match the supplied citation inventory",
            )
        if not references:
            raise ValidationError(
                "model_output",
                "a report with evidence must contain at least one inline citation",
            )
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

    def _request(self, prompt: str) -> object:
        try:
            interactions = getattr(self.client, "interactions", None)
            if interactions is not None and hasattr(interactions, "create"):
                return interactions.create(
                    model=self.model_name,
                    input=prompt,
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
            raise ValidationError("model_output", "citation_ids must be a sequence")
        if isinstance(unresolved, (str, bytes)) or not isinstance(unresolved, Sequence):
            raise ValidationError("model_output", "unresolved_questions must be a sequence")
        if not all(isinstance(item, str) and item.strip() for item in citation_ids):
            raise ValidationError("model_output", "citation_ids must contain text identifiers")
        if not all(isinstance(item, str) and item.strip() for item in unresolved):
            raise ValidationError("model_output", "unresolved_questions must contain text")
        if len(set(citation_ids)) != len(citation_ids):
            raise ValidationError("model_output", "citation_ids must be unique")
        return content.strip(), tuple(citation_ids), tuple(unresolved)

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
