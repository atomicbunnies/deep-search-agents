import threading
import time

import pytest

from deep_search_agents.domain import ResearchRun
from deep_search_agents.ui.service import RequestValidationError, RunService
from deep_search_agents.testing import make_question


class CompletedWorkflow:
    def run(self, question, run_id):
        return ResearchRun(run_id, question, status="completed")


class FailingWorkflow:
    def run(self, question, run_id):
        raise RuntimeError("sensitive provider details")


class BlockingWorkflow:
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()

    def run(self, question, run_id):
        self.started.set()
        self.release.wait(timeout=2)
        return ResearchRun(run_id, question, status="completed")


def test_run_service_validates_questions_and_executes_synchronously():
    service = RunService(CompletedWorkflow(), synchronous=True)

    snapshot = service.submit("  How do research agents work?  ")

    assert snapshot.run_id == "run-000001"
    assert snapshot.question.text == "How do research agents work?"
    assert snapshot.status == "completed"
    assert snapshot.progress == 100
    assert snapshot.result.status == "completed"

    with pytest.raises(RequestValidationError, match="at least 3"):
        service.submit(" ? ")
    with pytest.raises(RequestValidationError, match="at most"):
        RunService(CompletedWorkflow(), max_question_chars=5).submit("too long")


def test_async_status_is_observable_while_work_is_running():
    workflow = BlockingWorkflow()
    service = RunService(workflow)

    snapshot = service.submit("Why use multiple sources?")
    assert workflow.started.wait(timeout=1)
    running = service.get(snapshot.run_id)
    assert running.status == "running"
    assert running.progress == 15

    workflow.release.set()
    deadline = time.monotonic() + 1
    while service.get(snapshot.run_id).status == "running" and time.monotonic() < deadline:
        time.sleep(0.005)
    assert service.get(snapshot.run_id).status == "completed"


def test_unexpected_workflow_errors_are_safe_for_users():
    snapshot = RunService(FailingWorkflow(), synchronous=True).submit("Valid question?")

    assert snapshot.status == "failed"
    assert snapshot.error["code"] == "workflow_error"
    assert "sensitive provider details" not in snapshot.error["message"]
