# Historical M6 merge and integration prompt (superseded)

> **Do not execute this handoff.** It was written before M6 was merged. M6 PR
> #42 and the M7/M8 composition are present in `main` at
> `b3e00355ff9cf4ea4aa550ced0db7d86e878a66a`. The instructions below are kept
> only as project history; their merge, branch-ref, and integration status
> statements are not current. Use the README and M9 handoff for current
> project state.

Original pre-merge instructions follow for historical reference.

```text
You are integrating Milestone 6 (report generation and citation validation) into the Deep Search Agents repository after M7 and M8 were implemented.

Repository: https://github.com/atomicbunnies/deep-search-agents
M7/M8 integration ref: <M7_M8_BRANCH_OR_COMMIT>
M6 ref: <M6_BRANCH_OR_COMMIT>

Goal
Merge M6 without removing or bypassing M7/M8. Wire M6's real report generator and citation validator into the web workflow and both M8 comparison workflows. Preserve deterministic no-network tests and the local demo fallback.

Safety and merge procedure
1. Inspect `git status`, branches, recent log, open conflicts, and all files changed by both refs. Do not overwrite uncommitted work.
2. Start from the latest verified integration ref containing M0-M5 plus M7/M8. Merge or cherry-pick M6 normally; do not use destructive reset/checkout commands.
3. Resolve conflicts by preserving the shared domain contracts and both milestones' behavior. Do not create a second incompatible report schema.
4. If `<M7_M8_BRANCH_OR_COMMIT>` is unavailable, stop and ask for the correct published ref. Do not reconstruct it from this prompt.

Read before editing
- `src/deep_search_agents/domain/models.py`
- `src/deep_search_agents/domain/contracts.py`
- `src/deep_search_agents/ui/workflow.py`
- `src/deep_search_agents/ui/demo.py`
- `src/deep_search_agents/ui/web_cli.py`
- `src/deep_search_agents/ui/live.py`
- `src/deep_search_agents/search/tavily.py`
- `src/deep_search_agents/evaluation/baseline.py`
- `src/deep_search_agents/evaluation/demo.py`
- `src/deep_search_agents/evaluation/metrics.py`
- `docs/web-interface.md`
- `docs/evaluation.md`
- all M6 implementation, docs, and tests

Required M6 public behavior
1. Provide a concrete `ReportGenerator` compatible with:
   `generate(question: ResearchQuestion, evidence: Sequence[Evidence], citations: Sequence[Citation]) -> ResearchReport`.
2. Use the shared `ResearchReport`, `Citation`, `Evidence`, `ResearchQuestion`, and verification records. If M6 legitimately extends `ResearchReport`, update serialization/backward compatibility and every consumer/test together; do not invent an unrelated UI-only or evaluation-only schema.
3. Provide citation construction or a documented citation-builder callable compatible with:
   `(run: ResearchRun, evidence: Sequence[Evidence]) -> Sequence[Citation]`.
4. Provide a citation/report validator callable. It must reject missing citation IDs, broken evidence-to-source references, duplicate/conflicting bibliography entries, and invalid source links with structured safe errors.
5. Preserve multiple citations for one claim, conflicting evidence, limitations, unresolved questions, insufficient-evidence output, and deterministic serialization.
6. Never fabricate claims, sources, citations, or verification states.

Live-scale evidence requirement
1. A real Tavily run produced four sources and 2,910 candidate passages because retained evidence can include long article text, navigation, tables of contents, and references. Do not concatenate the full inventory or send it all to Gemini.
2. Add a deterministic bounded selection stage before model generation. Retain the complete evidence inventory in `ResearchRun`, but select a source-diverse model context of roughly 20-40 passages, no more than roughly 5-8 per source, and enforce an explicit character or token budget.
3. Filter obvious boilerplate and low-relevance passages while retaining contradicting evidence and deterministic tie ordering.
4. Generate a concise natural-language answer, normally about 500-900 words, with limitations and inline citations drawn only from the supplied inventory. Never present concatenated passages as synthesis.
5. Add tests proving large inventories are bounded for the model without losing the full traceability record, boilerplate does not dominate selection, contradictions survive, and insufficient evidence produces an explicit safe result.

Web/M7 wiring
1. Use `FullResearchWorkflow` from `src/deep_search_agents/ui/workflow.py` as the composition boundary:
   - planner
   - coordinator or `IterativeSearchAgent` executor
   - evidence analyzer
   - M6 report generator
   - shared citation builder
   - M6 report validator
2. Add a production workflow/bootstrap factory rather than importing providers inside `web.py` or `service.py`.
3. Keep `DemoResearchWorkflow` as the no-key deterministic fallback. The production path should replace `DemoReportGenerator`, not delete the demo.
4. Make the mode explicit through a CLI argument or validated configuration (for example `--mode demo|production`). Do not silently claim live mode while using fixtures.
5. The M7 health response currently reports `report_generation=evidence-preview`. Change it to `model-synthesis` only when the real M6 generator and validator are active.
6. The existing UI must continue to render:
   - report content;
   - inline citation IDs that resolve to `report.citations`;
   - clickable source URLs and source metadata;
   - evidence statuses;
   - contradicting evidence and unresolved questions;
   - loading, partial, empty, validation-error, and failure states.
7. Broken M6 validation must result in a visible failed run with a safe structured error, not a completed report.

M8 wiring
1. Inject the exact same M6 generator, citation builder, and validator into `OneShotBaseline`.
2. Inject those same components into the iterative/candidate workflow. Do not compare M6 reports on one side with `FixtureReportGenerator` on the other.
3. Preserve `FixtureReportGenerator` only for deterministic isolated tests/demo fixtures if needed, and label those results as offline fixtures.
4. Rerun baseline, iterative, no-iteration ablation, and page-limit sensitivity on identical cases.
5. Confirm citation metrics become measured values only when a validated report exists; unavailable inputs remain JSON `null`, not zero.
6. Preserve failed/incomplete result records and do not claim superiority from fixture data.

Gemini model integration
1. The local `.env` convention is:
   - `MODEL_PROVIDER=gemini`
   - `MODEL_NAME=gemini-3.8-flash`
   - `GEMINI_API_KEY=<local secret>`
   - `MODEL_API_KEY` may mirror `GEMINI_API_KEY` for the existing `AppConfig` contract.
2. Never commit `.env`, log keys, return keys in API errors, or put a real key in `.env.example`.
3. If M6 uses Gemini, implement a replaceable Gemini adapter with an injected client and model name. Keep network calls out of domain models and deterministic tests.
4. Use Google's supported `google-genai` SDK/Interactions API for new code. Add it as a clearly documented dependency or optional extra.
5. Require structured output and validate it against the supplied evidence/citation inventory before constructing `ResearchReport`.
6. Add mocked-client tests for normal, empty, conflicting, malformed-model-output, timeout/quota, and invalid-citation cases. Tests must not call Gemini.
7. Gemini inference and live web search are separate. Do not label ordinary Gemini generation as live search.
8. Current Gemini 3+ Google Search grounding is unavailable on the API free tier. The repository now uses `TavilySearchProvider` for independent live retrieval; do not replace it with ordinary Gemini generation.
9. `TavilyResearchWorkflow` currently uses `DemoReportGenerator`. Replace only that report component with M6 generation/validation while preserving Tavily retrieval and deterministic demo mode.

Configuration and launch
1. The project currently reads process environment variables; `.env` is not automatically loaded. Document:
   `set -a; source .env; set +a`
   before launch, or deliberately add a safe dotenv loader and test it.
2. Validate provider/model names and missing credentials at startup with safe messages.
3. Production configuration must not fall back silently to demo/local providers.
4. Document the exact web and evaluation commands after wiring.
5. Preserve `SEARCH_PROVIDER=tavily`. Development may use documented Tavily keyless mode; production must require `SEARCH_API_KEY`.

Tests and acceptance checks
1. Run the complete existing suite first to establish the baseline (M7/M8 plus Tavily integration have 100 passing tests before M6 wiring).
2. Add M6 unit tests plus integration tests proving:
   - one question flows through M7 to a validated cited M6 report;
   - every inline report citation resolves to `report.citations`;
   - every citation resolves to retained evidence/source provenance;
   - invalid citations fail visibly;
   - baseline and iterative M8 workflows use the same M6 components;
   - deterministic tests need no network or keys.
3. Run `pytest -q`, `git diff --check`, the deterministic web HTTP smoke test, and the M8 evaluation command.
4. If credentials are available, make at most one explicitly authorized Gemini smoke call and record model/configuration without recording the key. Do not make live calls during tests.
5. Report exact files changed, test counts, remaining live-provider/deployment gaps, and any schema migration instructions.

Definition of done
- M6 report generation and validation are merged.
- M7 production composition uses M6 while demo mode remains reproducible.
- M8 baseline and agent use identical M6 report/citation components.
- Citation failures are observable and cannot be scored as successful.
- All tests pass without external services.
- Gemini is optional/replaceable and secrets remain local.
- Live search is not claimed unless a real search provider or billing-enabled grounding path is actually exercised.
```
