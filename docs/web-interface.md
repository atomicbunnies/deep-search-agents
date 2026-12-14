# M7 web interface

M7 provides a dependency-free local website and JSON API for submitting research questions, observing run status, and inspecting reports, citations, evidence, uncertainty, partial results, and failures.

## Launch the deterministic demo

From a clean checkout with Python 3.10 or newer:

```bash
python -m pip install -e ".[dev]"
deep-search-web
```

Open `http://127.0.0.1:8000`. The demo requires no API keys and makes no network requests during research runs. It uses frozen synthetic sources so first-time evaluators see a repeatable question-to-report workflow.

For live Tavily retrieval, export `.env` and run:

```bash
set -a
source .env
set +a
deep-search-web --mode live
```

`--mode live` uses `TavilySearchProvider` and the existing page fetcher. In
development it works with Tavily's rate-limited keyless access. Set
`SEARCH_API_KEY` for the free account allowance; production rejects keyless
configuration.

Without an editable installation:

```bash
PYTHONPATH=src python -m deep_search_agents.ui.web_cli --host 127.0.0.1 --port 8000
```

Launch parameters:

| Parameter | Default | Meaning |
|---|---:|---|
| `--host` | `127.0.0.1` | Interface to bind. Keep the loopback default unless network exposure is intentional. |
| `--port` | `8000` | TCP port from 1–65535. |
| `--mode` | `demo` | `demo` uses frozen sources; `live` uses Tavily search and fetched web pages. |
| `--sync` | off | Run work inline for debugging. Default background execution exposes pending/running status. |

## User workflow

1. Enter a question between 3 and 1,000 normalized characters.
2. The browser submits it to `POST /api/runs` and receives a run ID.
3. The default asynchronous service executes the workflow in a background thread.
4. The browser polls `GET /api/runs/{run_id}` and displays its stage and progress.
5. On completion, the UI renders report text, inline jumps to citations, external source links, source metadata, extracted passages, conflicts, and unresolved questions.
6. Report sections are rendered in bounded chunks. The ten highest-ranked evidence passages appear first; remaining passages are grouped into collapsed source accordions and added to the DOM in chunks only when opened.
7. Empty, partial, invalid, missing-run, and failed states remain visible with user-facing explanations.

The UI creates untrusted text with DOM `textContent`; report, source, and question data are not inserted as HTML.

## API contract

### `POST /api/runs`

Request:

```json
{"question":"Why does source diversity matter?"}
```

Returns `202 Accepted` with a run snapshot. Invalid JSON or invalid questions return `400` with a structured `error` containing `code`, `message`, and, for field validation, `field`.

### `GET /api/runs/{run_id}`

Returns `200` with:

- `run_id`, normalized `question`, `status`, `stage`, and numeric `progress`;
- `result`, serialized through the shared `ResearchRun` domain model when partial or complete;
- `error`, when execution fails.

Unknown IDs return `404`. Status values are `pending`, `running`, `completed`, and `failed`.

### `GET /api/health`

Reports whether the local process is ready, identifies retrieval mode, and exposes
`report_generation`. The current value is `evidence-preview`; M6 should change it
to `model-synthesis` only after the production generator and citation validator
are actually wired. It is a process check, not proof that external providers are
configured.

## Architecture boundary

```text
Browser UI
    ↓ JSON/HTTP
WebApplication (WSGI routes + static assets)
    ↓
RunService (validation, run IDs, lifecycle, safe errors)
    ↓
FullResearchWorkflow
    ├── Planner
    ├── ResearchExecutor (coordinator or iterative agent)
    ├── EvidenceAnalyzer
    ├── CitationBuilder
    ├── ReportGenerator        ← M6 implementation
    └── ReportValidator        ← M6-2 implementation
```

The web layer consumes only application/domain records. It does not import a search vendor, model SDK, or M6 implementation. `FullResearchWorkflow` is the production composition boundary.

## Exact M6 integration

M6 does **not** connect automatically. Its teammate should provide:

1. a `ReportGenerator` whose `generate(question, evidence, citations)` returns the shared `ResearchReport` model (or coordinate a shared-model update before merging);
2. a citation builder if M6 owns citation construction, or the documented citation input requirements;
3. a validator callable that accepts the generated report and raises a structured exception on broken citations;
4. deterministic fixtures/tests for empty, conflicting, incomplete, and normal reports;
5. any model/provider configuration names, while keeping secrets out of returned errors.

After M6 merges, the integration owner must:

1. build one `FullResearchWorkflow` with the production planner/executor/analyzer and M6 generator/validator;
2. pass that workflow to `RunService` in the production composition root instead of `DemoResearchWorkflow`;
3. inject the same generator and validator into M8's one-shot and iterative configurations;
4. run the complete tests, web workflow, and M8 evaluation;
5. confirm citation IDs in report content resolve to `report.citations` and that invalid reports fail visibly.

No M6-specific environment variable is required by M7 itself. If M6 uses a non-local model, existing `MODEL_PROVIDER`, `MODEL_NAME`, and `MODEL_API_KEY` configuration applies. Live search uses `SEARCH_PROVIDER=tavily` and optional development `SEARCH_API_KEY`. The repository now includes Tavily live-provider construction. M6 must still replace the temporary deterministic report generator in `TavilyResearchWorkflow` before the live path should be presented as final report synthesis.

## Demo limitations and fallback behavior

- `DemoResearchWorkflow` retrieves three frozen synthetic pages for any valid question. It exercises planning, retrieval, evidence extraction, reporting, citations, and rendering, but does not research the live web.
- `DemoReportGenerator` formats extracted passages and does not claim M6-quality synthesis or factual verification.
- Live Tavily mode is explicitly labeled as an evidence preview until M6 is wired. Long preview reports and passages are initially bounded in the browser, and additional evidence is grouped by source and progressively rendered.
- Runs live in process memory and disappear when the server restarts. This is appropriate for the deterministic demonstration, not durable multi-user deployment.
- The standard-library WSGI server is a local development server. It is not hardened or scaled for public production traffic.
- Unexpected exceptions are converted to safe errors; provider details and secrets are not returned to the browser.
- A failed run may retain a partial `ResearchRun`, allowing the UI to display available evidence alongside the error.

The reproducible fallback is always the local deterministic command above.

## Deployment decision

Cloud deployment is not implemented in M7 because the repository has no selected hosting platform, durable run store, production WSGI server, or concrete live provider composition. M9 can package the process after those decisions. A valid deployment must add HTTPS, production serving, persistent or bounded run storage, concurrency/rate controls, secret injection, health monitoring, and an end-to-end smoke run. Access to a pretrained model API is neither model training nor application deployment.

## Tests

`tests/test_web_service.py` covers validation, asynchronous observable state, completion, and safe failures. `tests/test_web_app.py` exercises the WSGI routes and complete offline question-to-cited-report path, including static UI assets, malformed requests, missing runs, and health state. Tests require no network or credentials.
