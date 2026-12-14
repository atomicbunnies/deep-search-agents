# Tavily live search

`TavilySearchProvider` implements the shared `SearchProvider` contract with no
third-party SDK dependency. It sends bounded JSON requests to Tavily's `/search`
endpoint and converts ranked responses into existing `SearchResult` records.
The existing page fetcher then retrieves source documents, keeping retrieval
separate from evidence extraction and report generation.

## Configuration

Development keyless mode:

```bash
export APP_ENV=development
export SEARCH_PROVIDER=tavily
unset SEARCH_API_KEY
```

Keyed mode:

```bash
export SEARCH_PROVIDER=tavily
export SEARCH_API_KEY=tvly-your-local-key
```

Never commit the key. Production configuration refuses Tavily keyless mode.
Request count, timeout, result count, and response size use the existing
`MAX_REQUESTS`, `REQUEST_TIMEOUT_SECONDS`, `MAX_RESULTS_PER_QUERY`, and
`MAX_RESPONSE_BYTES` limits.

## Smoke checks

After exporting `.env`, run one live search:

```bash
deep-search-tavily-smoke "latest developments in retrieval-augmented research agents"
```

Or launch the complete web path:

```bash
deep-search-web --mode live
```

The smoke command prints provider mode, result count, titles, ranks, and URLs.
It never prints credentials. Keyless mode is intended for exploration and may
be rate-limited; Tavily's free account currently provides a larger monthly
allowance.

## Data and failure behavior

- Tavily's clean result `content` becomes the `SearchResult.snippet`.
- Provider score, publication date, favicon, request ID, response time, and
  reported credit usage are retained as string metadata when present.
- Search answers and raw content are disabled so Tavily does not replace this
  project's evidence/report pipeline.
- HTTP 429, 434, transport, and server errors are marked retryable; credential,
  validation, and plan-limit errors remain visible structured failures.
- Tests inject the transport and never consume network quota.
