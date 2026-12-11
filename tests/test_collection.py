import unittest

from deep_search_agents.domain import SearchResult, ValidationError
from deep_search_agents.search.collection import (
    canonicalize_url,
    collect_pages,
    normalize_and_deduplicate,
)
from deep_search_agents.testing import (
    CONFLICTING_DOCUMENTS,
    FakePageFetcher,
    NORMAL_SEARCH_RESULTS,
    make_document,
)


class CollectionTests(unittest.TestCase):
    def test_canonicalizes_http_urls_and_removes_fragments(self) -> None:
        self.assertEqual(
            canonicalize_url("HTTPS://Example.com:443/path?b=2&a=1#section"),
            "https://example.com/path?a=1&b=2",
        )
        self.assertEqual(canonicalize_url("https://example.com"), "https://example.com/")

        with self.assertRaises(ValidationError):
            canonicalize_url("not-a-url")

    def test_merges_duplicates_and_preserves_all_query_provenance(self) -> None:
        results = (
            SearchResult("https://Example.com/result#one", "First", query_id="q-2", rank=2),
            SearchResult("https://example.com/result", "Best", query_id="q-1", rank=1),
            SearchResult("https://example.com/result/", "Different path", query_id="q-3", rank=3),
        )
        normalized = normalize_and_deduplicate(results)

        self.assertEqual(len(normalized), 2)
        self.assertEqual(normalized[0].canonical_url, "https://example.com/result")
        self.assertEqual(normalized[0].query_ids, ("q-1", "q-2"))
        self.assertEqual(normalized[0].result.title, "Best")
        self.assertEqual(normalized[0].result.metadata["duplicate_count"], "2")

    def test_empty_results_produce_an_empty_batch(self) -> None:
        fetcher = FakePageFetcher()
        batch = collect_pages(normalize_and_deduplicate(()), fetcher)
        self.assertEqual(batch.documents, ())
        self.assertEqual(batch.failures, ())
        self.assertEqual(fetcher.urls, [])

    def test_successful_documents_preserve_query_and_source_provenance(self) -> None:
        normalized = normalize_and_deduplicate(NORMAL_SEARCH_RESULTS)
        document = CONFLICTING_DOCUMENTS[0]
        result = SearchResult(document.url, "Source", query_id="normal-query", rank=1)
        fetcher = FakePageFetcher({document.url: document})
        batch = collect_pages(normalize_and_deduplicate((result,)), fetcher)

        self.assertEqual(len(batch.documents), 1)
        collected = batch.documents[0]
        self.assertEqual(collected.query_ids, ("normal-query",))
        self.assertEqual(collected.document.metadata["canonical_url"], document.url)
        self.assertEqual(collected.document.metadata["source_query_ids"], "normal-query")

    def test_partial_fetch_failures_preserve_successes_and_are_structured(self) -> None:
        successful, failed = NORMAL_SEARCH_RESULTS
        documents = make_document(successful.url)
        fetcher = FakePageFetcher(
            {successful.url: documents}, failing_urls=(failed.url,)
        )
        batch = collect_pages(normalize_and_deduplicate((successful, failed)), fetcher)

        self.assertEqual(len(batch.documents), 1)
        self.assertEqual(len(batch.failures), 1)
        self.assertEqual(batch.failures[0].result.url, failed.url)
        self.assertEqual(batch.failures[0].error["code"], "provider_error")


if __name__ == "__main__":
    unittest.main()
