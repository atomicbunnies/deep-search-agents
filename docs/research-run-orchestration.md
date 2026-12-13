# Bounded research-run orchestration

M4-1 provides `ResearchRunCoordinator`, which executes a validated `SearchPlan`
through injected `SearchProvider` and `PageFetcher` implementations. Search and
fetch actions are recorded as `RunAction` values with pending, running,
completed, failed, or skipped status. The resulting `ResearchRun` is
serializable and retains successful results and documents when another action
fails.

The coordinator enforces maximum rounds, queries, pages, and elapsed runtime.
It uses deterministic injected providers in tests and does not call an LLM or
perform evidence ranking, verification, or conflict resolution. Those concerns
remain replaceable later evidence components.
