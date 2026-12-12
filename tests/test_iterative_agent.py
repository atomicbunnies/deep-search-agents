import unittest

from deep_search_agents.domain import ProviderError, ResearchRun, SearchPlan, SearchQuery, SearchResult
from deep_search_agents.search.agent import (
    GapAssessment,
    IterativeSearchAgent,
    NoOpGapAnalyzer,
    ResearchGap,
    ResearchRunCoordinator,
    RunLimits,
)
from deep_search_agents.testing import FakePageFetcher, make_document, make_question


def make_plan(query_text: str = "search agents evidence") -> SearchPlan:
    question = make_question("How do search agents gather evidence?")
    return SearchPlan(
        question,
        (question,),
        (SearchQuery(query_text, "initial research", "query-1", question.question_id),),
    )


class SequenceProvider:
    def __init__(self, first: tuple[SearchResult, ...], follow_up: tuple[SearchResult, ...] = ()) -> None:
        self.first = first
        self.follow_up = follow_up
        self.queries: list[str] = []
        self.purposes: list[str] = []

    def search(self, query: SearchQuery) -> tuple[SearchResult, ...]:
        self.queries.append(query.query)
        self.purposes.append(query.purpose)
        return self.first if len(self.queries) == 1 else self.follow_up


class SequenceGapAnalyzer:
    def __init__(self, assessments: tuple[GapAssessment, ...]) -> None:
        self.assessments = iter(assessments)
        self.runs: list[ResearchRun] = []

    def assess(self, run: ResearchRun) -> GapAssessment:
        self.runs.append(run)
        return next(self.assessments)


class IterativeAgentTests(unittest.TestCase):
    def test_noop_analyzer_stops_early_with_explicit_trace(self) -> None:
        result = SearchResult("https://example.com/source", "Source", query_id="query-1", rank=1)
        provider = SequenceProvider((result,))
        fetcher = FakePageFetcher({result.url: make_document(result.url)})

        run = IterativeSearchAgent(
            ResearchRunCoordinator(provider, fetcher, limits=RunLimits(max_rounds=3)),
            gap_analyzer=NoOpGapAnalyzer(),
        ).execute(make_plan())

        self.assertEqual(len(provider.queries), 1)
        self.assertEqual(len(run.trace), 1)
        self.assertEqual(run.trace[0].decision, "stop")
        self.assertIn("No unanswered", run.trace[0].reason)

    def test_gap_kinds_generate_traceable_follow_up_and_continue(self) -> None:
        first = SearchResult("https://example.com/first", "First", query_id="query-1", rank=1)
        second = SearchResult("https://example.com/second", "Second", query_id="follow-up-r2-1", rank=1)
        provider = SequenceProvider((first,), (second,))
        fetcher = FakePageFetcher(
            {first.url: make_document(first.url), second.url: make_document(second.url)}
        )
        analyzer = SequenceGapAnalyzer(
            (
                GapAssessment(
                    (
                        ResearchGap("gap-unanswered", "question-1", "unanswered", "missing definition"),
                        ResearchGap("gap-weak", "question-1", "weak", "needs stronger source"),
                        ResearchGap("gap-conflict", "question-1", "conflicting", "sources disagree"),
                    )
                ),
                GapAssessment(),
            )
        )

        run = IterativeSearchAgent(
            ResearchRunCoordinator(provider, fetcher, limits=RunLimits(max_rounds=3)),
            gap_analyzer=analyzer,
        ).execute(make_plan())

        self.assertEqual(len(provider.queries), 4)
        self.assertEqual([event.decision for event in run.trace], ["continue", "stop"])
        self.assertEqual(set(run.trace[0].gap_ids), {"gap-unanswered", "gap-weak", "gap-conflict"})
        self.assertEqual(len(run.trace[0].query_ids), 3)
        self.assertTrue(all("gap-" in purpose for purpose in provider.purposes[1:]))
        self.assertEqual(ResearchRun.from_dict(run.to_dict()), run)

    def test_max_round_stop_is_recorded_without_analyzer_claims(self) -> None:
        result = SearchResult("https://example.com/source", "Source", query_id="query-1", rank=1)
        provider = SequenceProvider((result,))
        fetcher = FakePageFetcher({result.url: make_document(result.url)})
        analyzer = SequenceGapAnalyzer(
            (GapAssessment((ResearchGap("gap-1", "question-1", "weak", "insufficient support"),)),)
        )

        run = IterativeSearchAgent(
            ResearchRunCoordinator(provider, fetcher, limits=RunLimits(max_rounds=1)),
            gap_analyzer=analyzer,
        ).execute(make_plan())

        self.assertEqual(len(provider.queries), 1)
        self.assertEqual(run.trace[-1].decision, "stop")
        self.assertIn("Maximum round", run.trace[-1].reason)

    def test_duplicate_query_and_source_are_not_repeated(self) -> None:
        result = SearchResult("https://example.com/source", "Source", query_id="query-1", rank=1)
        plan = make_plan("how do search agents gather evidence gap unanswered")
        provider = SequenceProvider((result,), (result,))
        fetcher = FakePageFetcher({result.url: make_document(result.url)})
        analyzer = SequenceGapAnalyzer(
            (
                GapAssessment((ResearchGap("gap-1", "question-1", "unanswered", "gap"),)),
            )
        )

        run = IterativeSearchAgent(
            ResearchRunCoordinator(provider, fetcher, limits=RunLimits(max_rounds=2)),
            gap_analyzer=analyzer,
        ).execute(plan)

        self.assertEqual(len(provider.queries), 1)
        self.assertEqual(len(fetcher.urls), 1)
        self.assertIn("deduplication", run.trace[-1].reason)

    def test_duplicate_source_is_not_fetched_again_for_new_query(self) -> None:
        result = SearchResult("https://example.com/source", "Source", query_id="query-1", rank=1)
        provider = SequenceProvider((result,), (result,))
        fetcher = FakePageFetcher({result.url: make_document(result.url)})
        analyzer = SequenceGapAnalyzer(
            (
                GapAssessment((ResearchGap("gap-1", "question-1", "weak", "new source needed"),)),
                GapAssessment(),
            )
        )

        run = IterativeSearchAgent(
            ResearchRunCoordinator(provider, fetcher, limits=RunLimits(max_rounds=2)),
            gap_analyzer=analyzer,
        ).execute(make_plan())

        self.assertEqual(len(provider.queries), 2)
        self.assertEqual(len(fetcher.urls), 1)
        self.assertEqual(run.actions[-1].status, "skipped")
        self.assertIn("already processed", run.actions[-1].message)

    def test_partial_follow_up_failure_preserves_first_round(self) -> None:
        first = SearchResult("https://example.com/first", "First", query_id="query-1", rank=1)
        provider = SequenceProvider((first,))

        class FailingFollowUpProvider(SequenceProvider):
            def search(self, query: SearchQuery) -> tuple[SearchResult, ...]:
                self.queries.append(query.query)
                if len(self.queries) > 1:
                    raise ProviderError("follow-up", "configured follow-up failure")
                return self.first

        provider = FailingFollowUpProvider((first,))
        fetcher = FakePageFetcher({first.url: make_document(first.url)})
        analyzer = SequenceGapAnalyzer(
            (
                GapAssessment((ResearchGap("gap-1", "question-1", "conflicting", "sources disagree"),)),
                GapAssessment(),
            )
        )

        run = IterativeSearchAgent(
            ResearchRunCoordinator(provider, fetcher, limits=RunLimits(max_rounds=2)),
            gap_analyzer=analyzer,
        ).execute(make_plan())

        self.assertEqual(run.status, "completed")
        self.assertEqual(len(run.documents), 1)
        self.assertTrue(run.errors)
        self.assertEqual(run.actions[-1].status, "failed")

    def test_invalid_gap_reference_stops_with_structured_error(self) -> None:
        result = SearchResult("https://example.com/source", "Source", query_id="query-1", rank=1)
        analyzer = SequenceGapAnalyzer(
            (GapAssessment((ResearchGap("gap-invalid", "missing", "weak", "bad reference"),)),)
        )
        run = IterativeSearchAgent(
            ResearchRunCoordinator(
                SequenceProvider((result,)),
                FakePageFetcher({result.url: make_document(result.url)}),
                limits=RunLimits(max_rounds=2),
            ),
            gap_analyzer=analyzer,
        ).execute(make_plan())

        self.assertEqual(run.trace[-1].decision, "stop")
        self.assertEqual(run.errors[-1]["code"], "validation_error")


if __name__ == "__main__":
    unittest.main()
