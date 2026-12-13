import unittest

from deep_search_agents.domain import Document, ResearchQuestion, ValidationError
from deep_search_agents.evidence import DeterministicEvidenceAnalyzer


class EvidenceAnalyzerTests(unittest.TestCase):
    def test_extracts_objective_linked_ranked_provenance(self) -> None:
        question = ResearchQuestion("How do search agents gather evidence?")
        documents = (
            Document(
                "https://example.com/source",
                "Search agents gather evidence from multiple sources. They preserve provenance.",
                title="Evidence source",
                metadata={"retrieved_at": "2026-12-13T12:00:00Z"},
            ),
        )

        bundle = DeterministicEvidenceAnalyzer().analyze_bundle(question, documents)

        self.assertEqual(len(bundle.evidence), 2)
        self.assertTrue(all(item.objective_id == question.question_id for item in bundle.evidence))
        self.assertTrue(all(item.source_location.startswith("sentence-") for item in bundle.evidence))
        self.assertTrue(all(item.ranking_explanation and item.ranking_signals for item in bundle.evidence))
        self.assertEqual(bundle.evidence[0].ranking_score >= bundle.evidence[1].ranking_score, True)

    def test_exact_duplicates_collapse_and_retain_all_source_urls(self) -> None:
        question = ResearchQuestion("What is a deterministic search agent?")
        text = "A deterministic search agent records reproducible actions."
        documents = (
            Document("https://example.com/a", text, title="A"),
            Document("https://example.org/b", text, title="B"),
        )

        evidence = DeterministicEvidenceAnalyzer().analyze(question, documents)

        self.assertEqual(len(evidence), 1)
        self.assertEqual(
            evidence[0].source_urls,
            ("https://example.com/a", "https://example.org/b"),
        )
        self.assertEqual(evidence[0].duplicate_group_id.startswith("duplicate-"), True)

    def test_near_duplicates_cluster_deterministically(self) -> None:
        question = ResearchQuestion("What does the system preserve?")
        documents = (
            Document("https://example.com/a", "The system preserves source provenance and query links."),
            Document("https://example.org/b", "The system preserves source provenance and query links reliably."),
        )

        evidence = DeterministicEvidenceAnalyzer().analyze(question, documents)

        self.assertEqual(len(evidence), 1)
        self.assertEqual(len(evidence[0].source_urls), 2)

    def test_empty_documents_and_invalid_inputs_are_predictable(self) -> None:
        question = ResearchQuestion("What is evidence?")
        analyzer = DeterministicEvidenceAnalyzer()
        self.assertEqual(analyzer.analyze(question, ()), ())
        with self.assertRaises(ValidationError):
            analyzer.analyze(question, "not-documents")  # type: ignore[arg-type]
        with self.assertRaises(ValidationError):
            analyzer.analyze_bundle("not-a-question", ())  # type: ignore[arg-type]

    def test_identical_inputs_have_identical_serialized_output(self) -> None:
        question = ResearchQuestion("What is evidence?")
        documents = (Document("https://example.com/a", "Evidence is a supported passage."),)
        analyzer = DeterministicEvidenceAnalyzer()

        first = analyzer.analyze_bundle(question, documents)
        second = analyzer.analyze_bundle(question, documents)

        self.assertEqual(first.to_json(), second.to_json())


if __name__ == "__main__":
    unittest.main()
