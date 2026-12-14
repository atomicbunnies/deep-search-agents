# Configuration

The application reads configuration from environment variables. The local
defaults use no external providers and require no API keys, so tests can run
without network access or credentials.

`.env.example` is a safe template. Copy it to `.env` for reference, but do not
commit `.env` or real credentials. The application process must receive the
values through its environment; use the shell, process manager, or development
tooling to export them.

The application does not automatically load `.env`. On macOS/Linux, you can
export a repository-root `.env` into the current shell:

```bash
set -a
source .env
set +a
```

In Windows PowerShell, set the needed variables directly in the current
process, or use a local secret manager:

```powershell
$env:SEARCH_PROVIDER = "tavily"
# Optional in development; never commit a real key.
$env:SEARCH_API_KEY = "<your local Tavily key>"
deep-search-web --mode live
```

`.env` is ignored by Git; keep it private and never place real secrets in
`.env.example`.

## Supported variables

| Variable | Default | Description |
| --- | --- | --- |
| `APP_ENV` | `development` | `development`, `test`, or `production` |
| `SEARCH_PROVIDER` | `local` | Search provider identifier |
| `MODEL_PROVIDER` | `local` | Model provider identifier |
| `MODEL_NAME` | `local` | Model identifier passed to the configured report provider |
| `SEARCH_API_KEY` | unset | Secret for a non-local search provider |
| `MODEL_API_KEY` | unset | Secret for a non-local model provider |
| `REQUEST_TIMEOUT_SECONDS` | `10` | Positive Tavily and page-retrieval request timeout |
| `MODEL_TIMEOUT_SECONDS` | `120` | Positive model report-generation request timeout |
| `MAX_REQUESTS` | `20` | Positive per-run request limit |
| `MAX_RESULTS_PER_QUERY` | `10` | Positive result limit per query |
| `MAX_RESPONSE_BYTES` | `1000000` | Positive response-size limit |
| `STORAGE_PATH` | `.deep_search_runs` | Configured local run-storage path; web run state is currently in memory |

For Gemini inference, install the optional `gemini` extra, set
`MODEL_PROVIDER=gemini` and a supported model identifier in `MODEL_NAME`, then
provide `MODEL_API_KEY` or `GEMINI_API_KEY` in the process environment. This
configures inference only. An ordinary Gemini call does not enable Google
Search grounding; this repository uses Tavily as its independent live search
provider. In development, `SEARCH_PROVIDER=tavily` may use documented
rate-limited keyless access; configure `SEARCH_API_KEY` for account access and
always in production.

Non-local providers require the matching API key, except Tavily's explicitly
supported keyless development mode. Production configuration requires non-local
search and model providers, each with its matching key.
Invalid values produce a `ConfigurationError` naming the relevant variable;
secret values are never included in that error.

Use `load_config()` from `deep_search_agents.config` at the application
boundary. Use `AppConfig.to_safe_dict()` for diagnostics: it reports whether a
secret is configured but never returns the secret itself. The current web
service keeps run state in process memory; `STORAGE_PATH` is not a durable web
run store.

Before a provider starts a request, call `AppConfig.new_request_budget()` and
then `RequestBudget.begin_request()`. The budget enforces the maximum request
count and reports the remaining timeout for the provider's request. It checks
the elapsed timeout between requests, and provider clients receive the
remaining timeout. The Gemini adapter uses `MODEL_TIMEOUT_SECONDS` for its
bounded model request and disables SDK retries beyond the single configured
attempt; `REQUEST_TIMEOUT_SECONDS` remains the search and page-fetch timeout.
