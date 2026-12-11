import json
import unittest

from deep_search_agents.config import AppConfig, ConfigurationError
from deep_search_agents.domain import ProviderError
from deep_search_agents.search.provider import JsonSearchProvider
from deep_search_agents.testing import make_query


class JsonSearchProviderTests(unittest.TestCase):
    def test_normalizes_results_and_preserves_request_metadata(self) -> None:
        requests = []

        def transport(request, timeout, max_response_bytes):
            requests.append((request, timeout, max_response_bytes))
            return json.dumps(
                {
                    "results": [
                        {
                            "link": "https://example.com/result",
                            "title": "Example",
                            "snippet": "A result",
                            "metadata": {"source": "fixture", "score": 0.9},
                        }
                    ]
                }
            ).encode()

        config = AppConfig(
            app_env="test",
            search_provider="remote",
            search_api_key="secret-token",
            max_results_per_query=5,
            request_timeout_seconds=12.0,
            max_response_bytes=2048,
        )
        provider = JsonSearchProvider("https://search.example/api", config, transport=transport)
        results = provider.search(make_query("agent research", query_id="q-7"))

        self.assertEqual(results[0].url, "https://example.com/result")
        self.assertEqual(results[0].query_id, "q-7")
        self.assertEqual(results[0].metadata, {"source": "fixture", "score": "0.9"})
        request, timeout, max_response_bytes = requests[0]
        self.assertAlmostEqual(timeout, 12.0, places=2)
        self.assertEqual(max_response_bytes, 2048)
        self.assertIn("q=agent+research", request.full_url)
        self.assertIn("limit=5", request.full_url)
        self.assertEqual(request.headers["X-api-key"], "secret-token")

    def test_empty_results_are_valid(self) -> None:
        provider = JsonSearchProvider(
            "https://search.example/api",
            AppConfig(app_env="test"),
            transport=lambda request, timeout, limit: b'{"results": []}',
        )
        self.assertEqual(provider.search(make_query()), ())

    def test_invalid_endpoint_is_actionable(self) -> None:
        with self.assertRaises(ConfigurationError) as context:
            JsonSearchProvider("not-a-url", AppConfig(app_env="test"))
        self.assertEqual(context.exception.field_name, "SEARCH_ENDPOINT")

    def test_http_json_shape_and_result_errors_are_structured(self) -> None:
        bad_payloads = (
            b"not-json",
            b"{}",
            b'{"results": ["not-an-object"]}',
            b'{"results": [{"title": "missing URL"}]}'
        )
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                provider = JsonSearchProvider(
                    "https://search.example/api",
                    AppConfig(app_env="test"),
                    transport=lambda request, timeout, limit, payload=payload: payload,
                )
                with self.assertRaises(ProviderError) as context:
                    provider.search(make_query())
                self.assertEqual(context.exception.code.value, "provider_error")

    def test_transport_failures_and_response_size_are_handled(self) -> None:
        def fail(request, timeout, limit):
            raise TimeoutError("network timeout")

        provider = JsonSearchProvider("https://search.example/api", AppConfig(app_env="test"), transport=fail)
        with self.assertRaises(ProviderError) as context:
            provider.search(make_query())
        self.assertTrue(context.exception.details["retryable"])

        oversized = JsonSearchProvider(
            "https://search.example/api",
            AppConfig(app_env="test", max_response_bytes=4),
            transport=lambda request, timeout, limit: b"12345",
        )
        with self.assertRaises(ProviderError):
            oversized.search(make_query())

    def test_request_limits_are_enforced(self) -> None:
        calls = []
        provider = JsonSearchProvider(
            "https://search.example/api",
            AppConfig(app_env="test", max_requests=1),
            transport=lambda request, timeout, limit: calls.append(request) or b'{"results": []}',
        )
        provider.search(make_query("first"))
        with self.assertRaises(ConfigurationError):
            provider.search(make_query("second"))
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
