"""Launch the local M7 web application."""

from __future__ import annotations

import argparse
from wsgiref.simple_server import make_server

from deep_search_agents.config import load_config
from deep_search_agents.ui.demo import DemoResearchWorkflow
from deep_search_agents.ui.live import TavilyResearchWorkflow
from deep_search_agents.ui.service import RunService
from deep_search_agents.ui.web import create_app


def _port(value: str) -> int:
    try:
        port = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("port must be an integer") from error
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the Deep Search Agents web demo")
    parser.add_argument("--host", default="127.0.0.1", help="bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=_port, default=8000, help="bind port (default: 8000)")
    parser.add_argument(
        "--mode",
        choices=("demo", "live"),
        default="demo",
        help="demo uses frozen sources; live uses configured Tavily search",
    )
    parser.add_argument(
        "--sync",
        action="store_true",
        help="execute requests inline for debugging; the default uses a background worker",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.mode == "live":
        workflow = TavilyResearchWorkflow(load_config())
        health_mode = "tavily-live"
    else:
        workflow = DemoResearchWorkflow()
        health_mode = "deterministic-local"
    service = RunService(workflow, synchronous=args.sync)
    app = create_app(
        service,
        mode=health_mode,
        report_generation="evidence-preview",
    )
    with make_server(args.host, args.port, app) as server:
        print(f"Deep Search Agents web demo: http://{args.host}:{args.port}")
        if args.mode == "live":
            key_mode = "configured API key" if load_config().search_api_key else "keyless access"
            print(f"Mode: live Tavily search ({key_mode})")
            print("Report generation: deterministic evidence preview; M6 synthesis pending")
        else:
            print("Mode: deterministic local fixtures; no API keys or network calls")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nWeb demo stopped.")


if __name__ == "__main__":
    main()
