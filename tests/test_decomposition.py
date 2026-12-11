import unittest

from deep_search_agents.domain import (
    QuestionDecomposer,
    ResearchDecomposition,
    ResearchQuestion,
    ValidationError,
)
from deep_search_agents.planning import DecompositionConfig, DeterministicQuestionDecomposer


class DecompositionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.decomposer = DeterministicQuestionDecomposer()

    def test_simple_question_remains_one_bounded_objective(self) -> None:
        question = ResearchQuestion("What is retrieval augmented generation?")

        result = self.decomposer.decompose(question)

        self.assertEqual(result.question, question)
        self.assertFalse(result.ambiguous)
        self.assertEqual(len(result.subquestions), 1)
        self.assertTrue(result.subquestions[0].objective)
        self.assertTrue(result.subquestions[0].evidence_targets)
        self.assertIsInstance(self.decomposer, QuestionDecomposer)

    def test_explicit_multi_part_question_gets_traceable_subquestions(self) -> None:
        question = ResearchQuestion(
            "What are the benefits and risks of autonomous search agents?",
            question_id="q-7",
        )

        result = self.decomposer.decompose(question)

        self.assertEqual(
            [item.text for item in result.subquestions],
            [
                "What are the benefits of autonomous search agents",
                "What are the risks of autonomous search agents",
            ],
        )
        self.assertEqual(
            [item.question_id for item in result.subquestions],
            ["q-7-sub-1", "q-7-sub-2"],
        )
        self.assertTrue(all(item.objective and item.evidence_targets for item in result.subquestions))

    def test_ambiguous_question_returns_warning_and_bounded_fallback(self) -> None:
        result = self.decomposer.decompose("What about it?")

        self.assertTrue(result.ambiguous)
        self.assertTrue(result.notes)
        self.assertEqual(len(result.subquestions), 1)
        self.assertEqual(result.subquestions[0].objective, "Clarify the scope before researching the question.")

    def test_empty_and_wrong_input_are_clear_validation_errors(self) -> None:
        with self.assertRaises(ValidationError) as empty:
            self.decomposer.decompose_text("")
        self.assertEqual(empty.exception.as_dict()["details"]["field"], "text")

        with self.assertRaises(ValidationError) as wrong_type:
            self.decomposer.decompose(42)  # type: ignore[arg-type]
        self.assertEqual(wrong_type.exception.as_dict()["details"]["field"], "question")

    def test_maximum_subquestion_limit_is_enforced_deterministically(self) -> None:
        decomposer = DeterministicQuestionDecomposer(DecompositionConfig(max_subquestions=2))
        result = decomposer.decompose("What is A? What is B? What is C?")

        self.assertEqual(len(result.subquestions), 2)
        self.assertIn("max_subquestions", " ".join(result.notes))
        self.assertEqual(result.max_subquestions, 2)

    def test_decomposition_round_trips(self) -> None:
        result = self.decomposer.decompose("Why do research agents use citations?")

        restored = ResearchDecomposition.from_dict(result.to_dict())

        self.assertEqual(restored, result)
        self.assertEqual(restored.to_json(), result.to_json())

    def test_decomposition_model_rejects_unstructured_subquestions(self) -> None:
        question = ResearchQuestion("A valid research question")
        with self.assertRaises(ValidationError):
            ResearchDecomposition(question, (question,))


if __name__ == "__main__":
    unittest.main()
