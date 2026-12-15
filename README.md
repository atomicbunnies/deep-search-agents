# Deep Web Search Agents

CMPE 255 Data Mining group project by the 4 Musketeers. Deep Web Search Agents
is a bounded research application that decomposes a question, plans searches,
retrieves web pages, extracts and ranks evidence, preserves provenance and
conflicts, and produces citation-backed reports through a local web interface.

The repository has two execution modes:

- **Demo Mode** is deterministic, offline, and requires no API keys.
- **Live Mode** uses Tavily for web retrieval and optionally Gemini for concise
  report synthesis. Live Mode makes external requests and may incur provider
  quota or cost.

The system does not claim that lexical matching, evidence labels, or citation
linkage independently establish factual truth.

## Architecture and workflow

```text
Question
  → question decomposition and search planning
  → bounded search and page retrieval
  → evidence extraction, ranking, deduplication, and verification
  → bounded, source-diverse evidence selection
  → citation-backed report generation and validation
  → web/API result with sources, evidence, uncertainty, and limitations
```

The application uses replaceable domain contracts. The local path uses a
deterministic planner, analyzer, report generator, and validator. Live mode
uses the same application workflow with `TavilySearchProvider`, the bounded
page fetcher, and the configured M6 report generator. Gemini receives selected
evidence only; the complete evidence inventory remains in the `ResearchRun`
for traceability.

## Prerequisites and installation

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

The base package has no required runtime dependencies. The `dev` extra
installs pytest. Install the optional Gemini client only when Live Mode report
synthesis is needed:

```bash
python -m pip install -e ".[dev,gemini]"
```

The declared Gemini extra installs `google-genai`. No API key is needed for
Demo Mode or the offline test/evaluation suite.

## Local environment and API keys

Create a private environment file from the safe template:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit `.env` locally. Keep real values private and never commit the file.
The application does **not** automatically parse `.env` files.

For Bash, export the file into the current process before launching:

```bash
set -a
source .env
set +a
```

For PowerShell, set the same variables in the current process, for example:

```powershell
$env:APP_ENV = "development"
$env:SEARCH_PROVIDER = "tavily"
$env:SEARCH_API_KEY = "<your Tavily key>"
$env:MODEL_PROVIDER = "gemini"
$env:MODEL_NAME = "gemini-3.8-flash"
$env:GEMINI_API_KEY = "<your Gemini key>"
```

Create a Tavily key through the [Tavily API key instructions](https://help.tavily.com/articles/9170796666-how-can-i-create-an-api-key).
Create a Gemini key through [Google AI Studio](https://aistudio.google.com/docs/get-started).
Do not paste keys into source files, README examples, Issues, logs, or
screenshots.

Important variables:

| Variable | Local/default value | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | Runtime environment; use `production` only with required provider keys. |
| `SEARCH_PROVIDER` | `local` | `local` for fixtures or `tavily` for live search. |
| `SEARCH_API_KEY` | unset | Tavily key; development keyless access may be rate-limited. |
| `MODEL_PROVIDER` | `local` | `local` deterministic reports or `gemini` synthesis. |
| `MODEL_NAME` | `local` | Provider model identifier; `gemini-3.8-flash` is the documented example. |
| `GEMINI_API_KEY` / `MODEL_API_KEY` | unset | Gemini credential; either name is accepted for model configuration. |
| `REQUEST_TIMEOUT_SECONDS` | `10` | Tavily and page-retrieval request timeout. |
| `MODEL_TIMEOUT_SECONDS` | `120` | Gemini report-generation request timeout. |
| `MAX_REQUESTS` | `20` | Per-run request budget. |
| `MAX_RESULTS_PER_QUERY` | `10` | Search result limit. |
| `MAX_RESPONSE_BYTES` | `1000000` | Response-size limit. |

See [configuration.md](docs/configuration.md) for all supported variables,
production validation, secret redaction, and request-budget behavior.

## Demo Mode: deterministic local website

Demo Mode uses frozen synthetic sources and makes no external requests:

```bash
deep-search-web --mode demo
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) and enter a question such
as:

> Why should evidence-backed reports expose limitations?

The browser submits the question, observes run progress, and displays the
report, citations, source metadata, evidence passages, conflicts, unresolved
questions, and failure states. Use `--sync` for local debugging:

```bash
deep-search-web --host 127.0.0.1 --port 8000 --mode demo --sync
```

The package status command is only a readiness check, not the research UI:

```bash
python -m deep_search_agents --status
```

See [web-interface.md](docs/web-interface.md) for the API contract and UI
behavior.

## Live Mode: Tavily plus Gemini

After installing the `gemini` extra and exporting the configured environment:

```bash
deep-search-web --mode live
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000) and submit a research
question. Live Mode uses Tavily for search and page retrieval. When
`MODEL_PROVIDER=gemini`, the bounded selected evidence is sent to Gemini using
structured JSON output; citations are validated against retained evidence and
source provenance before the report is returned.

To inspect provider retrieval without launching the website:

```bash
deep-search-tavily-smoke "latest developments in retrieval-augmented research agents"
```

These commands can consume provider quota. The repository's automated tests do
not run them and do not require live credentials.

## Tests and reproducible evaluation

Run the complete offline verification suite from an activated environment:

```bash
pytest -q
python -m unittest discover -s tests
python -m compileall -q src tests
git diff --check
```

The tests use deterministic fixtures, fake providers, injected transports, and
mocked Gemini clients. They do not make Tavily or Gemini requests.

Run the M8 baseline/iterative evaluation:

```bash
deep-search-evaluate \
  --dataset evaluation_data/v1/cases.json \
  --output-dir evaluation_results
```

Without the console script:

```bash
PYTHONPATH=src python -m deep_search_agents.evaluation.cli \
  --dataset evaluation_data/v1/cases.json \
  --output-dir evaluation_results
```

The command produces `results.json`, `results.csv`, `summary.md`, and
`metrics.svg`. The versioned input is a five-case, project-authored synthetic
corpus with three development cases and two holdout cases. The four
configurations are one-shot, iterative, no-iteration ablation, and page-limit
sensitivity.

The recorded M9 run contains 20 completed case-system records. Its macro
retrieval coverage is 0.600 for one-shot and 0.900 for iterative; citation
completeness and source-link correctness are 1.000 for both. These are
descriptive measurements of the frozen offline corpus, not evidence of
real-world accuracy or superiority.

- [Evaluation protocol and metric definitions](docs/evaluation.md)
- [Recorded summary](artifacts/m9/offline-evaluation-b3e0035/summary.md)
- [Recorded machine-readable results](artifacts/m9/offline-evaluation-b3e0035/results.json)
- [Recorded metric visualization](artifacts/m9/offline-evaluation-b3e0035/metrics.svg)
- [Versioned evaluation dataset](evaluation_data/v1/cases.json)

## Final Project Deliverables

- [Final project report](artifacts/final/deep-search-agents-final-report.pdf)
- [Presentation slides](artifacts/final/deep-search-agents-final-presentation.pptx)
- [Final Presentation & Live Demo (YouTube)](https://youtu.be/PmSVQo7oswg)

## Technical documentation

- [CRISP-DM methodology](docs/crisp-dm.md)
- [Configuration and secrets](docs/configuration.md)
- [Web interface and API](docs/web-interface.md)
- [Tavily provider](docs/tavily-search.md)
- [Research decomposition](docs/research-decomposition.md)
- [Search planning](docs/search-planning.md)
- [Iterative search agent](docs/iterative-search-agent.md)
- [Evidence models](docs/evidence-models.md), [ranking](docs/evidence-ranking.md), and [verification](docs/evidence-verification.md)
- [Report generation](docs/report-generation.md)
- [M9 integration handoff and limitations](docs/m9-integration-handoff.md)

## Limitations and known gaps

- Demo Mode uses synthetic frozen sources; it is not live web research.
- Live Tavily and Gemini behavior depends on credentials, provider quotas,
  network access, model availability, and external service responses.
- The default local report generator is deterministic. Gemini is optional and
  does not independently verify factual truth.
- Evidence labels and citation correctness represent provenance and explicit
  evidence states, not semantic entailment or factual authority.
- The offline evaluation corpus is small and synthetic. Human review,
  repeated live measurements, and uncertainty analysis are separate work.
- The current web server is a local standard-library WSGI development server,
  stores runs in process memory, and is not a hardened cloud deployment.
- The evaluation describes inference-time workflows; no project model is
  trained or retrained. A pretrained model API call is not model training.
- Cloud deployment is not implemented. The reproducible fallback is the local
  deterministic website and offline evaluation command.
