import io
import json
from dataclasses import replace
from pathlib import Path
from wsgiref.util import setup_testing_defaults

from deep_search_agents.domain import (
    Claim,
    Document,
    ProviderError,
    ResearchQuestion,
    SearchPlan,
    SearchQuery,
    SearchResult,
)
from deep_search_agents.evidence import (
    DeterministicClaimVerifier,
    DeterministicEvidenceAnalyzer,
)
from deep_search_agents.evaluation import EvaluationDataset
from deep_search_agents.evaluation.demo import default_systems
from deep_search_agents.reporting import CitationBackedReportGenerator, CitationValidator
from deep_search_agents.search import (
    GapAssessment,
    IterativeSearchAgent,
    ResearchGap,
    ResearchRunCoordinator,
    RunLimits,
)
from deep_search_agents.testing import CONFLICTING_DOCUMENTS, FakePageFetcher, make_question
from deep_search_agents.ui.demo import DemoEvidenceAnalyzer, DemoResearchWorkflow
from deep_search_agents.ui.service import RunService
from deep_search_agents.ui.web import create_app
from deep_search_agents.ui.workflow import FullResearchWorkflow, default_citation_builder


DATASET = Path(__file__).parents[1] / "evaluation_data" / "v1" / "cases.json"


class FixedPlanner:
    def __init__(self, plan: SearchPlan) -> None:
        self.plan_value = plan

    def plan(self, question: ResearchQuestion) -> SearchPlan:
        assert question == self.plan_value.question
        return self.plan_value


class FollowUpOnce:
    def __init__(self, objective_id: str) -> None:
        self.objective_id = objective_id
        self.calls = 0

    def assess(self, _run) -> GapAssessment:
        self.calls += 1
        if self.calls == 1:
            return GapAssessment(
                (
                    ResearchGap(
                        "gap-conflict",
                        self.objective_id,
                        "conflicting",
                        "compare an independent source",
                    ),
                )
            )
        return GapAssessment()


class PartialFailureSearchProvider:
    def __init__(self, documents: tuple[Document, Document]) -> None:
        self.documents = documents
        self.queries: list[SearchQuery] = []

    def search(self, query: SearchQuery) -> tuple[SearchResult, ...]:
        self.queries.append(query)
        if query.query_id == "query-initial":
            first = self.documents[0]
            return (
                SearchResult(first.url, first.title, query_id=query.query_id, rank=1),
                SearchResult(
                    first.url + "#duplicate",
                    first.title,
                    query_id=query.query_id,
                    rank=2,
                ),
            )
        if query.query_id == "query-failure":
            raise ProviderError("fixture-search", "configured partial search failure")
        if query.query_id.startswith("follow-up-"):
            return tuple(
                SearchResult(
                    document.url,
                    document.title,
                    query_id=query.query_id,
                    rank=index,
                )
                for index, document in enumerate(self.documents, start=1)
            )
        raise AssertionError(f"unexpected query: {query.query_id}")


def _iterative_workflow():
    question = make_question(
        "Does the example method use iterative retrieval?",
        question_id="integration-question",
    )
    plan = SearchPlan(
        question,
        (question,),
        (
            SearchQuery(
                "initial evidence",
                "retrieve an initial source",
                "query-initial",
                question.question_id,
            ),
            SearchQuery(
                "partial failure",
                "exercise a partial provider failure",
                "query-failure",
                question.question_id,
            ),
        ),
    )
    documents = tuple(
        replace(document, metadata={"stance": stance})
        for document, stance in zip(
            CONFLICTING_DOCUMENTS,
            ("supporting", "contradicting"),
        )
    )
    provider = PartialFailureSearchProvider(documents)
    fetcher = FakePageFetcher({document.url: document for document in documents})
    executor = IterativeSearchAgent(
        ResearchRunCoordinator(
            provider,
            fetcher,
            limits=RunLimits(max_rounds=2, max_queries=5, max_pages=5),
        ),
        gap_analyzer=FollowUpOnce(question.question_id),
    )
    workflow = FullResearchWorkflow(
        FixedPlanner(plan),
        executor,
        DemoEvidenceAnalyzer(),
        CitationBackedReportGenerator(),
        default_citation_builder,
        report_validator=CitationValidator(),
    )
    return workflow, provider, fetcher, question


def _assert_citations_resolve(report, evidence) -> None:
    evidence_by_id = {item.evidence_id: item for item in evidence}
    for citation in report.citations:
        assert citation.evidence_ids
        for evidence_id in citation.evidence_ids:
            linked = evidence_by_id[evidence_id]
            assert citation.source_url in linked.source_urls
    CitationValidator().validate(report, evidence)


def _wsgi_request(app, method="GET", path="/", payload=None):
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    environ = {}
    setup_testing_defaults(environ)
    environ.update(
        {
            "CONTENT_LENGTH": str(len(body)),
            "CONTENT_TYPE": "application/json",
            "PATH_INFO": path,
            "REQUEST_METHOD": method,
            "wsgi.input": io.BytesIO(body),
        }
    )
    response = {}

    def start_response(status, headers):
        response["status"] = status
        response["headers"] = dict(headers)

    response["body"] = b"".join(app(environ, start_response))
    return response


def test_iterative_pipeline_preserves_partial_results_conflicts_and_provenance():
    workflow, provider, fetcher, question = _iterative_workflow()

    run = workflow.run(question, "m9-integration-run")

    assert run.status == "completed"
    assert len(provider.queries) == 3
    assert [event.decision for event in run.trace] == ["continue", "stop"]
    assert any("fixture-search" in str(error) for error in run.errors)
    assert len(run.results) == 2
    assert {result.url for result in run.results} == {
        document.url for document in CONFLICTING_DOCUMENTS
    }
    assert fetcher.urls.count(CONFLICTING_DOCUMENTS[0].url) == 1
    assert fetcher.urls.count(CONFLICTING_DOCUMENTS[1].url) == 1
    assert {item.status for item in run.evidence} == {"supporting", "contradicting"}
    assert run.report is not None
    assert "Conflict:" in run.report.content
    assert run.report.metadata["full_evidence_count"] == str(len(run.evidence))
    assert int(run.report.metadata["selected_evidence_count"]) <= len(run.evidence)
    _assert_citations_resolve(run.report, run.evidence)

    linked_evidence = tuple(
        replace(item, claim_id="shared-claim", claim="The method uses iterative retrieval.")
        for item in run.evidence
    )
    verification = DeterministicClaimVerifier().verify(
        (
            Claim(
                "shared-claim",
                "The method uses iterative retrieval.",
                question.question_id,
                tuple(item.evidence_id for item in linked_evidence),
            ),
        ),
        linked_evidence,
    )
    assert verification.results[0].state == "inconclusive"
    assert verification.results[0].reason_code == "mixed_evidence"

    repeated_workflow, _, _, _ = _iterative_workflow()
    repeated = repeated_workflow.run(question, "m9-integration-run")
    assert repeated.to_json() == run.to_json()


def test_empty_evidence_produces_a_valid_limited_report():
    question = make_question("What can the available sources establish?")
    plan = SearchPlan(
        question,
        (question,),
        (SearchQuery("empty query", "test an empty result set", "query-empty", question.question_id),),
    )

    class EmptyProvider:
        def search(self, query: SearchQuery) -> tuple[SearchResult, ...]:
            return ()

    workflow = FullResearchWorkflow(
        FixedPlanner(plan),
        ResearchRunCoordinator(
            EmptyProvider(),
            FakePageFetcher(),
            limits=RunLimits(max_rounds=1),
        ),
        DeterministicEvidenceAnalyzer(),
        CitationBackedReportGenerator(),
        default_citation_builder,
        report_validator=CitationValidator(),
    )
    run = workflow.run(question, "m9-empty-run")

    assert run.status == "completed"
    assert run.report is not None
    assert run.evidence == ()
    assert run.report.citations == ()
    assert "No evidence was found" in run.report.content
    CitationValidator().validate(run.report, run.evidence)


def test_web_api_returns_m6_report_with_traceable_sources():
    app = create_app(RunService(DemoResearchWorkflow(), synchronous=True))
    created = _wsgi_request(
        app,
        "POST",
        "/api/runs",
        {"question": "Do conflicting sources always agree?"},
    )
    payload = json.loads(created["body"])
    result = payload["result"]
    report = result["report"]
    evidence_by_id = {item["evidence_id"]: item for item in result["evidence"]}

    assert created["status"] == "202 Accepted"
    assert payload["status"] == "completed"
    assert report["metadata"]["generator"] == "deterministic-citation-backed"
    assert report["citations"]
    for citation in report["citations"]:
        assert citation["evidence_ids"]
        for evidence_id in citation["evidence_ids"]:
            linked = evidence_by_id[evidence_id]
            assert citation["source_url"] in linked["source_urls"]
    citation_ids = {item["citation_id"] for item in report["citations"]}
    assert all(
        citation_id in citation_ids
        for section in report["sections"]
        for citation_id in section["citation_ids"]
    )

    fetched = _wsgi_request(app, path=f"/api/runs/{payload['run_id']}")
    assert fetched["status"] == "200 OK"
    assert json.loads(fetched["body"])["result"] == result


def test_default_baseline_and_iterative_evaluation_use_validated_m6_reports():
    dataset = EvaluationDataset.load(DATASET)
    case = next(item for item in dataset.cases if item.case_id == "conflicting-sources")
    workflows = default_systems()

    for system_id in ("one_shot", "iterative"):
        workflow = next(
            workflow
            for configuration, workflow in workflows.items()
            if configuration.system_id == system_id
        )
        run = workflow(case)

        assert run.status == "completed"
        assert run.report is not None
        assert run.report.metadata["generator"] == "deterministic-citation-backed"
        assert run.report.citations
        _assert_citations_resolve(run.report, run.evidence)
