# Initial search provider adapter

M2-1 provides `JsonSearchProvider`, a provider-neutral HTTP adapter. It sends a
GET request with `q` and `limit` parameters and expects a JSON object shaped as
`{"results": [{"url": "...", "title": "...", "snippet": "...", "metadata": {}}]}`.
`link` is accepted as an alias for `url`.

The adapter is intentionally endpoint-based rather than tied to a vendor. The
application can supply a compatible search endpoint and `AppConfig` can supply
an optional API key through `SEARCH_API_KEY`; the key is sent in an HTTP header
and is never included in the query URL or provider errors. A concrete vendor,
endpoint, and account remain a deployment decision for later integration.

Every request uses the configured `RequestBudget`, timeout, result limit, and
response-size limit. Tests inject a transport and never access the network.
