import io
import json
from wsgiref.util import setup_testing_defaults

from deep_search_agents.config import load_config
from deep_search_agents.ui.demo import DemoResearchWorkflow
from deep_search_agents.ui.live import TavilyResearchWorkflow
from deep_search_agents.ui.service import RunService
from deep_search_agents.ui.web import create_app
from deep_search_agents.reporting import CitationBackedReportGenerator


def request(app, method="GET", path="/", payload=None):
    body = b"" if payload is None else json.dumps(payload).encode("utf-8")
    environ = {}
    setup_testing_defaults(environ)
    environ.update(
        {
            "CONTENT_LENGTH": str(len(body)),
            "CONTENT_TYPE": "application/json",
            "PATH_INFO": path,
            "REQUEST_METHOD": method,
            "wsgi.input": io.BytesIO(body),
        }
    )
    response = {}

    def start_response(status, headers):
        response["status"] = status
        response["headers"] = dict(headers)

    response["body"] = b"".join(app(environ, start_response))
    return response


def test_home_page_exposes_question_report_and_failure_states():
    app = create_app(RunService(DemoResearchWorkflow(), synchronous=True))

    response = request(app)
    html = response["body"].decode("utf-8")

    assert response["status"] == "200 OK"
    assert 'id="research-form"' in html
    assert 'id="run-panel"' in html
    assert 'id="report-content"' in html
    assert 'id="report-more-button"' in html
    assert 'id="sources-list"' in html
    assert 'id="evidence-list"' in html
    assert 'id="evidence-groups"' in html
    assert 'id="uncertainty-panel"' in html
    assert "configured sources" in html


def test_question_to_cited_report_api_flow_is_deterministic_and_offline():
    app = create_app(RunService(DemoResearchWorkflow(), synchronous=True))

    created = request(
        app,
        "POST",
        "/api/runs",
        {"question": "Why should evidence-backed reports expose limitations?"},
    )
    payload = json.loads(created["body"])

    assert created["status"] == "202 Accepted"
    assert payload["status"] == "completed"
    assert payload["progress"] == 100
    assert payload["result"]["report"]["citations"]
    assert payload["result"]["evidence"]
    assert payload["result"]["documents"]
    assert "[citation-" in payload["result"]["report"]["content"]
    assert payload["result"]["report"]["metadata"]["generator"] == "deterministic-citation-backed"
    assert int(payload["result"]["report"]["metadata"]["full_evidence_count"]) >= int(
        payload["result"]["report"]["metadata"]["selected_evidence_count"]
    )
    assert all(item["evidence_ids"] for item in payload["result"]["report"]["citations"])

    fetched = request(app, path=f"/api/runs/{payload['run_id']}")
    assert fetched["status"] == "200 OK"
    assert json.loads(fetched["body"])["result"] == payload["result"]


def test_demo_exposes_conflicting_and_unresolved_states():
    app = create_app(RunService(DemoResearchWorkflow(), synchronous=True))

    conflict = request(
        app,
        "POST",
        "/api/runs",
        {"question": "Do conflicting sources always agree?"},
    )
    ambiguous = request(app, "POST", "/api/runs", {"question": "What about it?"})
    conflict_payload = json.loads(conflict["body"])
    ambiguous_payload = json.loads(ambiguous["body"])

    assert any(
        item["status"] == "contradicting"
        for item in conflict_payload["result"]["evidence"]
    )
    assert ambiguous_payload["result"]["report"]["unresolved_questions"]


def test_api_returns_clear_validation_and_not_found_errors():
    app = create_app(RunService(DemoResearchWorkflow(), synchronous=True))

    invalid = request(app, "POST", "/api/runs", {"question": "?"})
    missing = request(app, path="/api/runs/run-does-not-exist")
    malformed_environ = {}
    setup_testing_defaults(malformed_environ)
    malformed_environ.update(
        {
            "CONTENT_LENGTH": "1",
            "PATH_INFO": "/api/runs",
            "REQUEST_METHOD": "POST",
            "wsgi.input": io.BytesIO(b"{"),
        }
    )
    response = {}
    malformed_body = b"".join(
        app(
            malformed_environ,
            lambda status, headers: response.update(status=status, headers=headers),
        )
    )

    assert invalid["status"] == "400 Bad Request"
    assert json.loads(invalid["body"])["error"]["field"] == "question"
    assert missing["status"] == "404 Not Found"
    assert response["status"] == "400 Bad Request"
    assert json.loads(malformed_body)["error"]["code"] == "invalid_json"


def test_static_assets_and_health_endpoint_are_available():
    app = create_app(RunService(DemoResearchWorkflow(), synchronous=True))

    script = request(app, path="/app.js")
    styles = request(app, path="/styles.css")
    health = request(app, path="/api/health")

    assert script["status"] == styles["status"] == health["status"] == "200 OK"
    assert b"pollRun" in script["body"]
    assert b"EVIDENCE_INITIAL_LIMIT = 10" in script["body"]
    assert b"evidenceGroup" in script["body"]
    assert b".report-card" in styles["body"]
    assert b".evidence-group" in styles["body"]
    assert json.loads(health["body"]) == {
        "mode": "deterministic-local",
        "ready": True,
        "report_generation": "model-synthesis",
    }


def test_live_health_exposes_retrieval_and_report_generation_modes():
    app = create_app(
        RunService(DemoResearchWorkflow(), synchronous=True),
        mode="tavily-live",
        report_generation="model-synthesis",
    )

    health = request(app, path="/api/health")

    assert json.loads(health["body"]) == {
        "mode": "tavily-live",
        "ready": True,
        "report_generation": "model-synthesis",
    }


def test_tavily_workflow_composes_the_real_m6_generator_without_network_access():
    workflow = TavilyResearchWorkflow(
        load_config({"APP_ENV": "test", "SEARCH_PROVIDER": "tavily"})
    )

    assert isinstance(workflow.report_generator, CitationBackedReportGenerator)
