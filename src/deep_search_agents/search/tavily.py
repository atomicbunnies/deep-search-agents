"""Tavily live-search adapter using the provider-neutral search contract."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from json import JSONDecodeError
from socket import timeout as SocketTimeout
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from deep_search_agents.config import AppConfig, ConfigurationError, RequestBudget
from deep_search_agents.domain import ProviderError, SearchQuery, SearchResult, ValidationError


Transport = Callable[[Request, float, int], bytes]


def _default_transport(request: Request, timeout: float, max_response_bytes: int) -> bytes:
    with urlopen(request, timeout=timeout) as response:
        return response.read(max_response_bytes + 1)


class TavilySearchProvider:
    """Search Tavily with an API key or its rate-limited keyless mode."""

    DEFAULT_ENDPOINT = "https://api.tavily.com/search"

    def __init__(
        self,
        config: AppConfig,
        *,
        endpoint: str = DEFAULT_ENDPOINT,
        transport: Transport = _default_transport,
        budget: RequestBudget | None = None,
    ) -> None:
        parts = urlsplit(endpoint)
        if parts.scheme not in {"http", "https"} or not parts.netloc:
            raise ConfigurationError(
                "Tavily endpoint must be an absolute HTTP(S) URL",
                field_name="TAVILY_ENDPOINT",
            )
        if config.search_provider != "tavily":
            raise ConfigurationError(
                "SEARCH_PROVIDER must be 'tavily' for TavilySearchProvider",
                field_name="SEARCH_PROVIDER",
            )
        self.config = config
        self.endpoint = endpoint
        self.transport = transport
        self.budget = budget or config.new_request_budget()

    @property
    def keyless(self) -> bool:
        return not bool(self.config.search_api_key)

    def search(self, query: SearchQuery) -> Sequence[SearchResult]:
        timeout = self.budget.begin_request()
        body = json.dumps(
            {
                "query": query.query,
                "search_depth": "basic",
                "max_results": self.config.max_results_per_query,
                "topic": "general",
                "include_answer": False,
                "include_raw_content": False,
                "include_images": False,
                "include_usage": True,
                "safe_search": True,
            },
            separators=(",", ":"),
        ).encode("utf-8")
        request = Request(
            self.endpoint,
            data=body,
            headers=self._headers(),
            method="POST",
        )
        try:
            payload = self.transport(request, timeout, self.config.max_response_bytes)
        except HTTPError as error:
            retryable = error.code >= 500 or error.code in {429, 434}
            raise ProviderError(
                "tavily",
                f"Tavily search returned HTTP {error.code}",
                retryable=retryable,
            ) from error
        except (URLError, SocketTimeout, TimeoutError, OSError) as error:
            raise ProviderError("tavily", "Tavily search request failed", retryable=True) from error

        if len(payload) > self.config.max_response_bytes:
            raise ProviderError("tavily", "Tavily response exceeded configured size limit")
        try:
            decoded = json.loads(payload)
        except (JSONDecodeError, UnicodeDecodeError, TypeError) as error:
            raise ProviderError("tavily", "Tavily response was not valid JSON") from error
        return self._normalize(decoded, query)

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "deep-search-agents/0.1",
        }
        if self.config.search_api_key:
            headers["Authorization"] = f"Bearer {self.config.search_api_key}"
        else:
            headers["X-Tavily-Access-Mode"] = "keyless"
        return headers

    @staticmethod
    def _normalize(payload: object, query: SearchQuery) -> tuple[SearchResult, ...]:
        if not isinstance(payload, Mapping) or not isinstance(payload.get("results"), list):
            raise ProviderError("tavily", "Tavily response must contain a results list")
        request_metadata = {
            "provider": "tavily",
            "request_id": str(payload.get("request_id", "")),
            "response_time": str(payload.get("response_time", "")),
        }
        usage = payload.get("usage")
        if isinstance(usage, Mapping) and "credits" in usage:
            request_metadata["usage_credits"] = str(usage["credits"])

        normalized: list[SearchResult] = []
        for index, raw in enumerate(payload["results"], start=1):
            if not isinstance(raw, Mapping):
                raise ProviderError("tavily", f"Tavily result {index} was not an object")
            metadata = dict(request_metadata)
            for source_name, target_name in (
                ("score", "tavily_score"),
                ("published_date", "published_date"),
                ("favicon", "favicon"),
                ("id", "tavily_result_id"),
            ):
                if raw.get(source_name) is not None:
                    metadata[target_name] = str(raw[source_name])
            try:
                normalized.append(
                    SearchResult(
                        url=raw.get("url"),
                        title=raw.get("title"),
                        snippet=str(raw.get("content", "")),
                        query_id=query.query_id,
                        rank=index,
                        metadata=metadata,
                    )
                )
            except (TypeError, ValueError, ValidationError) as error:
                raise ProviderError(
                    "tavily", f"Tavily result {index} contained invalid fields"
                ) from error
        return tuple(normalized)


__all__ = ["TavilySearchProvider"]
