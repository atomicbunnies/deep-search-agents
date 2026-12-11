import unittest
from collections.abc import Mapping, Sequence

from deep_search_agents.domain import (
    Citation,
    Document,
    Evidence,
    EvidenceAnalyzer,
    Evaluator,
    PageFetcher,
    Planner,
    ProviderError,
    ReportGenerator,
    ResearchQuestion,
    ResearchReport,
    ResearchRun,
    SearchPlan,
    SearchProvider,
    SearchQuery,
    SearchResult,
    ValidationError,
)


class DomainModelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.question = ResearchQuestion("How do search agents work?")
        self.query = SearchQuery("search agents overview", "find an overview")

    def test_models_validate_required_values(self) -> None:
        with self.assertRaises(ValidationError) as context:
            ResearchQuestion(" ")
        self.assertEqual(context.exception.as_dict()["details"]["field"], "text")

        with self.assertRaises(ValidationError):
            SearchResult("not-a-url", "Example")

        with self.assertRaises(ValidationError):
            Evidence("e-1", "claim", "passage", "https://example.com", relevance_score=2.0)

        with self.assertRaises(ValidationError):
            SearchResult("https://example.com", "Example", snippet=None)

        with self.assertRaises(ValidationError):
            Document("https://example.com", "content", metadata={"length": 3})

        with self.assertRaises(ValidationError):
            Evidence("e-1", "claim", "passage", "https://example.com", relevance_score="high")

        with self.assertRaises(ValidationError):
            SearchPlan(self.question, (), (self.query,))

        with self.assertRaises(ValidationError):
            SearchPlan(self.question, (self.question,), (self.query,), assumptions="not-a-list")

    def test_nested_models_round_trip_deterministically(self) -> None:
        plan = SearchPlan(
            question=self.question,
            subquestions=(ResearchQuestion("What is a search agent?", "sub-1"),),
            queries=(self.query,),
            assumptions=("The topic is technical.",),
            stopping_conditions=("Stop after sufficient coverage.",),
        )
        report = ResearchReport(
            question=self.question,
            content="A cited answer.",
            citations=(Citation("c-1", "https://example.com", "Example"),),
        )
        result = SearchResult("https://example.com", "Example", rank=1)
        document = Document(
            "https://example.com", "source text", metadata={"b": "2", "a": "1"}
        )
        evidence = Evidence("e-1", "A claim", "A passage", "https://example.com")
        run = ResearchRun(
            "run-1",
            self.question,
            status="completed",
            plan=plan,
            results=(result,),
            documents=(document,),
            evidence=(evidence,),
            report=report,
            errors=({"code": "provider_error", "message": "request failed", "details": {}},),
        )

        payload = {
            "question": self.question,
            "plan": plan,
            "report": report,
            "result": result,
            "document": document,
            "evidence": evidence,
        }
        self.assertEqual(document.to_json(), '{"content":"source text","content_type":"text/html","metadata":{"a":"1","b":"2"},"title":"","url":"https://example.com"}')
        self.assertEqual(SearchPlan.from_dict(plan.to_dict()), plan)
        self.assertEqual(ResearchReport.from_dict(report.to_dict()), report)
        self.assertEqual(result.__class__.from_dict(result.to_dict()), result)
        self.assertEqual(
            SearchResult(
                "https://example.com", "Example", metadata={"source": "fixture"}
            ).metadata,
            {"source": "fixture"},
        )
        self.assertEqual(document.__class__.from_dict(document.to_dict()), document)
        self.assertEqual(evidence.__class__.from_dict(evidence.to_dict()), evidence)
        self.assertEqual(ResearchRun.from_dict(run.to_dict()), run)
        self.assertEqual(payload["plan"].to_json(), SearchPlan.from_dict(payload["plan"].to_dict()).to_json())

    def test_run_status_must_be_supported(self) -> None:
        with self.assertRaises(ValidationError):
            ResearchRun("run-1", self.question, status="unknown")

        with self.assertRaises(ValidationError):
            ResearchRun("run-1", self.question, status=[])

        with self.assertRaises(ValidationError):
            ResearchRun("run-1", self.question, errors=("not-an-error",))

        with self.assertRaises(ValidationError):
            ResearchReport(self.question, "answer", unresolved_questions="not-a-list")


class ContractTests(unittest.TestCase):
    def test_test_doubles_can_implement_each_contract(self) -> None:
        question = ResearchQuestion("Question")
        query = SearchQuery("query", "purpose")
        result = SearchResult("https://example.com", "Example")
        document = Document("https://example.com", "text")
        evidence = Evidence("e-1", "claim", "passage", "https://example.com")
        citation = Citation("c-1", "https://example.com")
        report = ResearchReport(question, "answer", (citation,))
        plan = SearchPlan(question, (question,), (query,))

        class FakeSearch:
            def search(self, query: SearchQuery) -> Sequence[SearchResult]:
                return (result,)

        class FakeFetcher:
            def fetch(self, result: SearchResult) -> Document:
                return document

        class FakePlanner:
            def plan(self, question: ResearchQuestion) -> SearchPlan:
                return plan

        class FakeAnalyzer:
            def analyze(self, question: ResearchQuestion, documents: Sequence[Document]) -> Sequence[Evidence]:
                return (evidence,)

        class FakeReporter:
            def generate(self, question: ResearchQuestion, evidence: Sequence[Evidence], citations: Sequence[Citation]) -> ResearchReport:
                return report

        class FakeEvaluator:
            def evaluate(self, question: ResearchQuestion, report: ResearchReport) -> Mapping[str, float]:
                return {"coverage": 1.0}

        self.assertIsInstance(FakeSearch(), SearchProvider)
        self.assertIsInstance(FakeFetcher(), PageFetcher)
        self.assertIsInstance(FakePlanner(), Planner)
        self.assertIsInstance(FakeAnalyzer(), EvidenceAnalyzer)
        self.assertIsInstance(FakeReporter(), ReportGenerator)
        self.assertIsInstance(FakeEvaluator(), Evaluator)

    def test_provider_errors_are_structured(self) -> None:
        error = ProviderError("test-provider", "request failed", retryable=True)
        self.assertEqual(
            error.as_dict(),
            {
                "code": "provider_error",
                "message": "request failed",
                "details": {"provider": "test-provider", "retryable": True},
            },
        )


if __name__ == "__main__":
    unittest.main()
