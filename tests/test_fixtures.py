import unittest

from deep_search_agents.domain import ProviderError, SearchResult
from deep_search_agents.testing import (
    CONFLICTING_DOCUMENTS,
    DUPLICATE_SEARCH_RESULTS,
    EMPTY_SEARCH_RESULTS,
    FakePageFetcher,
    FakeSearchProvider,
    MALFORMED_SEARCH_RESULT_DATA,
    NORMAL_SEARCH_RESULTS,
    deterministic_config,
    make_query,
)


class FixtureTests(unittest.TestCase):
    def test_fixtures_are_deterministic_and_cover_expected_shapes(self) -> None:
        self.assertEqual(NORMAL_SEARCH_RESULTS, NORMAL_SEARCH_RESULTS)
        self.assertEqual(EMPTY_SEARCH_RESULTS, ())
        self.assertEqual(DUPLICATE_SEARCH_RESULTS[0].url, DUPLICATE_SEARCH_RESULTS[1].url)
        self.assertEqual(len(CONFLICTING_DOCUMENTS), 2)
        self.assertNotEqual(CONFLICTING_DOCUMENTS[0].content, CONFLICTING_DOCUMENTS[1].content)
        self.assertEqual(MALFORMED_SEARCH_RESULT_DATA[0]["url"], "not-a-url")

    def test_fake_search_provider_returns_results_empty_results_and_failures(self) -> None:
        provider = FakeSearchProvider(
            {"normal": NORMAL_SEARCH_RESULTS}, failing_queries=("failure",)
        )
        self.assertEqual(provider.search(make_query("normal")), NORMAL_SEARCH_RESULTS)
        self.assertEqual(provider.search(make_query("empty")), EMPTY_SEARCH_RESULTS)
        with self.assertRaises(ProviderError):
            provider.search(make_query("failure"))
        self.assertEqual(provider.queries, ["normal", "empty", "failure"])

    def test_fake_page_fetcher_returns_documents_and_failures(self) -> None:
        document = CONFLICTING_DOCUMENTS[0]
        fetcher = FakePageFetcher(
            {document.url: document}, failing_urls=(CONFLICTING_DOCUMENTS[1].url,)
        )
        result = SearchResult(
            document.url, "Source A", query_id="fixture-query", rank=1
        )
        self.assertIs(fetcher.fetch(result), document)
        with self.assertRaises(ProviderError):
            fetcher.fetch(NORMAL_SEARCH_RESULTS[1])

    def test_deterministic_config_has_no_credentials(self) -> None:
        config = deterministic_config()
        self.assertEqual(config.app_env, "test")
        self.assertEqual(config.search_provider, "local")
        self.assertNotIn("api_key", config.to_safe_dict())


if __name__ == "__main__":
    unittest.main()
