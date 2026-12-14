# Deep Web Search Agents

CMPE 255 group project by the 4 Musketeers: a local research application that
plans bounded searches, retrieves documents, extracts and verifies explicit
evidence states, and generates citation-backed reports. Its deterministic
offline mode needs no API keys or external services. It does not claim that
lexical matching or evidence-state labels establish factual truth.

## Installation

Python 3.10 or newer is required. From the repository root:

### Windows PowerShell

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

### macOS/Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

The package has no required runtime dependencies. The `dev` extra installs
pytest. Do not commit `.env` or credentials; the application does not
automatically load `.env` files.

## Run locally

The package CLI is a readiness/status smoke check, not the research interface:

```powershell
python -m deep_search_agents --status
```

Launch the deterministic offline website:

```powershell
deep-search-web
```

Open `http://127.0.0.1:8000`, submit a question, and inspect the report,
citations, evidence, and run status. The demo uses frozen synthetic sources;
it does not fetch the live web.

For Bash shells, the same console command is:

```bash
deep-search-web
```

See [the web-interface guide](docs/web-interface.md) for the API, demo
limitations, and optional live mode.

## Optional live providers

Live Tavily retrieval is separate from report generation. In Windows
PowerShell, set the provider and, if available, its key in the current shell:

```powershell
$env:SEARCH_PROVIDER = "tavily"
# Optional in development; use a locally managed secret, never a committed value.
$env:SEARCH_API_KEY = "<your local Tavily key>"
deep-search-web --mode live
```

Tavily supports documented keyless development access, subject to its limits.
Production requires a configured search key. The live path makes external
requests; it was not used for this audit/validation.

The optional Gemini report adapter requires the `gemini` extra and explicit
configuration. Tests inject a mock client and make no Gemini calls:

```powershell
python -m pip install -e ".[dev,gemini]"
$env:MODEL_PROVIDER = "gemini"
$env:MODEL_NAME = "<supported model identifier>"
$env:MODEL_API_KEY = "<your local model key>"
deep-search-web --mode live
```

Gemini inference is not model training, and ordinary Gemini generation is not
live search. See [configuration](docs/configuration.md) before enabling a
provider.

## Tests

Run from the repository root with the development environment active:

```powershell
pytest -q
python -m unittest discover -s tests
```

The default test suite uses deterministic fixtures and injected transports; it
does not require API keys or network access.

## Evaluation

Run the deterministic baseline/iterative comparison:

```powershell
deep-search-evaluate --output-dir evaluation_results
```

The command writes JSON results, a CSV table, an analysis summary, and an SVG
chart. The protocol and interpretation limits are documented in
[docs/evaluation.md](docs/evaluation.md). A run performed for M9 is preserved
in [`artifacts/m9/offline-evaluation-b3e0035`](artifacts/m9/offline-evaluation-b3e0035/summary.md).

### Recorded offline sample

The preserved run used the five-case, project-authored synthetic dataset and
four M8 configurations (20 case-system records). All 20 completed. Macro
retrieval coverage was 0.600 for one-shot and 0.900 for iterative; citation
completeness and source-link correctness were 1.000 for both. These are
descriptive measurements of the frozen offline corpus, not evidence of
real-world accuracy or superiority. See the [complete summary](artifacts/m9/offline-evaluation-b3e0035/summary.md)
and [machine-readable results](artifacts/m9/offline-evaluation-b3e0035/results.json).

## Architecture and limitations

```text
Question → deterministic planner → bounded search/retrieval
         → evidence analysis → bounded evidence selection
         → cited report + validation → local web/API or offline evaluation
```

The M8 evaluation separately compares one-shot and bounded iterative
configurations. The current web demo and live composition use a one-round
coordinator; evidence analysis is not run between iterative search rounds.

The local website runs in process memory using the standard-library WSGI server;
it is not a hardened public deployment. The default report generator is
deterministic and labels evidence states. The optional Gemini adapter is
replaceable and does not independently verify truth. The evaluation corpus is
small and synthetic; no component is trained or retrained by the evaluation.
Cloud deployment and human-reviewed evaluation results are not included.

See [CRISP-DM methodology](docs/crisp-dm.md) and the
[M9 integration handoff](docs/m9-integration-handoff.md) for verified project
state, measured commands, pending responsibilities, and submission checklist.

## Project layout

```text
src/deep_search_agents/
  search/       search planning, retrieval, collection, and iterative search
  evidence/     evidence extraction, ranking, gap analysis, and verification
  reporting/    deterministic and optional Gemini reports, validation
  evaluation/  baseline comparison, metrics, and evaluation artifacts
  ui/           command-line and local web application entry points
tests/          unit and deterministic integration tests
docs/           configuration, architecture, evaluation, and handoff guides
```
