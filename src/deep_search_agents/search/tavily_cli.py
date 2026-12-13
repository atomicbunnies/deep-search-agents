"""Minimal live Tavily smoke check that never prints credentials."""

from __future__ import annotations

import argparse
import json

from deep_search_agents.config import load_config
from deep_search_agents.domain import SearchQuery
from deep_search_agents.search.tavily import TavilySearchProvider


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run one live Tavily search")
    parser.add_argument("query", help="search query to send")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    config = load_config()
    provider = TavilySearchProvider(config)
    results = provider.search(
        SearchQuery(args.query, "live provider smoke test", query_id="tavily-smoke")
    )
    payload = {
        "keyless": provider.keyless,
        "provider": "tavily",
        "result_count": len(results),
        "results": [
            {"rank": item.rank, "title": item.title, "url": item.url}
            for item in results
        ],
    }
    print(json.dumps(payload, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
