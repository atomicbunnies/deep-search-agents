import json
from pathlib import Path

from deep_search_agents.domain import ResearchRun
from deep_search_agents.evaluation import (
    EvaluationCase,
    EvaluationDataset,
    EvaluationRunner,
    SystemConfiguration,
    write_csv,
    write_json,
    write_metrics_svg,
    write_summary_markdown,
)
from deep_search_agents.evaluation.demo import default_systems
from deep_search_agents.testing import make_question


DATASET = Path(__file__).parents[1] / "evaluation_data" / "v1" / "cases.json"


def _small_dataset():
    cases = (
        EvaluationCase("dev", make_question(question_id="dev"), "simple", "development", provenance="test"),
        EvaluationCase("hold", make_question(question_id="hold"), "simple", "holdout", provenance="test"),
    )
    return EvaluationDataset("test", "1", "CC0", "test", ("none",), "case holdout", cases)


def test_runner_preserves_failures_instead_of_excluding_them():
    good = SystemConfiguration("good", role="baseline")
    bad = SystemConfiguration("bad", role="candidate")
    runner = EvaluationRunner(
        {
            good: lambda case: ResearchRun("run", case.question, status="completed"),
            bad: lambda case: (_ for _ in ()).throw(RuntimeError("configured failure")),
        },
        clock=lambda: 1.0,
    )

    results = runner.run(_small_dataset())

    assert len(results) == 4
    failed = [item for item in results if item.system.system_id == "bad"]
    assert len(failed) == 2
    assert all(item.status == "failed" for item in failed)
    assert all(item.error["code"] == "evaluation_failure" for item in failed)


def test_offline_protocol_runs_all_cases_and_writes_traceable_artifacts(tmp_path):
    dataset = EvaluationDataset.load(DATASET)
    results = EvaluationRunner(default_systems(), clock=lambda: 1.0).run(dataset)

    assert len(results) == len(dataset.cases) * 4
    assert {item.system.role for item in results} == {"baseline", "candidate", "ablation", "sensitivity"}
    assert all(item.run is not None for item in results)
    assert all(
        item.run.report is not None
        and item.run.report.metadata["generator"] == "deterministic-citation-backed"
        for item in results
    )
    assert all(
        citation.evidence_ids
        for item in results
        for citation in item.run.report.citations
    )

    write_json(tmp_path / "results.json", dataset, results)
    write_csv(tmp_path / "results.csv", results)
    write_summary_markdown(tmp_path / "summary.md", dataset, results)
    write_metrics_svg(tmp_path / "metrics.svg", results)

    payload = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert payload["result_count"] == len(results)
    assert payload["dataset"]["version"] == "1.0.0"
    assert "metric_definitions" in payload
    assert "Failure and incomplete-run analysis" in (tmp_path / "summary.md").read_text()
    assert (tmp_path / "metrics.svg").read_text().startswith("<svg")
