import unittest

from deep_search_agents.domain import (
    Planner,
    ResearchDecomposition,
    ResearchQuestion,
    SearchPlan,
    ValidationError,
)
from deep_search_agents.planning import (
    DeterministicSearchPlanner,
    PlanningConfig,
    normalize_query,
)


class SearchPlanningTests(unittest.TestCase):
    def test_simple_plan_is_serializable_and_traceable(self) -> None:
        question = ResearchQuestion("What is retrieval augmented generation?")
        planner = DeterministicSearchPlanner()

        plan = planner.plan(question)

        self.assertIsInstance(planner, Planner)
        self.assertEqual(plan.question, question)
        self.assertTrue(plan.assumptions)
        self.assertTrue(plan.risks)
        self.assertTrue(plan.stopping_conditions)
        self.assertEqual(len(plan.subquestions), 1)
        self.assertGreaterEqual(len(plan.queries), 1)
        self.assertEqual(
            {query.objective_id for query in plan.queries},
            {item.question_id for item in plan.subquestions},
        )
        self.assertEqual(SearchPlan.from_dict(plan.to_dict()), plan)

    def test_multi_part_plan_covers_each_objective(self) -> None:
        plan = DeterministicSearchPlanner().plan(
            "What are the benefits and risks of autonomous search agents?"
        )

        objective_ids = {item.question_id for item in plan.subquestions}
        queries_by_objective = {query.objective_id for query in plan.queries}
        self.assertEqual(queries_by_objective, objective_ids)
        self.assertEqual(len({normalize_query(query.query) for query in plan.queries}), len(plan.queries))
        self.assertTrue(all(query.purpose for query in plan.queries))

    def test_normalization_removes_equivalent_query_forms(self) -> None:
        self.assertEqual(normalize_query("  What is AI?!  "), "what is ai")
        self.assertEqual(normalize_query("WHAT   IS AI"), "what is ai")
        with self.assertRaises(ValidationError):
            normalize_query("   ")
        with self.assertRaises(ValidationError):
            normalize_query(None)  # type: ignore[arg-type]

    def test_ambiguous_plan_records_risk_without_claiming_resolution(self) -> None:
        plan = DeterministicSearchPlanner().plan("What about it?")

        self.assertEqual(len(plan.subquestions), 1)
        self.assertTrue(any("ambiguous" in risk for risk in plan.risks))
        self.assertEqual(plan.subquestions[0].objective, "Clarify the scope before researching the question.")

    def test_limits_bound_query_count_and_length(self) -> None:
        config = PlanningConfig(max_subquestions=2, max_queries=2, max_query_length=24)
        plan = DeterministicSearchPlanner(config).plan(
            "What are the benefits and risks of autonomous search agents?"
        )

        self.assertLessEqual(len(plan.queries), 2)
        self.assertTrue(all(0 < len(query.query) <= 24 for query in plan.queries))
        self.assertEqual(len(plan.queries), len(plan.subquestions))

    def test_invalid_input_and_configuration_fail_predictably(self) -> None:
        with self.assertRaises(ValidationError):
            DeterministicSearchPlanner().plan("")
        with self.assertRaises(ValidationError):
            PlanningConfig(max_subquestions=3, max_queries=2)
        with self.assertRaises(ValidationError):
            PlanningConfig(max_query_length=0)

    def test_search_plan_rejects_untraceable_or_overlong_queries(self) -> None:
        question = ResearchQuestion("A question", question_id="q-1")
        subquestion = ResearchQuestion(
            "A sub-question",
            question_id="q-1-sub-1",
            objective="Find facts",
            evidence_targets=("facts",),
        )
        from deep_search_agents.domain import SearchQuery

        with self.assertRaises(ValidationError):
            SearchPlan(
                question,
                (subquestion,),
                (SearchQuery("query", "purpose", question_id="other"),),
                max_query_length=10,
            )
        with self.assertRaises(ValidationError):
            SearchPlan(
                question,
                (subquestion,),
                (SearchQuery("a very long query", "purpose", question_id="q-1-sub-1"),),
                max_query_length=5,
            )

    def test_duplicate_objectives_fail_instead_of_losing_traceability(self) -> None:
        first = ResearchQuestion(
            "What is the same topic?",
            question_id="q-1-sub-1",
            objective="Find facts",
            evidence_targets=("facts",),
        )
        second = ResearchQuestion(
            "What is the same topic?",
            question_id="q-1-sub-2",
            objective="Find facts",
            evidence_targets=("facts",),
        )

        class DuplicateDecomposer:
            def decompose(self, question: ResearchQuestion) -> ResearchDecomposition:
                return ResearchDecomposition(question, (first, second))

        with self.assertRaises(ValidationError):
            DeterministicSearchPlanner(
                PlanningConfig(max_subquestions=2, max_queries=2),
                decomposer=DuplicateDecomposer(),  # type: ignore[arg-type]
            ).plan(ResearchQuestion("Original question"))


if __name__ == "__main__":
    unittest.main()
