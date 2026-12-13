import json
import unittest
from urllib.error import HTTPError

from deep_search_agents.config import AppConfig, ConfigurationError
from deep_search_agents.domain import ProviderError
from deep_search_agents.search import TavilySearchProvider
from deep_search_agents.testing import make_query


class TavilySearchProviderTests(unittest.TestCase):
    def test_keyless_request_and_response_normalization(self) -> None:
        requests = []

        def transport(request, timeout, max_response_bytes):
            requests.append((request, timeout, max_response_bytes))
            return json.dumps(
                {
                    "request_id": "request-1",
                    "response_time": "0.42",
                    "usage": {"credits": 1},
                    "results": [
                        {
                            "title": "Tavily result",
                            "url": "https://example.com/tavily",
                            "content": "A current web result.",
                            "score": 0.91,
                            "published_date": "2026-12-01",
                            "id": "result-1",
                        }
                    ],
                }
            ).encode()

        config = AppConfig(
            app_env="test",
            search_provider="tavily",
            max_results_per_query=3,
            request_timeout_seconds=7,
            max_response_bytes=4096,
        )
        provider = TavilySearchProvider(config, transport=transport)

        results = provider.search(make_query("current research", query_id="query-7"))

        self.assertTrue(provider.keyless)
        self.assertEqual(results[0].query_id, "query-7")
        self.assertEqual(results[0].snippet, "A current web result.")
        self.assertEqual(results[0].metadata["provider"], "tavily")
        self.assertEqual(results[0].metadata["usage_credits"], "1")
        request, timeout, max_bytes = requests[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.headers["X-tavily-access-mode"], "keyless")
        self.assertNotIn("Authorization", request.headers)
        self.assertAlmostEqual(timeout, 7, places=2)
        self.assertEqual(max_bytes, 4096)
        body = json.loads(request.data)
        self.assertEqual(body["query"], "current research")
        self.assertEqual(body["max_results"], 3)
        self.assertFalse(body["include_answer"])

    def test_api_key_uses_bearer_authorization(self) -> None:
        requests = []
        config = AppConfig(
            app_env="test",
            search_provider="tavily",
            search_api_key="tvly-secret",
        )
        provider = TavilySearchProvider(
            config,
            transport=lambda request, timeout, limit: requests.append(request)
            or b'{"results": []}',
        )

        self.assertEqual(provider.search(make_query()), ())
        self.assertFalse(provider.keyless)
        self.assertEqual(requests[0].headers["Authorization"], "Bearer tvly-secret")
        self.assertNotIn("X-tavily-access-mode", requests[0].headers)

    def test_configuration_and_response_errors_are_actionable(self) -> None:
        with self.assertRaises(ConfigurationError):
            TavilySearchProvider(AppConfig(app_env="test"))
        with self.assertRaises(ConfigurationError):
            TavilySearchProvider(
                AppConfig(app_env="test", search_provider="tavily"), endpoint="not-a-url"
            )
        with self.assertRaises(ConfigurationError) as context:
            AppConfig(app_env="production", search_provider="tavily", model_provider="gemini", model_api_key="x")
        self.assertEqual(context.exception.field_name, "SEARCH_API_KEY")

        for payload in (b"not-json", b"{}", b'{"results":["bad"]}'):
            with self.subTest(payload=payload):
                provider = TavilySearchProvider(
                    AppConfig(app_env="test", search_provider="tavily"),
                    transport=lambda request, timeout, limit, payload=payload: payload,
                )
                with self.assertRaises(ProviderError):
                    provider.search(make_query())

    def test_http_failures_size_limits_and_budgets_are_enforced(self) -> None:
        def unavailable(request, timeout, limit):
            raise HTTPError(request.full_url, 503, "unavailable", {}, None)

        provider = TavilySearchProvider(
            AppConfig(app_env="test", search_provider="tavily"), transport=unavailable
        )
        with self.assertRaises(ProviderError) as context:
            provider.search(make_query())
        self.assertTrue(context.exception.details["retryable"])

        oversized = TavilySearchProvider(
            AppConfig(app_env="test", search_provider="tavily", max_response_bytes=4),
            transport=lambda request, timeout, limit: b"12345",
        )
        with self.assertRaises(ProviderError):
            oversized.search(make_query())

        calls = []
        bounded = TavilySearchProvider(
            AppConfig(app_env="test", search_provider="tavily", max_requests=1),
            transport=lambda request, timeout, limit: calls.append(request) or b'{"results": []}',
        )
        bounded.search(make_query("first"))
        with self.assertRaises(ConfigurationError):
            bounded.search(make_query("second"))
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
