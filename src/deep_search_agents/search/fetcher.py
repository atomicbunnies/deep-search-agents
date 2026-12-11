"""Bounded HTTP page retrieval and readable text extraction."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from html.parser import HTMLParser
from socket import timeout as SocketTimeout
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from deep_search_agents.config import AppConfig, RequestBudget
from deep_search_agents.domain import Document, ProviderError, SearchResult, ValidationError


@dataclass(frozen=True)
class PageResponse:
    """Transport-neutral response data used by the fetcher and its tests."""

    body: bytes
    status_code: int = 200
    final_url: str = ""
    content_type: str = "text/html; charset=utf-8"
    headers: Mapping[str, str] = field(default_factory=dict)


Transport = Callable[[Request, float, int], PageResponse]


def _default_transport(request: Request, timeout: float, max_response_bytes: int) -> PageResponse:
    with urlopen(request, timeout=timeout) as response:
        headers = {str(key): str(value) for key, value in response.headers.items()}
        content_type = response.headers.get("Content-Type", "")
        return PageResponse(
            body=response.read(max_response_bytes + 1),
            status_code=response.status,
            final_url=response.geturl(),
            content_type=content_type,
            headers=headers,
        )


class _ReadableTextParser(HTMLParser):
    """Extract visible text and the document title from HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignored_depth = 0
        self._in_title = False
        self._parts: list[str] = []
        self.title_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "noscript", "template"}:
            self._ignored_depth += 1
        elif tag.lower() == "title" and self._ignored_depth == 0:
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"script", "style", "noscript", "template"} and self._ignored_depth:
            self._ignored_depth -= 1
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._ignored_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
        self._parts.append(data)

    @property
    def text(self) -> str:
        return " ".join(" ".join(self._parts).split())

    @property
    def title(self) -> str:
        return " ".join(" ".join(self.title_parts).split())


class HttpPageFetcher:
    """Fetch HTTP(S) pages within configured request and size limits."""

    SUPPORTED_CONTENT_TYPES = frozenset({"text/html", "application/xhtml+xml", "text/plain"})

    def __init__(
        self,
        config: AppConfig,
        *,
        transport: Transport = _default_transport,
        budget: RequestBudget | None = None,
    ) -> None:
        self.config = config
        self.transport = transport
        self.budget = budget or config.new_request_budget()

    def fetch(self, result: SearchResult) -> Document:
        """Fetch a result and return normalized readable document content."""

        timeout = self.budget.begin_request()
        request = Request(
            result.url,
            headers={"Accept": "text/html, application/xhtml+xml, text/plain", "User-Agent": "deep-search-agents"},
            method="GET",
        )
        try:
            response = self.transport(request, timeout, self.config.max_response_bytes)
        except HTTPError as error:
            raise ProviderError(
                "page-fetcher",
                f"page returned HTTP {error.code}",
                retryable=error.code >= 500 or error.code == 429,
            ) from error
        except (URLError, SocketTimeout, TimeoutError, OSError) as error:
            raise ProviderError("page-fetcher", "page request failed", retryable=True) from error

        if len(response.body) > self.config.max_response_bytes:
            raise ProviderError("page-fetcher", "page response exceeded configured size limit")
        content_type, encoding = self._content_type_and_encoding(response.content_type)
        if content_type not in self.SUPPORTED_CONTENT_TYPES:
            raise ProviderError("page-fetcher", f"unsupported page content type: {content_type}")

        final_url = response.final_url or result.url
        try:
            decoded = response.body.decode(encoding, errors="replace")
            text, title = self._extract(decoded, content_type)
            metadata = {
                "requested_url": result.url,
                "final_url": final_url,
                "content_type": content_type,
                "status_code": str(response.status_code),
                "content_length": str(len(response.body)),
                "encoding": encoding,
            }
            return Document(
                final_url,
                text,
                title=title or result.title,
                content_type=content_type,
                metadata=metadata,
            )
        except (LookupError, UnicodeError, ValidationError) as error:
            raise ProviderError("page-fetcher", "page content could not be normalized") from error

    @staticmethod
    def _content_type_and_encoding(content_type_header: str) -> tuple[str, str]:
        pieces = [piece.strip() for piece in content_type_header.split(";")]
        content_type = pieces[0].lower() if pieces and pieces[0] else ""
        encoding = "utf-8"
        for piece in pieces[1:]:
            key, separator, value = piece.partition("=")
            if separator and key.strip().lower() == "charset" and value.strip():
                encoding = value.strip().strip('"')
        return content_type, encoding

    @staticmethod
    def _extract(content: str, content_type: str) -> tuple[str, str]:
        if content_type == "text/plain":
            return " ".join(content.split()), ""
        parser = _ReadableTextParser()
        parser.feed(content)
        parser.close()
        return parser.text, parser.title
