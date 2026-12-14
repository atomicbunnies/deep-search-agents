"""Validation for report citations and evidence/source provenance."""

from __future__ import annotations

from collections.abc import Sequence

from deep_search_agents.domain import (
    Citation,
    Evidence,
    EvidenceBundle,
    ResearchReport,
    SourceRecord,
    ValidationError,
)
from deep_search_agents.search.collection import canonicalize_url


class CitationValidator:
    """Validate report citations without making network requests."""

    def validate(
        self,
        report: ResearchReport,
        evidence: Sequence[Evidence] = (),
        sources: Sequence[SourceRecord] = (),
    ) -> None:
        if not isinstance(report, ResearchReport):
            raise ValidationError("report", "must be a ResearchReport")
        evidence_values = self._evidence(evidence)
        source_values = self._sources(sources)
        evidence_by_id = {item.evidence_id: item for item in evidence_values}
        source_by_id = {item.source_id: item for item in source_values}
        if len(evidence_by_id) != len(evidence_values):
            raise ValidationError("evidence", "evidence identifiers must be unique")
        if len(source_by_id) != len(source_values):
            raise ValidationError("sources", "source identifiers must be unique")

        citations_by_id: dict[str, Citation] = {}
        bibliography_keys: set[tuple[str, str, str, str]] = set()
        for citation in report.citations:
            if citation.citation_id in citations_by_id:
                raise ValidationError(
                    "citations",
                    f"duplicate citation identifier: {citation.citation_id}",
                )
            citations_by_id[citation.citation_id] = citation
            key = (
                canonicalize_url(citation.source_url),
                citation.title.casefold(),
                citation.locator.casefold(),
                citation.source_id,
            )
            if key in bibliography_keys:
                raise ValidationError(
                    "citations",
                    f"duplicate bibliography entry: {citation.citation_id}",
                )
            bibliography_keys.add(key)
            if not citation.evidence_ids:
                raise ValidationError(
                    "citations",
                    f"citation {citation.citation_id} must link to evidence",
                )
            for evidence_id in citation.evidence_ids:
                linked = evidence_by_id.get(evidence_id)
                if linked is None:
                    raise ValidationError(
                        "citations",
                        f"citation {citation.citation_id} references unknown evidence {evidence_id}",
                    )
                linked_urls = {canonicalize_url(linked.source_url)} | {
                    canonicalize_url(url) for url in linked.source_urls
                }
                if canonicalize_url(citation.source_url) not in linked_urls:
                    raise ValidationError(
                        "citations",
                        f"citation {citation.citation_id} source does not match evidence {evidence_id}",
                    )
            if citation.source_id:
                source = source_by_id.get(citation.source_id)
                if source is None:
                    if source_values:
                        raise ValidationError(
                            "citations",
                            f"citation {citation.citation_id} references unknown source {citation.source_id}",
                        )
                    source_matches_evidence = any(
                        linked.source_id == citation.source_id
                        and canonicalize_url(citation.source_url)
                        in {canonicalize_url(linked.source_url)}
                        | {canonicalize_url(url) for url in linked.source_urls}
                        for linked in evidence_values
                        if linked.evidence_id in citation.evidence_ids
                    )
                    if not source_matches_evidence:
                        raise ValidationError(
                            "citations",
                            f"citation {citation.citation_id} references unknown source {citation.source_id}",
                        )
                elif canonicalize_url(source.url) != canonicalize_url(citation.source_url):
                    raise ValidationError(
                        "citations",
                        f"citation {citation.citation_id} URL does not match source {citation.source_id}",
                    )
            elif source_values and not any(
                canonicalize_url(source.url) == canonicalize_url(citation.source_url)
                for source in source_values
            ):
                raise ValidationError(
                    "citations",
                    f"citation {citation.citation_id} does not resolve to a source record",
                )

        referenced_citations: set[str] = set()
        for section in report.sections:
            for evidence_id in section.evidence_ids:
                if evidence_id not in evidence_by_id:
                    raise ValidationError(
                        "sections",
                        f"section {section.section_id} references unknown evidence {evidence_id}",
                    )
            for citation_id in section.citation_ids:
                if citation_id not in citations_by_id:
                    raise ValidationError(
                        "sections",
                        f"section {section.section_id} references unknown citation {citation_id}",
                    )
                referenced_citations.add(citation_id)
            if section.evidence_ids and not section.citation_ids:
                raise ValidationError(
                    "sections",
                    f"section {section.section_id} contains evidence without citations",
                )
        unused = set(citations_by_id) - referenced_citations
        if unused:
            raise ValidationError(
                "citations",
                "bibliography entries are not referenced by report sections",
            )

    def validate_bundle(self, report: ResearchReport, bundle: EvidenceBundle) -> None:
        if not isinstance(bundle, EvidenceBundle):
            raise ValidationError("bundle", "must be an EvidenceBundle")
        self.validate(report, bundle.evidence, bundle.sources)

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
    def _sources(sources: Sequence[SourceRecord]) -> tuple[SourceRecord, ...]:
        if isinstance(sources, (str, bytes)):
            raise ValidationError("sources", "must be a sequence of SourceRecord values")
        try:
            values = tuple(sources)
        except TypeError as error:
            raise ValidationError("sources", "must be a sequence of SourceRecord values") from error
        if not all(isinstance(item, SourceRecord) for item in values):
            raise ValidationError("sources", "must contain SourceRecord values")
        return values


__all__ = ["CitationValidator"]
