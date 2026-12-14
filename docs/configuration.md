# Configuration

The application reads configuration from environment variables. The local
defaults use no external providers and require no API keys, so tests can run
without network access or credentials.

`.env.example` is a safe template. Copy it to `.env` for reference, but do not
commit `.env` or real credentials. The application process must receive the
values through its environment; use the shell, process manager, or development
tooling to export them.

For the repository-root `.env` file on macOS/Linux, export it into the current
shell before launching the application:

```bash
set -a
source .env
set +a
```

The project does not automatically parse `.env`. The file is ignored by Git;
keep its permissions restricted and never place real secrets in `.env.example`.

## Supported variables

| Variable | Default | Description |
| --- | --- | --- |
| `APP_ENV` | `development` | `development`, `test`, or `production` |
| `SEARCH_PROVIDER` | `local` | Search provider identifier |
| `MODEL_PROVIDER` | `local` | Model provider identifier |
| `MODEL_NAME` | `local` | Model identifier passed to future model integrations |
| `SEARCH_API_KEY` | unset | Secret for a non-local search provider |
| `MODEL_API_KEY` | unset | Secret for a non-local model provider |
| `REQUEST_TIMEOUT_SECONDS` | `10` | Positive request timeout |
| `MAX_REQUESTS` | `20` | Positive per-run request limit |
| `MAX_RESULTS_PER_QUERY` | `10` | Positive result limit per query |
| `MAX_RESPONSE_BYTES` | `1000000` | Positive response-size limit |
| `STORAGE_PATH` | `.deep_search_runs` | Local run-storage path for future components |

For Gemini model inference, use `MODEL_PROVIDER=gemini`, a currently supported
Gemini model identifier in `MODEL_NAME`, and set both `GEMINI_API_KEY` (Google
SDK convention) and `MODEL_API_KEY` (this application's provider-neutral
configuration) to the local secret. This configures model inference only.
Google Search grounding must not be represented as enabled by an ordinary
Gemini model call. This repository uses Tavily as the independent live search
provider. In development, `SEARCH_PROVIDER=tavily` may use Tavily's rate-limited
keyless access; set `SEARCH_API_KEY` for the account allowance and always for
production.

Non-local providers require the matching API key, except Tavily's explicitly
supported keyless development mode. Production configuration requires non-local
search and model providers, each with its matching key.
Invalid values produce a `ConfigurationError` naming the relevant variable;
secret values are never included in that error.

Use `load_config()` from `deep_search_agents.config` at the application
boundary. Use `AppConfig.to_safe_dict()` for diagnostics: it reports whether a
secret is configured but never returns the secret itself.

Before a provider starts a request, call `AppConfig.new_request_budget()` and
then `RequestBudget.begin_request()`. The budget enforces the maximum request
count and reports the remaining timeout for the provider's request. It checks
the elapsed timeout between requests; the eventual provider implementation must
pass that remaining value to its network client.
