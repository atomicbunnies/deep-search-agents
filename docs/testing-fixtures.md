# Deterministic testing fixtures

`deep_search_agents.testing` provides offline fixtures and fake providers for
later search-pipeline, evidence, and integration tests.

The fixtures are deterministic and do not access the network or require API
keys. They cover normal results, empty results, duplicate URLs, malformed raw
result data, conflicting source documents, and configured provider failures.

Use the model builders such as `make_question()`, `make_query()`,
`make_document()`, and `make_run()` to construct valid domain objects. Use
`FakeSearchProvider` and `FakePageFetcher` to return controlled results or
raise `ProviderError` for a selected query or URL.

Tests should keep provider responses and failure cases explicit, avoid real
credentials, and use `deterministic_config()` for no-network test settings.
