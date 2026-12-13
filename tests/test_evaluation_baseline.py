from deep_search_agents.domain import Citation, ResearchReport, SearchResult
from deep_search_agents.evaluation import OneShotBaseline
from deep_search_agents.search import ResearchRunCoordinator, RunLimits
from deep_search_agents.testing import FakePageFetcher, FakeSearchProvider, make_document, make_plan, make_question


class FixedPlanner:
    def plan(self, question):
        return make_plan(question)


class RecordingGenerator:
    def __init__(self):
        self.calls = 0

    def generate(self, question, evidence, citations):
        self.calls += 1
        return ResearchReport(question, "shared report", tuple(citations))


def test_one_shot_baseline_runs_exactly_one_round_and_uses_shared_report_boundary():
    question = make_question()
    plan = make_plan(question)
    query = plan.queries[0]
    result = SearchResult("https://example.com/result", "Result", query_id=query.query_id)
    provider = FakeSearchProvider({query.query: (result,)})
    fetcher = FakePageFetcher({result.url: make_document(result.url)})
    coordinator = ResearchRunCoordinator(
        provider, fetcher, limits=RunLimits(max_rounds=3, max_queries=3, max_pages=3)
    )
    generator = RecordingGenerator()
    validated = []
    baseline = OneShotBaseline(
        FixedPlanner(),
        coordinator,
        report_generator=generator,
        citation_builder=lambda run, evidence: (Citation("c1", run.documents[0].url),),
        report_validator=lambda report: validated.append(report),
    )

    run = baseline.run(question)

    assert {action.round_number for action in run.actions} == {1}
    assert len(provider.queries) == 1
    assert generator.calls == 1
    assert validated == [run.report]
    assert run.report.citations[0].citation_id == "c1"
