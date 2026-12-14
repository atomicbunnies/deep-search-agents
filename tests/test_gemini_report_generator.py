import pytest

from deep_search_agents.domain import Citation, Evidence, ProviderError, ResearchQuestion, ValidationError
from deep_search_agents.reporting import GeminiReportGenerator


class FakeInteractions:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.response, list):
            return self.response.pop(0)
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


def inputs_with_two_citations():
    question, evidence, citations = inputs()
    second_evidence = Evidence(
        "evidence-2",
        "The method is repeatable.",
        "The method is repeatable in a second controlled fixture.",
        "https://example.com/second-source",
        source_location="paragraph-2",
        status="supporting",
        source_id="source-2",
        source_urls=("https://example.com/second-source",),
    )
    second_citation = Citation(
        "citation-2",
        "https://example.com/second-source",
        "Second example source",
        "paragraph-2",
        evidence_ids=("evidence-2",),
        source_id="source-2",
    )
    return question, evidence + (second_evidence,), citations + (second_citation,)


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
    assert report.metadata["citation_correction_attempts"] == "0"
    assert client.calls[0]["model"] == "gemini-test"
    assert client.calls[0]["timeout"] == 120.0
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
    assert len(client.calls) == 2


def test_grouped_inline_citations_are_normalized_without_weakening_validation():
    client = FakeInteractions(
        {
            "content": "The method works in both fixtures [ citation-1, citation-2 ].",
            "citation_ids": ["citation-1", "citation-2"],
            "unresolved_questions": [],
        }
    )
    generator = GeminiReportGenerator(
        model_name="gemini-test",
        client=type("Client", (), {"interactions": client})(),
    )

    report = generator.generate(*inputs_with_two_citations())

    assert report.content.endswith("[citation-1] [citation-2].")
    assert {citation.citation_id for citation in report.citations} == {
        "citation-1",
        "citation-2",
    }
    assert len(client.calls) == 1


def test_one_citation_correction_attempt_can_repair_alignment():
    client = FakeInteractions(
        [
            {
                "content": "The method works [citation-invented].",
                "citation_ids": ["citation-invented"],
                "unresolved_questions": [],
            },
            {
                "content": "The method works [citation-1].",
                "citation_ids": ["citation-1"],
                "unresolved_questions": [],
            },
        ]
    )
    generator = GeminiReportGenerator(
        model_name="gemini-test",
        client=type("Client", (), {"interactions": client})(),
    )

    report = generator.generate(*inputs())

    assert report.metadata["citation_correction_attempts"] == "1"
    assert len(client.calls) == 2
    assert "Correction required" in client.calls[1]["input"]


def test_citation_alignment_diagnostics_identify_all_mismatched_sets():
    client = FakeInteractions(
        {
            "content": "The method works [citation-invented].",
            "citation_ids": ["citation-returned"],
            "unresolved_questions": [],
        }
    )
    generator = GeminiReportGenerator(
        model_name="gemini-test",
        client=type("Client", (), {"interactions": client})(),
    )

    with pytest.raises(ValidationError) as context:
        generator.generate(*inputs())

    assert len(client.calls) == 2
    assert context.value.details["inline_citation_ids"] == ["citation-invented"]
    assert context.value.details["returned_citation_ids"] == ["citation-returned"]
    assert context.value.details["inventory_citation_ids"] == ["citation-1"]
    assert context.value.details["unknown_inline_citation_ids"] == ["citation-invented"]
    assert context.value.details["unknown_returned_citation_ids"] == ["citation-returned"]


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
