"""Deterministic citation-backed report generation."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence

from deep_search_agents.domain import (
    Citation,
    Claim,
    Evidence,
    EvidenceBundle,
    ReportSection,
    ResearchQuestion,
    ResearchReport,
    SourceRecord,
    ValidationError,
    VerificationReport,
)
from deep_search_agents.search.collection import canonicalize_url
from deep_search_agents.reporting.validator import CitationValidator


_SECTION_ID = re.compile(r"[^a-z0-9]+")


class CitationBackedReportGenerator:
    """Render transparent reports from explicit evidence and citations.

    This generator deliberately performs deterministic synthesis. It labels
    evidence states and conflicts instead of presenting unsupported or
    semantically unverified text as fact.
    """

    def __init__(self, validator: CitationValidator | None = None) -> None:
        self.validator = validator or CitationValidator()

    def generate(
        self,
        question: ResearchQuestion,
        evidence: Sequence[Evidence],
        citations: Sequence[Citation],
    ) -> ResearchReport:
        return self._generate(question, evidence, citations)

    def generate_from_bundle(
        self,
        question: ResearchQuestion,
        bundle: EvidenceBundle,
        verification: VerificationReport | None = None,
    ) -> ResearchReport:
        if not isinstance(bundle, EvidenceBundle):
            raise ValidationError("bundle", "must be an EvidenceBundle")
        if verification is not None and not isinstance(verification, VerificationReport):
            raise ValidationError("verification", "must be a VerificationReport when provided")
        citations = self._citations_for_bundle(bundle)
        report = self._generate(
            question,
            bundle.evidence,
            citations,
            claims=bundle.claims,
            sources=bundle.sources,
            verification=verification,
        )
        self.validator.validate_bundle(report, bundle)
        return report

    def _generate(
        self,
        question: ResearchQuestion,
        evidence: Sequence[Evidence],
        citations: Sequence[Citation],
        *,
        claims: Sequence[Claim] = (),
        sources: Sequence[SourceRecord] = (),
        verification: VerificationReport | None = None,
    ) -> ResearchReport:
        if not isinstance(question, ResearchQuestion):
            raise ValidationError("question", "must be a ResearchQuestion")
        evidence_values = self._evidence(evidence)
        citation_values = self._citations(citations)
        claim_values = self._claims(claims)
        grouped: dict[str, list[Evidence]] = defaultdict(list)
        for item in evidence_values:
            grouped[item.objective_id or question.question_id].append(item)
        for items in grouped.values():
            items.sort(key=lambda item: (-item.ranking_score, item.evidence_id))

        claim_by_objective: dict[str, list[Claim]] = defaultdict(list)
        for claim in claim_values:
            claim_by_objective[claim.objective_id or question.question_id].append(claim)
        objective_ids = sorted(set(grouped) | set(claim_by_objective) or {question.question_id})
        citation_by_evidence: dict[str, list[str]] = defaultdict(list)
        for citation in citation_values:
            for evidence_id in citation.evidence_ids:
                citation_by_evidence[evidence_id].append(citation.citation_id)
        verification_by_claim = {
            result.claim_id: result
            for result in (verification.results if verification else ())
        }

        sections = [
            ReportSection(
                "original-question",
                "Original research question",
                f"{question.text}",
            )
        ]
        unresolved: list[str] = []
        conflict_objectives: list[str] = []
        for objective_id in objective_ids:
            items = grouped.get(objective_id, [])
            claims_for_objective = claim_by_objective.get(objective_id, [])
            lines: list[str] = []
            evidence_ids: list[str] = []
            section_citations: list[str] = []
            statuses = {item.status for item in items}
            if "supporting" in statuses and "contradicting" in statuses:
                conflict_objectives.append(objective_id)
                lines.append(
                    "Conflict: supporting and contradicting evidence are both present; "
                    "the finding remains unresolved."
                )
            if not items:
                unresolved.append(objective_id)
                lines.append(
                    "No evidence was found for this objective; this is not evidence "
                    "that a claim is disproven."
                )
            for claim in claims_for_objective:
                if not any(item.claim_id == claim.claim_id for item in items):
                    unresolved.append(claim.text)
            for item in items:
                evidence_ids.append(item.evidence_id)
                linked_citations = tuple(citation_by_evidence.get(item.evidence_id, ()))
                section_citations.extend(linked_citations)
                marker = " ".join(f"[{citation_id}]" for citation_id in linked_citations)
                verified = verification_by_claim.get(item.claim_id)
                label = {
                    "supporting": "Supported evidence",
                    "contradicting": "Contradicting evidence",
                    "inconclusive": "Inconclusive evidence",
                    "candidate": "Candidate evidence",
                    "unsupported": "Unsupported claim",
                }[item.status]
                if verified is not None:
                    label = {
                        "supported": "Supported evidence",
                        "contradicted": "Contradicting evidence",
                        "inconclusive": "Conflicting or inconclusive evidence",
                        "unsupported": "Unsupported claim",
                    }[verified.state]
                if item.status != "supporting" or (
                    verified is not None and verified.state != "supported"
                ):
                    unresolved.append(item.claim)
                lines.append(f"- {label}: {item.claim} — {item.passage} {marker}".rstrip())
            if not lines:
                lines.append("No findings were produced for this objective.")
            section_id = self._section_id("objective", objective_id)
            sections.append(
                ReportSection(
                    section_id,
                    f"Findings for {objective_id}",
                    "\n".join(lines),
                    objective_id=objective_id,
                    evidence_ids=tuple(evidence_ids),
                    citation_ids=tuple(dict.fromkeys(section_citations)),
                )
            )

        unresolved = list(dict.fromkeys(unresolved))
        limitations: list[str] = []
        if conflict_objectives:
            limitations.append(
                "Conflicting evidence was retained and surfaced for: "
                + ", ".join(conflict_objectives)
                + "."
            )
        if unresolved:
            limitations.append(
                "The following findings require further evidence or review: "
                + "; ".join(unresolved)
                + "."
            )
        if not limitations:
            limitations.append(
                "No unresolved evidence gaps were identified by the deterministic "
                "reporting pipeline."
            )
        sections.append(
            ReportSection(
                "limitations",
                "Limitations and unresolved questions",
                "\n".join(f"- {item}" for item in limitations),
            )
        )
        content = self._render(sections)
        report = ResearchReport(
            question=question,
            content=content,
            citations=citation_values,
            unresolved_questions=tuple(unresolved),
            metadata={
                "generator": "deterministic-citation-backed",
                "evidence_count": str(len(evidence_values)),
                "citation_count": str(len(citation_values)),
                "verification_supplied": str(verification is not None).lower(),
            },
            sections=tuple(sections),
        )
        self.validator.validate(report, evidence_values, sources)
        return report

    @staticmethod
    def _render(sections: Sequence[ReportSection]) -> str:
        return "# Research report\n\n" + "\n\n".join(
            f"## {section.title}\n{section.content}" for section in sections
        )

    @staticmethod
    def _section_id(prefix: str, value: str) -> str:
        suffix = _SECTION_ID.sub("-", value.casefold()).strip("-") or "question"
        return f"{prefix}-{suffix}"

    @staticmethod
    def _citations_for_bundle(bundle: EvidenceBundle) -> tuple[Citation, ...]:
        citations: list[Citation] = []
        source_by_url = {
            canonicalize_url(source.url): source for source in bundle.sources
        }
        for item in sorted(bundle.evidence, key=lambda value: value.evidence_id):
            for index, url in enumerate(dict.fromkeys(item.source_urls), start=1):
                source = source_by_url.get(canonicalize_url(url))
                citation_id = f"citation-{item.evidence_id}-{index}"
                citations.append(
                    Citation(
                        citation_id,
                        url,
                        title=source.title if source else item.source_title,
                        locator=item.source_location,
                        evidence_ids=(item.evidence_id,),
                        source_id=source.source_id if source else "",
                        claim_id=item.claim_id,
                    )
                )
        return tuple(citations)

    @staticmethod
    def _evidence(evidence: Sequence[Evidence]) -> tuple[Evidence, ...]:
        if isinstance(evidence, (str, bytes)):
            raise ValidationError("evidence", "must be a sequence of Evidence values")
        try:
            values = tuple(evidence)
        except TypeError as error:
            raise ValidationError("evidence", "must be a sequence of Evidence values") from error
        if not all(isinstance(item, Evidence) for item in values):
            raise ValidationError("evidence", "must contain Evidence values")
        return values

    @staticmethod
    def _citations(citations: Sequence[Citation]) -> tuple[Citation, ...]:
        if isinstance(citations, (str, bytes)):
            raise ValidationError("citations", "must be a sequence of Citation values")
        try:
            values = tuple(citations)
        except TypeError as error:
            raise ValidationError("citations", "must be a sequence of Citation values") from error
        if not all(isinstance(item, Citation) for item in values):
            raise ValidationError("citations", "must contain Citation values")
        return values

    @staticmethod
    def _claims(claims: Sequence[Claim]) -> tuple[Claim, ...]:
        if isinstance(claims, (str, bytes)):
            raise ValidationError("claims", "must be a sequence of Claim values")
        try:
            values = tuple(claims)
        except TypeError as error:
            raise ValidationError("claims", "must be a sequence of Claim values") from error
        if not all(isinstance(item, Claim) for item in values):
            raise ValidationError("claims", "must contain Claim values")
        return values


__all__ = ["CitationBackedReportGenerator"]
