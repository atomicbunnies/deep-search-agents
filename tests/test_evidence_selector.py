from deep_search_agents.domain import Evidence, ResearchQuestion
from deep_search_agents.evidence import BoundedEvidenceSelector, EvidenceSelectionConfig


def make_evidence(index: int, source: int, status: str = "candidate") -> Evidence:
    url = f"https://source-{source}.example/article"
    return Evidence(
        f"evidence-{index}",
        "Research method evidence",
        f"Research method evidence passage {index} contains relevant details.",
        url,
        source_location=f"paragraph-{index}",
        relevance_score=0.9,
        ranking_score=0.9,
        status=status,
        source_id=f"source-{source}",
        source_urls=(url,),
    )


def test_selection_is_bounded_diverse_and_retains_the_full_inventory():
    evidence = tuple(make_evidence(index, index % 5) for index in range(80))
    evidence += (
        make_evidence(100, 0, "contradicting"),
        Evidence(
            "boilerplate",
            "Navigation",
            "Table of contents and navigation links",
            "https://source-3.example/article",
            status="candidate",
            source_id="source-3",
        ),
    )
    selected = BoundedEvidenceSelector(
        EvidenceSelectionConfig(max_passages=20, max_per_source=3, max_characters=4_000)
    ).select(ResearchQuestion("What research method works?"), evidence)

    assert len(evidence) == 82
    assert len(selected) <= 20
    assert len({item.source_id for item in selected}) >= 4
    assert all(item.evidence_id != "boilerplate" for item in selected)
    assert any(item.status == "contradicting" for item in selected)
    assert max(
        sum(item.source_id == source_id for item in selected)
        for source_id in {item.source_id for item in selected}
    ) <= 3
