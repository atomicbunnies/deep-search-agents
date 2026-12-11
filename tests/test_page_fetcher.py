import unittest
from urllib.error import HTTPError

from deep_search_agents.config import AppConfig, ConfigurationError
from deep_search_agents.domain import ProviderError
from deep_search_agents.search.fetcher import HttpPageFetcher, PageResponse
from deep_search_agents.testing import make_result


class HttpPageFetcherTests(unittest.TestCase):
    def test_extracts_html_text_title_and_retrieval_metadata(self) -> None:
        requests = []

        def transport(request, timeout, max_response_bytes):
            requests.append((request, timeout, max_response_bytes))
            return PageResponse(
                b"<html><head><title>Fetched title</title><style>hidden</style></head><body><h1>Hello</h1><script>ignore()</script><p>world</p></body></html>",
                status_code=200,
                final_url="https://example.com/final",
                content_type="text/html; charset=utf-8",
            )

        fetcher = HttpPageFetcher(
            AppConfig(app_env="test", request_timeout_seconds=8.0), transport=transport
        )
        document = fetcher.fetch(make_result("https://example.com/start", "Fallback"))

        self.assertEqual(document.url, "https://example.com/final")
        self.assertEqual(document.title, "Fetched title")
        self.assertEqual(document.content, "Fetched title Hello world")
        self.assertNotIn("ignore", document.content)
        self.assertEqual(document.metadata["requested_url"], "https://example.com/start")
        self.assertEqual(document.metadata["status_code"], "200")
        self.assertAlmostEqual(requests[0][1], 8.0, places=2)

    def test_extracts_plain_text_and_uses_result_title_as_fallback(self) -> None:
        fetcher = HttpPageFetcher(
            AppConfig(app_env="test"),
            transport=lambda request, timeout, limit: PageResponse(
                b"  plain   source\ntext ",
                final_url="https://example.com/text",
                content_type="text/plain; charset=utf-8",
            ),
        )
        document = fetcher.fetch(make_result("https://example.com/text", "Result title"))
        self.assertEqual(document.content, "plain source text")
        self.assertEqual(document.title, "Result title")
        self.assertEqual(document.content_type, "text/plain")

    def test_unsupported_content_and_oversized_response_are_rejected(self) -> None:
        unsupported = HttpPageFetcher(
            AppConfig(app_env="test"),
            transport=lambda request, timeout, limit: PageResponse(
                b"pdf", content_type="application/pdf"
            ),
        )
        with self.assertRaises(ProviderError):
            unsupported.fetch(make_result())

        oversized = HttpPageFetcher(
            AppConfig(app_env="test", max_response_bytes=3),
            transport=lambda request, timeout, limit: PageResponse(
                b"1234", content_type="text/plain"
            ),
        )
        with self.assertRaises(ProviderError):
            oversized.fetch(make_result())

    def test_http_and_transport_failures_are_structured(self) -> None:
        def http_failure(request, timeout, limit):
            raise HTTPError(request.full_url, 503, "unavailable", {}, None)

        fetcher = HttpPageFetcher(AppConfig(app_env="test"), transport=http_failure)
        with self.assertRaises(ProviderError) as context:
            fetcher.fetch(make_result())
        self.assertTrue(context.exception.details["retryable"])

        transport_failure = HttpPageFetcher(
            AppConfig(app_env="test"),
            transport=lambda request, timeout, limit: (_ for _ in ()).throw(TimeoutError()),
        )
        with self.assertRaises(ProviderError):
            transport_failure.fetch(make_result())

    def test_request_limits_and_invalid_content_headers_are_handled(self) -> None:
        fetcher = HttpPageFetcher(
            AppConfig(app_env="test", max_requests=1),
            transport=lambda request, timeout, limit: PageResponse(
                b"ok", content_type="text/plain"
            ),
        )
        fetcher.fetch(make_result("https://example.com/one"))
        with self.assertRaises(ConfigurationError):
            fetcher.fetch(make_result("https://example.com/two"))

        invalid_header = HttpPageFetcher(
            AppConfig(app_env="test"),
            transport=lambda request, timeout, limit: PageResponse(
                b"ok", content_type=""
            ),
        )
        with self.assertRaises(ProviderError):
            invalid_header.fetch(make_result())


if __name__ == "__main__":
    unittest.main()
