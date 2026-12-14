"""Live Tavily retrieval workflow using current deterministic report synthesis."""

from __future__ import annotations

from typing import Any

from deep_search_agents.config import AppConfig
from deep_search_agents.domain import ResearchQuestion, ResearchRun
from deep_search_agents.evidence import BoundedEvidenceSelector, DeterministicEvidenceAnalyzer
from deep_search_agents.planning import DeterministicSearchPlanner
from deep_search_agents.search import (
    HttpPageFetcher,
    ResearchRunCoordinator,
    RunLimits,
    TavilySearchProvider,
)
from deep_search_agents.reporting import CitationValidator, create_report_generator
from deep_search_agents.ui.workflow import FullResearchWorkflow, default_citation_builder


class TavilyResearchWorkflow:
    """Retrieve live web evidence and pass it through the configured M6 path."""

    def __init__(
        self,
        config: AppConfig,
        *,
        report_generator: Any | None = None,
    ) -> None:
        if config.search_provider != "tavily":
            raise ValueError("TavilyResearchWorkflow requires SEARCH_PROVIDER=tavily")
        self.config = config
        self.report_generator = report_generator or create_report_generator(config)

    def run(self, question: ResearchQuestion, run_id: str) -> ResearchRun:
        coordinator = ResearchRunCoordinator(
            TavilySearchProvider(self.config),
            HttpPageFetcher(self.config),
            limits=RunLimits(
                max_rounds=1,
                max_queries=min(10, self.config.max_requests),
                max_pages=min(6, self.config.max_requests),
                max_runtime_seconds=max(1.0, self.config.request_timeout_seconds * 2),
            ),
        )
        workflow = FullResearchWorkflow(
            DeterministicSearchPlanner(),
            coordinator,
            DeterministicEvidenceAnalyzer(),
            self.report_generator,
            default_citation_builder,
            report_validator=CitationValidator(),
            evidence_selector=BoundedEvidenceSelector(),
        )
        return workflow.run(question, run_id)

    execute = run


__all__ = ["TavilyResearchWorkflow"]
