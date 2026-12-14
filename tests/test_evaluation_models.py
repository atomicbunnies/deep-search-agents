import json
from pathlib import Path

import pytest

from deep_search_agents.domain import ValidationError
from deep_search_agents.evaluation import EvaluationDataset


DATASET = Path(__file__).parents[1] / "evaluation_data" / "v1" / "cases.json"


def test_checked_in_dataset_is_versioned_replayable_and_separates_human_review():
    dataset = EvaluationDataset.load(DATASET)

    assert dataset.version == "1.0.0"
    assert {case.category for case in dataset.cases} >= {"simple", "multi-part", "ambiguous", "conflicting"}
    assert {case.split for case in dataset.cases} == {"development", "holdout"}
    assert all(case.fixture.get("documents") for case in dataset.cases)
    assert all(case.human_review for case in dataset.cases)
    assert json.loads(json.dumps(dataset.to_dict(), sort_keys=True))["version"] == "1.0.0"


def test_dataset_rejects_duplicate_case_ids():
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    data["cases"].append(data["cases"][0])

    with pytest.raises(ValidationError, match="case IDs must be unique"):
        EvaluationDataset.from_dict(data)
