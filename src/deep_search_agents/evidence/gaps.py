"""Evidence-backed gap assessment for the M4-2 continuation boundary."""

from __future__ import annotations

from deep_search_agents.domain import ResearchRun
from deep_search_agents.search.agent import GapAssessment, ResearchGap


class EvidenceGapAnalyzer:
    """Identify missing, weak, and conflicting objective evidence.

    This adapter intentionally assesses only the evidence states already
    present in a run. It does not extract passages, rank sources, or claim that
    a claim has been verified; those responsibilities belong to M5-2/M5-3.
    """

    def __init__(self, *, weak_score_threshold: float = 0.5) -> None:
        if not isinstance(weak_score_threshold, (int, float)) or isinstance(weak_score_threshold, bool):
            raise ValueError("weak_score_threshold must be numeric")
        if not 0.0 <= weak_score_threshold <= 1.0:
            raise ValueError("weak_score_threshold must be between 0 and 1")
        self.weak_score_threshold = float(weak_score_threshold)

    def assess(self, run: ResearchRun) -> GapAssessment:
        if run.plan is None:
            return GapAssessment(notes=("No search plan is available for gap assessment.",))

        gaps: list[ResearchGap] = []
        for subquestion in run.plan.subquestions:
            evidence = tuple(
                item for item in run.evidence if item.objective_id == subquestion.question_id
            )
            if not evidence:
                gaps.append(
                    ResearchGap(
                        f"gap-unanswered-{subquestion.question_id}",
                        subquestion.question_id,
                        "unanswered",
                        "no evidence was extracted for this objective",
                    )
                )
                continue

            states = {item.status for item in evidence}
            if "supporting" in states and "contradicting" in states:
                gaps.append(
                    ResearchGap(
                        f"gap-conflicting-{subquestion.question_id}",
                        subquestion.question_id,
                        "conflicting",
                        "supporting and contradicting evidence both exist",
                    )
                )
                continue

            best_score = max(item.ranking_score for item in evidence)
            if "supporting" not in states or best_score < self.weak_score_threshold:
                gaps.append(
                    ResearchGap(
                        f"gap-weak-{subquestion.question_id}",
                        subquestion.question_id,
                        "weak",
                        "evidence lacks a sufficiently supported or ranked source",
                    )
                )
        return GapAssessment(tuple(gaps))
