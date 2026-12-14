import unittest

from deep_search_agents.domain import (
    Claim,
    Citation,
    Evidence,
    EvidenceBundle,
    ResearchQuestion,
    ReportGenerator,
    SourceRecord,
    ValidationError,
)
from deep_search_agents.evidence import DeterministicClaimVerifier
from deep_search_agents.reporting import CitationBackedReportGenerator, CitationValidator


def make_bundle(*, conflicting: bool = False, multiple_sources: bool = False) -> EvidenceBundle:
    question = ResearchQuestion("Which method works?", "question-1")
    sources = [SourceRecord("source-1", "https://example.com/a", "Source A")]
    urls = ("https://example.com/a",)
    evidence_items = [
        Evidence(
            "evidence-1",
            "The method works.",
            "The method works in the controlled fixture.",
            urls[0],
            source_location="paragraph-1",
            status="supporting",
            claim_id="claim-1",
            objective_id=question.question_id,
            source_id="source-1",
            source_urls=urls,
        )
    ]
    if multiple_sources:
        sources.append(SourceRecord("source-2", "https://example.com/b", "Source B"))
        evidence_items[0] = Evidence(
            "evidence-1",
            "The method works.",
            "The method works in the controlled fixture.",
            urls[0],
            source_location="paragraph-1",
            status="supporting",
            claim_id="claim-1",
            objective_id=question.question_id,
            source_id="source-1",
            source_urls=(urls[0], "https://example.com/b"),
        )
    if conflicting:
        evidence_items.append(
            Evidence(
                "evidence-2",
                "The method works.",
                "The method does not work in a conflicting fixture.",
                "https://example.com/b",
                source_location="paragraph-2",
                status="contradicting",
                claim_id="claim-1",
                objective_id=question.question_id,
                source_id="source-2",
                source_urls=("https://example.com/b",),
            )
        )
        if len(sources) == 1:
            sources.append(SourceRecord("source-2", "https://example.com/b", "Source B"))
    claim = Claim(
        "claim-1",
        "The method works.",
        question.question_id,
        tuple(item.evidence_id for item in evidence_items),
        "inconclusive" if conflicting else "supported",
    )
    return EvidenceBundle(tuple(sources), (claim,), tuple(evidence_items))


class ReportGenerationTests(unittest.TestCase):
    def test_generator_implements_report_contract(self) -> None:
        bundle = make_bundle()
        citation = Citation(
            "citation-1",
            "https://example.com/a",
            "Source A",
            "paragraph-1",
            evidence_ids=("evidence-1",),
        )
        generator = CitationBackedReportGenerator()
        self.assertIsInstance(generator, ReportGenerator)
        report = generator.generate(
            ResearchQuestion("Which method works?", "question-1"),
            bundle.evidence,
            (citation,),
        )
        self.assertEqual(report.citations, (citation,))

    def test_report_contains_question_findings_citations_and_metadata(self) -> None:
        bundle = make_bundle()
        report = CitationBackedReportGenerator().generate_from_bundle(
            ResearchQuestion("Which method works?", "question-1"), bundle
        )

        self.assertIn("Which method works?", report.content)
        self.assertIn("The method works", report.content)
        self.assertIn("citation-evidence-1-1", report.content)
        self.assertEqual(report.metadata["evidence_count"], "1")
        self.assertEqual(report.metadata["citation_count"], "1")
        self.assertEqual(type(report).from_dict(report.to_dict()).to_json(), report.to_json())

    def test_conflicting_evidence_is_visible_and_unresolved(self) -> None:
        bundle = make_bundle(conflicting=True)
        verification = DeterministicClaimVerifier().verify_bundle(bundle)
        report = CitationBackedReportGenerator().generate_from_bundle(
            ResearchQuestion("Which method works?", "question-1"), bundle, verification
        )

        self.assertIn("Conflict:", report.content)
        self.assertIn("Conflicting or inconclusive evidence", report.content)
        self.assertIn("The method works.", report.unresolved_questions)
        self.assertEqual(len(report.citations), 2)

    def test_multiple_sources_for_one_claim_are_cited(self) -> None:
        bundle = make_bundle(multiple_sources=True)
        report = CitationBackedReportGenerator().generate_from_bundle(
            ResearchQuestion("Which method works?", "question-1"), bundle
        )

        self.assertEqual(
            [citation.source_url for citation in report.citations],
            ["https://example.com/a", "https://example.com/b"],
        )
        self.assertIn("citation-evidence-1-2", report.content)

    def test_empty_evidence_produces_a_useful_limitation_report(self) -> None:
        question = ResearchQuestion("What is unknown?", "question-1")
        report = CitationBackedReportGenerator().generate_from_bundle(
            question, EvidenceBundle()
        )

        self.assertIn("No evidence was found", report.content)
        self.assertIn("not evidence that a claim is disproven", report.content)
        self.assertEqual(report.citations, ())

    def test_missing_citation_link_fails_actionably(self) -> None:
        bundle = make_bundle()
        generator = CitationBackedReportGenerator()
        with self.assertRaises(ValidationError) as context:
            generator.generate(
                ResearchQuestion("Which method works?", "question-1"),
                bundle.evidence,
                (),
            )
        self.assertIn(context.exception.details["field"], {"sections", "citations"})


class CitationValidationTests(unittest.TestCase):
    def test_unknown_evidence_and_duplicate_bibliography_fail(self) -> None:
        bundle = make_bundle()
        generator = CitationBackedReportGenerator()
        report = generator.generate_from_bundle(
            ResearchQuestion("Which method works?", "question-1"), bundle
        )
        citation = report.citations[0]
        invalid = type(report)(
            question=report.question,
            content=report.content,
            citations=(
                citation,
                type(citation)(
                    "citation-duplicate",
                    citation.source_url,
                    citation.title,
                    citation.locator,
                    citation.evidence_ids,
                    citation.source_id,
                    citation.claim_id,
                ),
            ),
            metadata=report.metadata,
            sections=tuple(
                type(section)(
                    section.section_id,
                    section.title,
                    section.content,
                    section.objective_id,
                    section.evidence_ids,
                    section.citation_ids + ("citation-duplicate",),
                )
                for section in report.sections
            ),
        )
        with self.assertRaises(ValidationError) as context:
            CitationValidator().validate_bundle(invalid, bundle)
        self.assertIn("duplicate bibliography", str(context.exception))

    def test_invalid_source_link_fails(self) -> None:
        bundle = make_bundle()
        report = CitationBackedReportGenerator().generate_from_bundle(
            ResearchQuestion("Which method works?", "question-1"), bundle
        )
        citation = report.citations[0]
        invalid_citation = type(citation)(
            citation.citation_id,
            "https://other.example",
            citation.title,
            citation.locator,
            citation.evidence_ids,
            citation.source_id,
            citation.claim_id,
        )
        invalid = type(report)(
            report.question,
            report.content,
            (invalid_citation,),
            report.unresolved_questions,
            report.metadata,
            report.sections,
        )
        with self.assertRaises(ValidationError) as context:
            CitationValidator().validate_bundle(invalid, bundle)
        self.assertIn("source does not match", str(context.exception))


if __name__ == "__main__":
    unittest.main()
