import unittest

from deep_search_agents.domain import ResearchRun, SearchPlan, SearchQuery, SearchResult, ValidationError
from deep_search_agents.search.agent import ResearchRunCoordinator, RunLimits
from deep_search_agents.testing import FakePageFetcher, FakeSearchProvider, make_document, make_question


def make_two_query_plan() -> SearchPlan:
    question = make_question("How do search agents gather evidence?")
    return SearchPlan(
        question,
        (question,),
        (
            SearchQuery("search agents evidence", "find evidence", "q-1", question.question_id),
            SearchQuery("search agents sources", "find sources", "q-2", question.question_id),
        ),
    )


class AgentTests(unittest.TestCase):
    def test_successful_run_records_search_and_fetch_actions(self) -> None:
        plan = make_two_query_plan()
        result = SearchResult("https://example.com/source", "Source", query_id="q-1", rank=1)
        provider = FakeSearchProvider(
            {"search agents evidence": (result,), "search agents sources": ()}
        )
        fetcher = FakePageFetcher({result.url: make_document(result.url, "Evidence text")})

        run = ResearchRunCoordinator(provider, fetcher).execute(plan, run_id="run-success")

        self.assertEqual(run.status, "completed")
        self.assertEqual(run.run_id, "run-success")
        self.assertEqual(len(run.results), 1)
        self.assertEqual(len(run.documents), 1)
        self.assertEqual([action.status for action in run.actions], ["completed", "completed", "completed"])
        self.assertEqual(ResearchRun.from_dict(run.to_dict()), run)

    def test_failed_query_preserves_successful_results_and_records_status(self) -> None:
        plan = make_two_query_plan()
        successful = SearchResult("https://example.com/source", "Source", query_id="q-1", rank=1)
        provider = FakeSearchProvider(
            {"search agents evidence": (successful,)},
            failing_queries=("search agents sources",),
        )
        fetcher = FakePageFetcher({successful.url: make_document(successful.url)})

        run = ResearchRunCoordinator(provider, fetcher).execute(plan)

        self.assertEqual(run.status, "completed")
        self.assertEqual(len(run.results), 1)
        self.assertEqual(len(run.errors), 1)
        self.assertEqual(run.errors[0]["details"]["action_id"], "round-1-search-q-2")
        self.assertEqual([action.status for action in run.actions], ["completed", "failed", "completed"])

    def test_failed_page_preserves_result_and_is_inspectable(self) -> None:
        plan = make_two_query_plan()
        result = SearchResult("https://example.com/missing", "Missing", query_id="q-1", rank=1)
        provider = FakeSearchProvider({"search agents evidence": (result,)})
        fetcher = FakePageFetcher(failing_urls=(result.url,))

        run = ResearchRunCoordinator(provider, fetcher).execute(plan)

        self.assertEqual(run.status, "completed")
        self.assertEqual(len(run.results), 1)
        self.assertEqual(run.documents, ())
        self.assertEqual(run.actions[-1].status, "failed")
        self.assertEqual(run.errors[-1]["code"], "provider_error")

    def test_query_and_page_limits_skip_remaining_actions(self) -> None:
        plan = make_two_query_plan()
        first = SearchResult("https://example.com/one", "One", query_id="q-1", rank=1)
        second = SearchResult("https://example.com/two", "Two", query_id="q-1", rank=2)
        provider = FakeSearchProvider({"search agents evidence": (first, second)})
        fetcher = FakePageFetcher({first.url: make_document(first.url), second.url: make_document(second.url)})
        limits = RunLimits(max_queries=1, max_pages=1)

        run = ResearchRunCoordinator(provider, fetcher, limits=limits).execute(plan)

        self.assertEqual(provider.queries, ["search agents evidence"])
        self.assertEqual(run.actions[1].status, "skipped")
        self.assertEqual(run.actions[2].status, "completed")
        self.assertEqual(run.actions[3].status, "skipped")
        self.assertEqual(len(run.documents), 1)

    def test_round_limit_and_runtime_limit_stop_safely(self) -> None:
        plan = make_two_query_plan()
        provider = FakeSearchProvider()
        fetcher = FakePageFetcher()
        coordinator = ResearchRunCoordinator(
            provider,
            fetcher,
            limits=RunLimits(max_rounds=1),
        )

        round_limited = coordinator.execute_round(plan, round_number=2)

        self.assertEqual(round_limited.status, "failed")
        self.assertEqual(round_limited.actions[0].status, "skipped")
        self.assertEqual(provider.queries, [])

        clock_calls = 0

        def expired_clock() -> float:
            nonlocal clock_calls
            clock_calls += 1
            return 0.0 if clock_calls == 1 else 61.0

        runtime_limited = ResearchRunCoordinator(
            provider,
            fetcher,
            clock=expired_clock,
        ).execute(plan)

        self.assertEqual(runtime_limited.status, "failed")
        self.assertTrue(all(action.status == "skipped" for action in runtime_limited.actions))

    def test_invalid_provider_result_becomes_structured_failure(self) -> None:
        plan = make_two_query_plan()

        class InvalidProvider:
            def search(self, query: SearchQuery) -> tuple[object, ...]:
                return (object(),)

        run = ResearchRunCoordinator(InvalidProvider(), FakePageFetcher()).execute(plan)  # type: ignore[arg-type]

        self.assertEqual(run.status, "failed")
        self.assertEqual(run.errors[0]["code"], "provider_error")
        self.assertEqual(run.actions[0].status, "failed")

    def test_limits_validate_positive_values(self) -> None:
        with self.assertRaises(ValidationError):
            RunLimits(max_pages=0)
        with self.assertRaises(ValidationError):
            RunLimits(max_runtime_seconds=0)


if __name__ == "__main__":
    unittest.main()
