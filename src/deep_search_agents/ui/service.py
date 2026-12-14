"""Thread-safe research-run lifecycle for the web application."""

from __future__ import annotations

import itertools
import logging
import threading
from dataclasses import dataclass, replace
from typing import Any, Protocol

from deep_search_agents.domain import DeepSearchError, ResearchQuestion, ResearchRun


LOGGER = logging.getLogger(__name__)


class ResearchWorkflow(Protocol):
    def run(self, question: ResearchQuestion, run_id: str) -> ResearchRun: ...


class RequestValidationError(ValueError):
    """Safe validation failure returned directly to API clients."""

    def __init__(self, message: str, *, field: str = "question") -> None:
        super().__init__(message)
        self.message = message
        self.field = field

    def as_dict(self) -> dict[str, str]:
        return {"code": "invalid_request", "field": self.field, "message": self.message}


@dataclass(frozen=True)
class RunSnapshot:
    run_id: str
    question: ResearchQuestion
    status: str = "pending"
    stage: str = "Queued"
    progress: int = 0
    result: ResearchRun | None = None
    error: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": dict(self.error) if self.error else None,
            "progress": self.progress,
            "question": self.question.to_dict(),
            "result": self.result.to_dict() if self.result else None,
            "run_id": self.run_id,
            "stage": self.stage,
            "status": self.status,
        }


class RunService:
    """Create runs asynchronously while exposing stable status snapshots."""

    def __init__(
        self,
        workflow: ResearchWorkflow,
        *,
        synchronous: bool = False,
        max_question_chars: int = 1000,
    ) -> None:
        self.workflow = workflow
        self.synchronous = synchronous
        self.max_question_chars = max_question_chars
        self._ids = itertools.count(1)
        self._records: dict[str, RunSnapshot] = {}
        self._lock = threading.RLock()

    def submit(self, raw_question: object) -> RunSnapshot:
        question_text = self._validate_question(raw_question)
        with self._lock:
            run_id = f"run-{next(self._ids):06d}"
            question = ResearchQuestion(question_text, question_id=f"{run_id}-question")
            snapshot = RunSnapshot(run_id, question)
            self._records[run_id] = snapshot

        if self.synchronous:
            self._execute(run_id)
        else:
            thread = threading.Thread(
                target=self._execute,
                args=(run_id,),
                daemon=True,
                name=f"research-{run_id}",
            )
            thread.start()
        return self.get(run_id) or snapshot

    def get(self, run_id: str) -> RunSnapshot | None:
        with self._lock:
            return self._records.get(run_id)

    def _update(self, run_id: str, **changes: Any) -> None:
        with self._lock:
            self._records[run_id] = replace(self._records[run_id], **changes)

    def _execute(self, run_id: str) -> None:
        snapshot = self.get(run_id)
        if snapshot is None:
            return
        self._update(run_id, status="running", stage="Planning and retrieving sources", progress=15)
        try:
            result = self.workflow.run(snapshot.question, run_id)
            if not isinstance(result, ResearchRun):
                raise TypeError("research workflow returned an invalid result")
            if result.status == "completed":
                self._update(
                    run_id,
                    status="completed",
                    stage="Report ready",
                    progress=100,
                    result=result,
                )
            else:
                error = (
                    dict(result.errors[0])
                    if result.errors
                    else {"code": "research_failed", "message": "The research run did not complete."}
                )
                self._update(
                    run_id,
                    status="failed",
                    stage="Research stopped",
                    progress=100,
                    result=result,
                    error=error,
                )
        except Exception as error:
            if isinstance(error, DeepSearchError):
                record = error.as_dict()
            else:
                LOGGER.exception("research workflow %s failed", run_id)
                record = {
                    "code": "workflow_error",
                    "message": "The research workflow failed. Review server logs and configuration.",
                }
            self._update(
                run_id,
                status="failed",
                stage="Research failed",
                progress=100,
                error=record,
            )

    def _validate_question(self, value: object) -> str:
        if not isinstance(value, str):
            raise RequestValidationError("Question must be text.")
        question = " ".join(value.split())
        if len(question) < 3:
            raise RequestValidationError("Enter a question with at least 3 characters.")
        if len(question) > self.max_question_chars:
            raise RequestValidationError(
                f"Question must be at most {self.max_question_chars} characters."
            )
        if "\x00" in question:
            raise RequestValidationError("Question contains unsupported characters.")
        return question


__all__ = [
    "RequestValidationError",
    "ResearchWorkflow",
    "RunService",
    "RunSnapshot",
]
