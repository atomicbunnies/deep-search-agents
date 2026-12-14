# M9 independent implementation and integration handoff

## Repository base and scope

- M9 branch: `feature/m9-integration-documentation`
- Base commit: `b3e00355ff9cf4ea4aa550ced0db7d86e878a66a` (current `origin/main` when fetched)
- M6 PR #42 was already merged by its owner into that base. M7/M8 and their M6 composition are present there.
- The local `main` branch was left untouched. No M0–M8 production source, existing test, GitHub state, or remote branch was modified by this M9 work.
- The M9 work is local and uncommitted. No push, pull request, or merge was performed.

## Completed M9 work

1. Added `tests/test_m9_integration.py`, four deterministic interaction tests:
   - iterative coordinator + follow-up agent + report workflow, with duplicate results, explicit conflicting evidence, evidence verification, a partial provider failure, bounded traceable citations, and deterministic repeat execution;
   - empty evidence through the M6 report generator and validator;
   - web API question submission, completed status, citation/source provenance, and GET result round-trip;
   - baseline and iterative evaluation workflows using validated M6 reports.
2. Updated the README and provider/web/evaluation guidance to reflect the merged M6–M8 state and Windows PowerShell use.
3. Added the project CRISP-DM artifact at [`crisp-dm.md`](crisp-dm.md).
4. Added this handoff and preserved actual offline evaluation outputs plus run metadata in [`artifacts/m9/offline-evaluation-b3e0035`](../artifacts/m9/offline-evaluation-b3e0035/summary.md).

## Baseline and final test results

Environment: Windows, Python 3.11.9. A new `.venv` was created and the declared
development extra was installed:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Before adding the M9 integration test:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
# 117 passed, 13 subtests passed
.\.venv\Scripts\python.exe -m deep_search_agents --status
# Deep Web Search Agents | Phase 0 - Project Initialization | ready=True
```

Focused M9 tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests\test_m9_integration.py
# 4 passed
```

After adding M9 tests and documentation:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
# 121 passed, 13 subtests passed
.\.venv\Scripts\python.exe -m unittest discover -s tests
# 94 tests, OK
```

The CLI result confirms the current root status command still reports the
legacy Phase 0 label. This was documented rather than fixed because M0–M8
production source changes were outside the authorized scope.

## Offline web validation

Started the local web application in synchronous deterministic demo mode on a
loopback port, then issued local HTTP requests:

- `GET /api/health`: `ready=true`, `mode=deterministic-local`,
  `report_generation=model-synthesis`.
- `POST /api/runs` with “Why should evidence-backed reports expose
  limitations?”: completed; deterministic report generator; 5 evidence items,
  3 citations.
- `GET /api/runs/{run_id}`: completed and returned the same run result.
- The server process was stopped and verified exited.

No Tavily, Gemini, or other external provider call was made. Empty-evidence
report behavior and API validation errors are covered by the passing tests.

To reproduce the documented demo from the installed development environment,
start the server in one PowerShell terminal:

```powershell
deep-search-web --host 127.0.0.1 --port 8000 --mode demo --sync
```

In another terminal, submit and retrieve the representative question:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
$body = @{ question = "Why should evidence-backed reports expose limitations?" } | ConvertTo-Json
$created = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/runs `
  -ContentType "application/json" -Body $body
$created | ConvertTo-Json -Depth 10
Invoke-RestMethod "http://127.0.0.1:8000/api/runs/$($created.run_id)" |
  ConvertTo-Json -Depth 10
```

Expected behavior is a ready deterministic-local health response, a completed
run, a citation-backed report, and the same result from the GET endpoint. The
exact run ID and timing are variable; the frozen demo evidence and report
structure are deterministic. Stop the server with Ctrl+C when finished.

## Recorded offline evaluation

Exact command:

```powershell
.\.venv\Scripts\python.exe -m deep_search_agents.evaluation.cli --dataset evaluation_data\v1\cases.json --output-dir artifacts\m9\offline-evaluation-b3e0035
```

Observed result: 20 case-system records, 0 incomplete. The dataset contains
five project-authored synthetic cases (three development, two holdout); the
four configurations are one-shot, iterative, no-iteration ablation, and
page-limit sensitivity. Macro retrieval coverage was 0.600 for one-shot and
0.900 for iterative; citation completeness and source-link correctness were
1.000 in both. The results are descriptive measurements on the frozen corpus,
not evidence of real-web quality or superiority. Human review was not performed.

Preserved artifacts:

- [`results.json`](../artifacts/m9/offline-evaluation-b3e0035/results.json)
- [`results.csv`](../artifacts/m9/offline-evaluation-b3e0035/results.csv)
- [`summary.md`](../artifacts/m9/offline-evaluation-b3e0035/summary.md)
- [`metrics.svg`](../artifacts/m9/offline-evaluation-b3e0035/metrics.svg)
- [`run-metadata.json`](../artifacts/m9/offline-evaluation-b3e0035/run-metadata.json)

## Issue #26 status

**Completed and verified locally:** deterministic question-to-M6-report
workflow coverage; planner/query generation in the executed baseline and
iterative evaluation workflows; multiple search rounds; search/retrieval;
duplicate source handling; explicit conflict preservation and verifier result;
partial search failure with usable results; evidence/source citation
provenance; empty evidence; repeated deterministic output; baseline and
iterative M6 report validation; web API submission, status, and result
retrieval. The focused M9 workflow test injects a fixed planner to isolate
downstream component interactions. The default pytest suite and local web demo
both completed without external providers.

**Acceptance caveat:** the website/API demo and offline evaluation were each
run and documented with reproducible commands, inputs, outputs, configuration,
metrics, and limitations. The evaluation artifacts come from the frozen
five-case corpus, not from the one representative API question. No browser
automation or single test couples a web run to an evaluation record; confirm
whether the course rubric expects that stronger linkage before claiming that
the demo run itself generated evaluation artifacts. The available M8 runner
does not score a live web run. Live-provider tests remain opt-in and were not
run.

## Issue #27 status

**Completed and verified locally:** README setup, offline and optional live
instructions, test/evaluation commands, measured synthetic sample results,
limitations, Windows PowerShell examples, CRISP-DM mapping, and an English
integration handoff.

**Pending external submission artifact / owner confirmation:** no final
written report, PowerPoint deck, or demonstration video is included here.
Confirm whether these exist outside the repository and verify course
requirements/deadline against the authoritative course source. Repository
metadata says the GitHub repository is public; an anonymous/incognito access
check for every required artifact was not performed. No cloud deployment is
claimed. Issue #27 lists a Canvas submission of the public repository URL by
December 13, 2026 at 11:59 PM Pacific; that issue text is not a substitute for
the requested confirmation against the authoritative course source.

## Known limitations and integration notes

- The root CLI status object still says “Phase 0”; the actual application is
  `deep-search-web`.
- The iterative agent accepts an injected gap analyzer, but its coordinator
  returns documents without analyzing evidence during each loop. The demo/live
  workflows use one round; M8 uses a minimum-source heuristic. The M9
  integration test uses a scripted gap analyzer to exercise the existing
  bounded agent and does not claim an evidence-analyzer-driven app loop.
- Deterministic M6 output is evidence-state-labelled, not semantic
  summarization. Gemini is optional and was not called. Evidence-state labels
  do not prove truth.
- The evaluation corpus is small and synthetic; no human-review results,
  repeated-run uncertainty analysis, or real-provider results are included.
- The web server is local/development-only and stores run state in memory.
  Cloud deployment is not implemented.
- No GitHub Actions workflow was present in the inspected repository state.

## Final integration sequence

1. Review this branch and `git diff`; preserve the M9-only change boundary.
   M6–M8 are already in the base; only M9 remains to integrate.
2. Apply the M9 test/documentation work through the team's normal reviewed
   integration process. Do not treat this local branch as submitted.
3. Re-run `pytest -q`, `python -m unittest discover -s tests`,
   `git diff --check`, the package CLI status check, and the offline web API
   smoke from a clean environment.
4. Re-run the deterministic evaluation after the M9 changes are integrated
   into the existing M6–M8 base;
   preserve JSON, CSV, summary, SVG, command, package/runtime versions, and
   failure records. Compare results with these baseline artifacts, and do not
   silently replace them.
5. Confirm report citations map to retained evidence and source URLs; keep
   failure/empty states visible. If Gemini is explicitly tested, use an
   injected mock in CI and a separately authorized live smoke only.
6. Confirm final course deliverables and deadline from the authoritative
   source. Add the final report, slides, video, and public links only after
   requirements and team ownership are confirmed.
7. Perform anonymous artifact access verification, credential review, final
   PR review, and submission checklist sign-off.

## Files changed by this M9 branch

- Added: `tests/test_m9_integration.py`
- Added: `docs/crisp-dm.md`
- Added: `docs/m9-integration-handoff.md`
- Added evaluation artifacts under `artifacts/m9/offline-evaluation-b3e0035/`
- Updated: `README.md`, `docs/configuration.md`, `docs/web-interface.md`,
  `docs/evaluation.md`, `docs/iterative-search-agent.md`
- No production source files or existing test files were changed.
