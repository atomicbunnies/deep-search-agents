# Deep Web Search Agents

CMPE 255 group project by the 4 Musketeers: an AI-powered deep research
application that will plan multi-step web searches, gather and verify evidence,
and generate cited reports. The project now includes a dependency-light,
deterministic search, evidence, and citation-backed report pipeline; external
LLM reasoning and live provider credentials remain optional future integrations.

## Local setup

Python 3.10 or newer is required. No API keys or external services are needed
for Phase 0.

```bash
# macOS/Linux
python3 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
# py -m venv .venv
# .venv\\Scripts\\Activate.ps1

python -m pip install -e ".[dev]"
cp .env.example .env
python -m deep_search_agents
```

The application prints a local readiness status. Run the tests with:

```bash
python -m unittest discover -s tests
# or, after installing the development extra:
python -m pytest
```

Run the test commands from the repository root after activating the virtual
environment and completing the editable installation above. The installation
makes the `src/` package importable without setting `PYTHONPATH` manually.

## Project layout

```text
src/deep_search_agents/
  search/       search planning, retrieval, collection, and iterative search
  evidence/     evidence extraction, ranking, gap analysis, and verification
  reporting/    deterministic citation-backed report generation and validation
  evaluation/   future baseline comparison and evaluation
  ui/           local command-line entry point
tests/          smoke tests
```

The deterministic implementation does not claim semantic LLM reasoning,
independent source authority, or factual verification beyond the explicit
evidence states. Live web-provider integrations and the final web interface
remain later-phase work.

See [Configuration](docs/configuration.md) for supported environment variables,
safe local defaults, and secret-handling guidance.
