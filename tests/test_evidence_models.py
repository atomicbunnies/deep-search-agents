import unittest

from deep_search_agents.domain import (
    Claim,
    Evidence,
    EvidenceBundle,
    ResearchRun,
    SearchPlan,
    SourceRecord,
    ValidationError,
)
from deep_search_agents.evidence import EvidenceGapAnalyzer
from deep_search_agents.search.agent import GapAssessment
from deep_search_agents.testing import make_document, make_plan, make_question


class EvidenceModelTests(unittest.TestCase):
    def test_source_claim_and_evidence_preserve_provenance(self) -> None:
        source = SourceRecord(
            "source-1",
            "https://example.com/research",
            title="Research source",
            retrieved_at="2026-12-13T12:00:00Z",
            metadata={"publisher": "Example"},
        )
        evidence = Evidence(
            "evidence-1",
            "The method is iterative.",
            "The method retrieves evidence in multiple rounds.",
            source.url,
            source_location="paragraph-2",
            claim_id="claim-1",
            objective_id="objective-1",
            source_id=source.source_id,
            retrieved_at=source.retrieved_at,
            source_title=source.title,
            status="supporting",
        )
        claim = Claim("claim-1", evidence.claim, "objective-1", (evidence.evidence_id,))
        bundle = EvidenceBundle((source,), (claim,), (evidence,))

        self.assertEqual(EvidenceBundle.from_dict(bundle.to_dict()), bundle)
        self.assertEqual(bundle.evidence[0].source_urls, (source.url,))
        self.assertEqual(bundle.evidence[0].status, "supporting")

    def test_states_and_required_provenance_are_validated(self) -> None:
        with self.assertRaises(ValidationError):
            SourceRecord("source", "not-a-url")
        with self.assertRaises(ValidationError):
            Claim("claim", "text", verification_state="disproven")
        with self.assertRaises(ValidationError):
            Evidence("evidence", "claim", "passage", "https://example.com", status="disproven")
        with self.assertRaises(ValidationError):
            Evidence(
                "evidence",
                "claim",
                "passage",
                "https://example.com",
                ranking_score=2.0,
            )

    def test_gap_analyzer_distinguishes_missing_weak_and_conflicting_evidence(self) -> None:
        question = make_question("How does the method work?")
        subquestions = (
            question,
            question.__class__(
                "What supports the method?",
                "objective-2",
                objective="Find support",
                evidence_targets=("support",),
            ),
            question.__class__(
                "What conflicts with the method?",
                "objective-3",
                objective="Find conflicts",
                evidence_targets=("conflicts",),
            ),
        )
        query = make_plan(question).queries[0]
        plan = SearchPlan(question, subquestions, (query,))
        run = ResearchRun(
            "run-1",
            question,
            plan=plan,
            evidence=(
                Evidence(
                    "weak",
                    "claim",
                    "passage",
                    "https://example.com/weak",
                    objective_id="objective-2",
                    status="supporting",
                    ranking_score=0.2,
                ),
                Evidence(
                    "support",
                    "claim",
                    "passage",
                    "https://example.com/support",
                    objective_id="objective-3",
                    status="supporting",
                    ranking_score=0.9,
                ),
                Evidence(
                    "conflict",
                    "claim",
                    "passage",
                    "https://example.com/conflict",
                    objective_id="objective-3",
                    status="contradicting",
                    ranking_score=0.8,
                ),
            ),
        )

        assessment = EvidenceGapAnalyzer().assess(run)

        self.assertIsInstance(assessment, GapAssessment)
        self.assertEqual(
            {gap.kind for gap in assessment.gaps},
            {"unanswered", "weak", "conflicting"},
        )

    def test_no_plan_returns_explicit_gap_assessment_note(self) -> None:
        run = ResearchRun("run-1", make_question())
        assessment = EvidenceGapAnalyzer().assess(run)
        self.assertEqual(assessment.gaps, ())
        self.assertTrue(assessment.notes)


if __name__ == "__main__":
    unittest.main()
