"""Provider-neutral HTTP JSON search adapter."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from json import JSONDecodeError
from socket import timeout as SocketTimeout
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from deep_search_agents.config import AppConfig, ConfigurationError, RequestBudget
from deep_search_agents.domain import ProviderError, SearchQuery, SearchResult, ValidationError


Transport = Callable[[Request, float, int], bytes]


def _default_transport(request: Request, timeout: float, max_response_bytes: int) -> bytes:
    with urlopen(request, timeout=timeout) as response:
        return response.read(max_response_bytes + 1)


class JsonSearchProvider:
    """Submit queries to an HTTP endpoint returning a JSON ``results`` list.

    The adapter deliberately does not select a vendor or require a live
    service. A concrete endpoint can be supplied by application configuration;
    tests inject a transport and never access the network.
    """

    def __init__(
        self,
        endpoint: str,
        config: AppConfig,
        *,
        transport: Transport = _default_transport,
        budget: RequestBudget | None = None,
    ) -> None:
        parts = urlsplit(endpoint)
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            raise ConfigurationError(
                "search endpoint must be an absolute HTTP(S) URL",
                field_name="SEARCH_ENDPOINT",
            )
        self.endpoint = endpoint
        self.config = config
        self.transport = transport
        self.budget = budget or config.new_request_budget()

    def search(self, query: SearchQuery) -> Sequence[SearchResult]:
        """Submit one query and normalize the endpoint response."""

        timeout = self.budget.begin_request()
        request = Request(self._query_url(query), headers=self._headers(), method="GET")
        try:
            payload = self.transport(request, timeout, self.config.max_response_bytes)
        except HTTPError as error:
            raise ProviderError(
                "json-search",
                f"search endpoint returned HTTP {error.code}",
                retryable=error.code >= 500 or error.code == 429,
            ) from error
        except (URLError, SocketTimeout, TimeoutError, OSError) as error:
            raise ProviderError("json-search", "search request failed", retryable=True) from error

        if len(payload) > self.config.max_response_bytes:
            raise ProviderError("json-search", "search response exceeded configured size limit")
        try:
            decoded = json.loads(payload)
        except (JSONDecodeError, UnicodeDecodeError, TypeError) as error:
            raise ProviderError("json-search", "search response was not valid JSON") from error
        return self._normalize_results(decoded, query)

    def _query_url(self, query: SearchQuery) -> str:
        parts = urlsplit(self.endpoint)
        parameters = dict(parse_qsl(parts.query, keep_blank_values=True))
        parameters.update({"q": query.query, "limit": str(self.config.max_results_per_query)})
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(parameters), parts.fragment)
        )

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json", "User-Agent": "deep-search-agents"}
        if self.config.search_api_key:
            headers["X-API-Key"] = self.config.search_api_key
        return headers

    def _normalize_results(
        self, payload: object, query: SearchQuery
    ) -> tuple[SearchResult, ...]:
        if not isinstance(payload, Mapping) or not isinstance(payload.get("results"), list):
            raise ProviderError("json-search", "search response must contain a results list")

        normalized: list[SearchResult] = []
        for index, raw in enumerate(payload["results"], start=1):
            if not isinstance(raw, Mapping):
                raise ProviderError("json-search", f"search result {index} was not an object")
            metadata = raw.get("metadata", {})
            if not isinstance(metadata, Mapping):
                raise ProviderError("json-search", f"search result {index} metadata was invalid")
            try:
                normalized.append(
                    SearchResult(
                        url=raw.get("url") or raw.get("link"),
                        title=raw.get("title"),
                        snippet=raw.get("snippet", ""),
                        query_id=query.query_id,
                        rank=raw.get("rank", index),
                        metadata={str(key): str(value) for key, value in metadata.items()},
                    )
                )
            except (TypeError, ValueError, ValidationError) as error:
                raise ProviderError(
                    "json-search", f"search result {index} contained invalid fields"
                ) from error
        return tuple(normalized)
