import pytest

from deep_search_agents.domain import Citation, Evidence, ProviderError, ResearchQuestion, ValidationError
from deep_search_agents.reporting import GeminiReportGenerator


class FakeInteractions:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def inputs():
    question = ResearchQuestion("Which method works?")
    evidence = (
        Evidence(
            "evidence-1",
            "The method works.",
            "The method works in the controlled fixture.",
            "https://example.com/source",
            source_location="paragraph-1",
            status="supporting",
            source_id="source-1",
            source_urls=("https://example.com/source",),
        ),
    )
    citations = (
        Citation(
            "citation-1",
            "https://example.com/source",
            "Example source",
            "paragraph-1",
            evidence_ids=("evidence-1",),
            source_id="source-1",
        ),
    )
    return question, evidence, citations


def test_gemini_adapter_validates_mocked_structured_output():
    client = FakeInteractions(
        {
            "content": "The method works in the controlled setting [citation-1].",
            "citation_ids": ["citation-1"],
            "unresolved_questions": [],
        }
    )
    generator = GeminiReportGenerator(model_name="gemini-test", client=type("Client", (), {"interactions": client})())
    report = generator.generate(*inputs())

    assert report.content.startswith("The method works")
    assert report.citations[0].citation_id == "citation-1"
    assert client.calls[0]["model"] == "gemini-test"
    assert "evidence_id=evidence-1" in client.calls[0]["input"]
    assert client.calls[0]["response_format"] == {
        "type": "text",
        "mime_type": "application/json",
        "schema": {
            "type": "object",
            "properties": {
                "content": {"type": "string"},
                "citation_ids": {"type": "array", "items": {"type": "string"}},
                "unresolved_questions": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["content", "citation_ids", "unresolved_questions"],
        },
    }


def test_invented_citations_fail_without_network_access():
    client = FakeInteractions(
        {
            "content": "An unsupported answer [citation-invented].",
            "citation_ids": ["citation-invented"],
            "unresolved_questions": [],
        }
    )
    generator = GeminiReportGenerator(model_name="gemini-test", client=type("Client", (), {"interactions": client})())

    with pytest.raises(ValidationError):
        generator.generate(*inputs())


def test_empty_evidence_is_explicit_and_does_not_call_gemini():
    client = FakeInteractions({})
    generator = GeminiReportGenerator(model_name="gemini-test", client=type("Client", (), {"interactions": client})())
    report = generator.generate(ResearchQuestion("What is unknown?"), (), ())

    assert report.citations == ()
    assert "Insufficient evidence" in report.content
    assert client.calls == []


def test_candidate_evidence_reaches_gemini_without_raw_unresolved_passages():
    question, evidence, citations = inputs()
    candidate = (
        Evidence(
            evidence[0].evidence_id,
            evidence[0].claim,
            evidence[0].passage,
            evidence[0].source_url,
            source_location=evidence[0].source_location,
            status="candidate",
            source_id=evidence[0].source_id,
            source_urls=evidence[0].source_urls,
        ),
    )
    client = FakeInteractions(
        {
            "content": "The available source suggests the method works, but this remains unverified [citation-1].",
            "citation_ids": ["citation-1"],
            "unresolved_questions": ["Independent verification is still needed."],
        }
    )
    generator = GeminiReportGenerator(
        model_name="gemini-test",
        client=type("Client", (), {"interactions": client})(),
    )
    report = generator.generate(question, candidate, citations)

    assert report.metadata["generator"] == "gemini"
    assert report.unresolved_questions == ("Independent verification is still needed.",)
    assert evidence[0].passage not in report.unresolved_questions
    assert client.calls


def test_gemini_provider_failures_are_safe():
    class FakeApiError(Exception):
        code = 400
        status = "INVALID_ARGUMENT"

    class FailingInteractions:
        def create(self, **kwargs):
            raise FakeApiError("secret response body")

    generator = GeminiReportGenerator(
        model_name="gemini-test",
        client=type("Client", (), {"interactions": FailingInteractions()})(),
    )
    with pytest.raises(ProviderError) as context:
        generator.generate(*inputs())
    assert "secret response body" not in str(context.value)
    assert context.value.details == {
        "category": "invalid_request",
        "exception_type": "FakeApiError",
        "provider": "gemini",
        "provider_status": "INVALID_ARGUMENT",
        "retryable": True,
        "status_code": 400,
    }
