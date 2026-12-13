# Deep Web Search Agents

CMPE 255 group project by the 4 Musketeers: an AI-powered deep research
application that will plan multi-step web searches, gather and verify evidence,
and generate cited reports. Phase 0 provides the dependency-light project
foundation only; search and analysis behavior will be added in later phases.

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

Run the deterministic baseline-versus-agent evaluation with:

```bash
deep-search-evaluate --output-dir evaluation_results
```

The runner emits machine-readable results, a comparison CSV, an analysis
summary, and an SVG metric chart. See [M8 evaluation protocol](docs/evaluation.md)
for metric definitions, data provenance, holdout policy, ablation and
sensitivity configurations, limitations, and the M6 integration boundary.

Launch the deterministic local website with:

```bash
deep-search-web
```

Then open `http://127.0.0.1:8000`. The local demo accepts a question, exposes
observable run progress, and renders a cited report with source and evidence
views without network access or API keys. See the [M7 web interface](docs/web-interface.md)
for the API contract, architecture, configuration, limitations, and exact M6
integration steps.

To use live Tavily retrieval, export the repository-root `.env` and select
live mode:

```bash
set -a
source .env
set +a
deep-search-web --mode live
```

Development mode supports Tavily's rate-limited keyless access. Add a Tavily
key as `SEARCH_API_KEY` for the free monthly allowance or before production.

Run the test commands from the repository root after activating the virtual
environment and completing the editable installation above. The installation
makes the `src/` package importable without setting `PYTHONPATH` manually.

## Project layout

```text
src/deep_search_agents/
  search/       future search planning and retrieval
  evidence/     future evidence analysis and verification
  evaluation/   baseline comparison, metrics, and evaluation artifacts
  ui/           command-line and local web application entry points
tests/          smoke tests
```

The project remains dependency-light and supports deterministic offline
evaluation. Live provider and production report integration still require the
corresponding configuration and milestone components.

See [Configuration](docs/configuration.md) for supported environment variables,
safe local defaults, and secret-handling guidance.
