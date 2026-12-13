# Page retrieval

`HttpPageFetcher` implements the `PageFetcher` boundary using the Python
standard library. It follows redirects through the underlying HTTP client,
accepts HTML/XHTML/plain text, extracts readable text, and records requested
URL, final URL, content type, status code, content length, and encoding in the
`Document` metadata.

The fetcher uses `AppConfig` and `RequestBudget` for timeout, request-count, and
response-size limits. Unsupported content types and transport failures become
structured `ProviderError` values. Tests inject a transport and never access
the network.
