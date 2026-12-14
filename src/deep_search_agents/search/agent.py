"""Bounded, provider-neutral orchestration for planned research runs."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Protocol, runtime_checkable

from deep_search_agents.domain import (
    DeepSearchError,
    PageFetcher,
    ProviderError,
    ResearchQuestion,
    ResearchRun,
    RunAction,
    RunTraceEvent,
    SearchPlan,
    SearchQuery,
    SearchResult,
    SearchProvider,
    ValidationError,
)
from deep_search_agents.search.collection import collect_pages, normalize_and_deduplicate
from deep_search_agents.planning.planner import normalize_query


Clock = Callable[[], float]
LOGGER = logging.getLogger(__name__)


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


@dataclass(frozen=True)
class ResearchGap:
    """A follow-up reason supplied by a replaceable gap analyzer."""

    gap_id: str
    subquestion_id: str
    kind: str
    reason: str

    VALID_KINDS = frozenset({"unanswered", "weak", "conflicting"})

    def __post_init__(self) -> None:
        for name in ("gap_id", "subquestion_id", "kind", "reason"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValidationError(name, "must be a non-empty string")
            object.__setattr__(self, name, value.strip())
        if self.kind not in self.VALID_KINDS:
            raise ValidationError("kind", "is not a supported research-gap kind")


@dataclass(frozen=True)
class GapAssessment:
    """Structured gap records used without implementing evidence analysis."""

    gaps: tuple[ResearchGap, ...] = ()
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "gaps", tuple(self.gaps))
        object.__setattr__(self, "notes", tuple(self.notes))
        if not all(isinstance(gap, ResearchGap) for gap in self.gaps):
            raise ValidationError("gaps", "must contain ResearchGap values")
        if not all(isinstance(note, str) and note.strip() for note in self.notes):
            raise ValidationError("notes", "must contain non-empty strings")
        gap_ids = {gap.gap_id for gap in self.gaps}
        if len(gap_ids) != len(self.gaps):
            raise ValidationError("gaps", "gap IDs must be unique")


@runtime_checkable
class GapAnalyzer(Protocol):
    """Temporary M4-2 boundary for future M5-1 evidence analysis."""

    def assess(self, run: ResearchRun) -> GapAssessment: ...


class NoOpGapAnalyzer:
    """Safe default until M5-1 supplies evidence-backed gap assessment."""

    def assess(self, run: ResearchRun) -> GapAssessment:
        return GapAssessment()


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
        excluded_urls: Sequence[str] = (),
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
            action_started = self.clock()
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
            else:
                raw_results.extend(returned)
                successful_queries += 1
                actions[index] = replace(
                    actions[index],
                    status="completed",
                    message="search action completed",
                    details={"result_count": len(returned)},
                )
            finally:
                LOGGER.info(
                    "research run %s action=%s type=search status=%s duration_ms=%s",
                    run_id,
                    action_id,
                    actions[index].status,
                    round(max(0.0, self.clock() - action_started) * 1000, 3),
                )

        try:
            normalized = normalize_and_deduplicate(tuple(raw_results))
        except Exception as error:
            action_id = f"round-{round_number}-normalization"
            errors.append(_provider_error(error, action_id))
            normalized = ()

        documents = []
        pages_started = 0
        excluded_url_set = frozenset(excluded_urls)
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
            if item.canonical_url in excluded_url_set:
                actions[action_index] = replace(
                    actions[action_index],
                    status="skipped",
                    message="source was already processed in an earlier round",
                )
                continue
            reason = self._limit_reason(started_at, pages_started, self.limits.max_pages)
            if reason:
                actions[action_index] = replace(actions[action_index], status="skipped", message=reason)
                continue

            actions[action_index] = replace(actions[action_index], status="running")
            pages_started += 1
            action_started = self.clock()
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
            finally:
                LOGGER.info(
                    "research run %s action=%s type=fetch status=%s duration_ms=%s",
                    run_id,
                    action_id,
                    actions[action_index].status,
                    round(max(0.0, self.clock() - action_started) * 1000, 3),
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


def _bounded_query(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    shortened = value[:limit].rsplit(" ", 1)[0].strip()
    return shortened or value[:limit].strip()


class IterativeSearchAgent:
    """Continue bounded search only when an injected gap analyzer requests it."""

    def __init__(
        self,
        coordinator: ResearchRunCoordinator,
        *,
        gap_analyzer: GapAnalyzer | None = None,
    ) -> None:
        self.coordinator = coordinator
        self.gap_analyzer = gap_analyzer or NoOpGapAnalyzer()

    def execute(self, plan: SearchPlan, run_id: str = "run-1") -> ResearchRun:
        """Run bounded rounds and record every continuation or stop decision."""

        first_run = self.coordinator.execute(plan, run_id=run_id)
        aggregate = first_run
        used_queries = {normalize_query(query.query) for query in plan.queries}
        used_sources = {result.url for result in first_run.results}

        for round_number in range(1, self.coordinator.limits.max_rounds + 1):
            try:
                assessment = self.gap_analyzer.assess(aggregate)
            except Exception as error:
                error_record = _provider_error(error, f"round-{round_number}-gap-analysis")
                trace = RunTraceEvent(
                    round_number,
                    "stop",
                    "Gap analysis failed; stopping without claiming evidence verification.",
                )
                aggregate = self._with_updates(
                    aggregate,
                    errors=aggregate.errors + (error_record,),
                    trace=aggregate.trace + (trace,),
                )
                break

            try:
                follow_up, query_ids = self._follow_up_plan(
                    aggregate.plan or plan,
                    assessment,
                    used_queries,
                    round_number + 1,
                )
            except ValidationError as error:
                error_record = error.as_dict()
                trace = RunTraceEvent(
                    round_number,
                    "stop",
                    "Gap assessment was invalid; stopping safely.",
                    gap_ids=tuple(gap.gap_id for gap in assessment.gaps),
                )
                aggregate = self._with_updates(
                    aggregate,
                    errors=aggregate.errors + (error_record,),
                    trace=aggregate.trace + (trace,),
                )
                break

            if not assessment.gaps:
                trace = RunTraceEvent(
                    round_number,
                    "stop",
                    "No unanswered, weak, or conflicting gaps remain.",
                )
                aggregate = self._with_updates(aggregate, trace=aggregate.trace + (trace,))
                break
            if round_number >= self.coordinator.limits.max_rounds:
                trace = RunTraceEvent(
                    round_number,
                    "stop",
                    "Maximum round limit reached before all gaps were resolved.",
                    gap_ids=tuple(gap.gap_id for gap in assessment.gaps),
                )
                aggregate = self._with_updates(aggregate, trace=aggregate.trace + (trace,))
                break
            if follow_up is None:
                trace = RunTraceEvent(
                    round_number,
                    "stop",
                    "No new follow-up queries were available after deduplication.",
                    gap_ids=tuple(gap.gap_id for gap in assessment.gaps),
                )
                aggregate = self._with_updates(aggregate, trace=aggregate.trace + (trace,))
                break

            trace = RunTraceEvent(
                round_number,
                "continue",
                "Follow-up queries were generated for identified research gaps.",
                gap_ids=tuple(gap.gap_id for gap in assessment.gaps),
                query_ids=query_ids,
            )
            aggregate = self._with_updates(aggregate, trace=aggregate.trace + (trace,))
            next_run = self.coordinator.execute_round(
                follow_up,
                run_id=run_id,
                round_number=round_number + 1,
                excluded_urls=tuple(used_sources),
            )
            aggregate = self._merge_runs(aggregate, next_run, plan)
            used_queries.update(normalize_query(query.query) for query in follow_up.queries)
            used_sources.update(result.url for result in next_run.results)

        return aggregate

    def run(self, plan: SearchPlan, run_id: str = "run-1") -> ResearchRun:
        """Alias for callers that use run-oriented terminology."""

        return self.execute(plan, run_id=run_id)

    def _follow_up_plan(
        self,
        plan: SearchPlan,
        assessment: GapAssessment,
        used_queries: set[str],
        round_number: int,
    ) -> tuple[SearchPlan | None, tuple[str, ...]]:
        subquestions = {item.question_id: item for item in plan.subquestions}
        queries: list[SearchQuery] = []
        for gap in assessment.gaps:
            if gap.subquestion_id not in subquestions:
                raise ValidationError(
                    "gaps",
                    f"gap {gap.gap_id!r} references an unknown sub-question",
                )
            if len(queries) >= self.coordinator.limits.max_queries:
                break
            subquestion = subquestions[gap.subquestion_id]
            raw = f"{subquestion.text} {gap.reason} {gap.kind}"
            query_text = _bounded_query(
                normalize_query(raw),
                plan.max_query_length,
            )
            query_key = normalize_query(query_text)
            if query_key in used_queries or any(normalize_query(query.query) == query_key for query in queries):
                continue
            queries.append(
                SearchQuery(
                    query=query_text,
                    purpose=f"Address {gap.kind} gap {gap.gap_id}: {gap.reason}",
                    query_id=f"follow-up-r{round_number}-{len(queries) + 1}",
                    question_id=subquestion.question_id,
                    objective_id=subquestion.question_id,
                )
            )

        if not queries:
            return None, ()
        follow_up = SearchPlan(
            question=plan.question,
            subquestions=plan.subquestions,
            queries=tuple(queries),
            assumptions=plan.assumptions + ("Follow-up queries are generated only for explicit gap records.",),
            stopping_conditions=plan.stopping_conditions + ("Stop when no new gap-specific query remains.",),
            risks=plan.risks + ("Gap assessment is supplied by a replaceable evidence-analysis boundary.",),
            max_queries=max(len(queries), min(plan.max_queries, self.coordinator.limits.max_queries)),
            max_query_length=plan.max_query_length,
        )
        return follow_up, tuple(query.query_id for query in queries)

    @staticmethod
    def _with_updates(run: ResearchRun, **updates: Any) -> ResearchRun:
        values = {
            "run_id": run.run_id,
            "question": run.question,
            "status": run.status,
            "plan": run.plan,
            "results": run.results,
            "documents": run.documents,
            "evidence": run.evidence,
            "report": run.report,
            "errors": run.errors,
            "actions": run.actions,
            "trace": run.trace,
        }
        values.update(updates)
        return ResearchRun(**values)

    def _merge_runs(self, current: ResearchRun, next_run: ResearchRun, plan: SearchPlan) -> ResearchRun:
        normalized = normalize_and_deduplicate(current.results + next_run.results)
        documents_by_url: dict[str, Any] = {}
        for document in current.documents + next_run.documents:
            key = str(document.metadata.get("canonical_url", document.url))
            documents_by_url.setdefault(key, document)
        return ResearchRun(
            current.run_id,
            current.question,
            status="completed" if current.status == "completed" or next_run.status == "completed" else "failed",
            plan=plan,
            results=tuple(item.result for item in normalized),
            documents=tuple(documents_by_url.values()),
            evidence=current.evidence + next_run.evidence,
            report=next_run.report or current.report,
            errors=current.errors + next_run.errors,
            actions=current.actions + next_run.actions,
            trace=current.trace + next_run.trace,
        )
