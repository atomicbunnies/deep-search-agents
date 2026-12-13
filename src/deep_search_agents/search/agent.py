"""Bounded, provider-neutral orchestration for planned research runs."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from deep_search_agents.domain import (
    DeepSearchError,
    PageFetcher,
    ProviderError,
    ResearchRun,
    RunAction,
    SearchPlan,
    SearchResult,
    SearchProvider,
    ValidationError,
)
from deep_search_agents.search.collection import collect_pages, normalize_and_deduplicate


Clock = Callable[[], float]


@dataclass(frozen=True)
class RunLimits:
    """Hard limits applied by one or more bounded run rounds."""

    max_rounds: int = 1
    max_queries: int = 10
    max_pages: int = 10
    max_runtime_seconds: float = 60.0

    def __post_init__(self) -> None:
        for name in ("max_rounds", "max_queries", "max_pages"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValidationError(name, "must be a positive integer", value=value)
        if (
            isinstance(self.max_runtime_seconds, bool)
            or not isinstance(self.max_runtime_seconds, (int, float))
            or self.max_runtime_seconds <= 0
        ):
            raise ValidationError(
                "max_runtime_seconds",
                "must be a positive number",
                value=self.max_runtime_seconds,
            )


def _provider_error(error: Exception, action_id: str) -> dict[str, Any]:
    if isinstance(error, DeepSearchError):
        record = error.as_dict()
    else:
        record = ProviderError("run-coordinator", "provider action failed").as_dict()
    details = dict(record.get("details", {}))
    details["action_id"] = action_id
    record["details"] = details
    return record


class ResearchRunCoordinator:
    """Execute search plans with inspectable action state and safe limits.

    Providers and fetchers are injected through the existing contracts. The
    coordinator performs no semantic reasoning and does not analyze evidence;
    it only executes bounded search and page-retrieval actions, retaining
    successful results when another action fails.
    """

    def __init__(
        self,
        search_provider: SearchProvider,
        page_fetcher: PageFetcher,
        *,
        limits: RunLimits | None = None,
        clock: Clock = time.monotonic,
    ) -> None:
        self.search_provider = search_provider
        self.page_fetcher = page_fetcher
        self.limits = limits or RunLimits()
        self.clock = clock

    def execute(self, plan: SearchPlan, run_id: str = "run-1") -> ResearchRun:
        """Execute one plan as round one of a research run."""

        return self.execute_round(plan, run_id=run_id, round_number=1)

    def execute_round(
        self,
        plan: SearchPlan,
        *,
        run_id: str = "run-1",
        round_number: int = 1,
    ) -> ResearchRun:
        """Execute one plan round, returning a serializable run snapshot."""

        if not isinstance(plan, SearchPlan):
            raise ValidationError("plan", "must be a SearchPlan")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValidationError("run_id", "must be a non-empty string")
        if isinstance(round_number, bool) or not isinstance(round_number, int) or round_number < 1:
            raise ValidationError("round_number", "must be a positive integer", value=round_number)
        if round_number > self.limits.max_rounds:
            return ResearchRun(
                run_id,
                plan.question,
                status="failed",
                plan=plan,
                errors=(
                    {
                        "code": "run_limit",
                        "message": "maximum round limit has been reached",
                        "details": {"limit": "max_rounds", "action_id": f"round-{round_number}"},
                    },
                ),
                actions=(
                    RunAction(
                        f"round-{round_number}",
                        "search",
                        f"round-{round_number}",
                        "skipped",
                        round_number=round_number,
                        message="maximum round limit has been reached",
                    ),
                ),
            )

        started_at = self.clock()
        actions: list[RunAction] = [
            RunAction(
                action_id=f"round-{round_number}-search-{query.query_id}",
                action_type="search",
                target_id=query.query_id,
                status="pending",
                round_number=round_number,
            )
            for query in plan.queries
        ]
        errors: list[dict[str, Any]] = []
        raw_results: list[SearchResult] = []
        successful_queries = 0
        queries_started = 0

        for index, query in enumerate(plan.queries):
            action_id = actions[index].action_id
            reason = self._limit_reason(started_at, queries_started, self.limits.max_queries)
            if reason:
                actions[index] = replace(actions[index], status="skipped", message=reason)
                continue

            actions[index] = replace(actions[index], status="running")
            queries_started += 1
            try:
                returned = tuple(self.search_provider.search(query))
                if not all(isinstance(result, SearchResult) for result in returned):
                    raise ProviderError("run-coordinator", "search provider returned invalid results")
            except Exception as error:
                errors.append(_provider_error(error, action_id))
                actions[index] = replace(
                    actions[index],
                    status="failed",
                    message="search action failed",
                    details={"error_code": errors[-1]["code"]},
                )
                continue

            raw_results.extend(returned)
            successful_queries += 1
            actions[index] = replace(
                actions[index],
                status="completed",
                message="search action completed",
                details={"result_count": len(returned)},
            )

        try:
            normalized = normalize_and_deduplicate(tuple(raw_results))
        except Exception as error:
            action_id = f"round-{round_number}-normalization"
            errors.append(_provider_error(error, action_id))
            normalized = ()

        documents = []
        pages_started = 0
        for item in normalized:
            action_id = f"round-{round_number}-fetch-{item.canonical_url}"
            actions.append(
                RunAction(
                    action_id=action_id,
                    action_type="fetch",
                    target_id=item.canonical_url,
                    status="pending",
                    round_number=round_number,
                    details={"query_ids": ",".join(item.query_ids)},
                )
            )
            action_index = len(actions) - 1
            reason = self._limit_reason(started_at, pages_started, self.limits.max_pages)
            if reason:
                actions[action_index] = replace(actions[action_index], status="skipped", message=reason)
                continue

            actions[action_index] = replace(actions[action_index], status="running")
            pages_started += 1
            try:
                batch = collect_pages((item,), self.page_fetcher)
                if batch.failures:
                    error_record = dict(batch.failures[0].error)
                    details = dict(error_record.get("details", {}))
                    details["action_id"] = action_id
                    error_record["details"] = details
                    errors.append(error_record)
                    actions[action_index] = replace(
                        actions[action_index],
                        status="failed",
                        message="page fetch action failed",
                        details={"error_code": error_record["code"]},
                    )
                else:
                    documents.extend(document.document for document in batch.documents)
                    actions[action_index] = replace(
                        actions[action_index],
                        status="completed",
                        message="page fetch action completed",
                        details={
                            "document_count": len(batch.documents),
                            "query_ids": ",".join(item.query_ids),
                        },
                    )
            except Exception as error:
                errors.append(_provider_error(error, action_id))
                actions[action_index] = replace(
                    actions[action_index],
                    status="failed",
                    message="page fetch action failed",
                    details={"error_code": errors[-1]["code"]},
                )

        status = "completed" if successful_queries else "failed"
        return ResearchRun(
            run_id,
            plan.question,
            status=status,
            plan=plan,
            results=tuple(item.result for item in normalized),
            documents=tuple(documents),
            errors=tuple(errors),
            actions=tuple(actions),
        )

    def _limit_reason(self, started_at: float, used: int, limit: int) -> str:
        if used >= limit:
            return "configured action limit has been reached"
        if self.clock() - started_at >= self.limits.max_runtime_seconds:
            return "configured runtime limit has been reached"
        return ""
