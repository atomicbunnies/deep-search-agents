from deep_search_agents.domain import Citation, Evidence, ResearchReport, ResearchRun, RunAction, SearchResult
from deep_search_agents.evaluation import EvaluationCase, calculate_metrics
from deep_search_agents.testing import make_question


def test_metrics_use_observed_provenance_and_keep_missing_values_unavailable():
    question = make_question()
    case = EvaluationCase(
        "case-1",
        question,
        "simple",
        "development",
        expected_source_urls=("https://example.com/a", "https://example.org/b"),
        provenance="test fixture",
    )
    run = ResearchRun(
        "run-1",
        question,
        status="completed",
        results=(SearchResult("https://example.com/a", "A"),),
        actions=(
            RunAction("search-1", "search", "q1", "completed", details={"result_count": 2}),
            RunAction("fetch-1", "fetch", "https://example.com/a", "completed"),
        ),
    )

    metrics = calculate_metrics(case, run)

    assert metrics["retrieval_coverage"] == 0.5
    assert metrics["duplicate_rate"] == 0.5
    assert metrics["citation_correctness"] is None
    assert metrics["citation_completeness"] is None
    assert metrics["unsupported_claim_rate"] is None


def test_citation_metrics_do_not_claim_entailment():
    question = make_question()
    case = EvaluationCase("case-1", question, "simple", "development", provenance="test")
    evidence = Evidence("e1", "claim", "passage", "https://example.com/a")
    report = ResearchReport(question, "claim [c1]", (Citation("c1", "https://example.com/a"),))
    run = ResearchRun(
        "run-1",
        question,
        status="completed",
        results=(SearchResult("https://example.com/a", "A"),),
        evidence=(evidence,),
        report=report,
    )

    metrics = calculate_metrics(case, run)

    assert metrics["citation_correctness"] == 1.0
    assert metrics["citation_completeness"] == 1.0
