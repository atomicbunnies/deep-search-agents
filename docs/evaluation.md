# M8 evaluation protocol

M8 evaluates the research pipeline as an inference-time system. It does not train a model, and it does not treat a pretrained API call as training. The checked-in protocol compares a one-shot workflow with the existing iterative search agent using the same planner, corpus, evidence analyzer, report boundary, cases, and metrics.

## Reproduce the experiment

From an editable development installation:

```bash
python -m pip install -e ".[dev]"
deep-search-evaluate --output-dir evaluation_results
pytest -q
```

Without installing the console script:

```bash
PYTHONPATH=src python -m deep_search_agents.evaluation.cli \
  --dataset evaluation_data/v1/cases.json \
  --output-dir evaluation_results
```

The command runs all development and holdout cases and writes:

- `results.json`: configurations, case results, metrics, retained failures, and full run traces;
- `results.csv`: tidy case/system/metric rows for analysis;
- `summary.md`: an aggregate comparison plus incomplete-run and interpretation notes;
- `metrics.svg`: a labeled plot generated from the result records.

These are generated artifacts, not claimed benchmark results. Do not paste example or simulated numbers into the final report. Run the command in the intended environment, preserve the result files, and base conclusions on those files.

## Dataset and holdout

[`evaluation_data/v1/cases.json`](../evaluation_data/v1/cases.json) is a versioned, project-authored synthetic corpus. Each case includes the input question, frozen source passages, expected source URLs, provenance, split, category, and separate human-review criteria. The set covers simple, multi-part, conflicting-source, ambiguous, and source-diversity cases. It is CC0-1.0 and has no third-party benchmark access constraint.

The development split contains three cases for implementation checks. Two case-level holdout questions are reserved for protocol runs. There is no training split because the current planner, agent, and evaluator have no learned project parameters. Rules must not be changed in response to holdout scores. A future live experiment should freeze configuration first and use sources/questions collected in a later temporal window.

Preprocessing is intentionally small and replayable: domain validation trims text, production URL normalization removes fragments and sorts query parameters, result collection deduplicates canonical URLs, and the offline runner never fetches the network. The JSON file records these steps next to the data.

## Automatic metrics

Metric formulas are exported in `METRIC_DEFINITIONS` and copied into every `results.json` file.

| Metric | Definition | Important limitation |
|---|---|---|
| Retrieval coverage | Expected annotated source URLs retrieved / expected source URLs | The small reference set is not exhaustive relevance judgment. |
| Citation completeness | Unique evidence source URLs cited / unique evidence source URLs | Measures source use, not whether every prose claim is semantically entailed. M6 validates provenance links. |
| Citation correctness | Citations resolving to retrieved/evidence URLs / all citations | Link/provenance correctness only; not entailment or factual truth. |
| Source diversity | Unique hostnames / unique retrieved URLs | Different hostnames do not guarantee independent ownership or viewpoints. |
| Duplicate rate | `1 - unique canonical result URLs / raw result count` | Provider result counts must be retained in action metadata. |
| Unsupported-claim rate | Evidence explicitly marked unsupported / all evidence | Unavailable when evidence status is absent; automatic labels do not replace review. |
| Query, page, round, and error counts | Counts from the retained execution trace | Resource-use measures, not quality scores. |
| Execution time | Monotonic wall-clock duration per case | Hardware/provider dependent; do not compare machines as if this were model quality. |

Missing prerequisites produce JSON `null`, not a misleading zero. Citation metrics are measured only for validated M6 reports.
API token/cost metrics are intentionally absent from the offline protocol because it makes no API calls and the current providers expose no common usage record. A live provider experiment may add them only when usage is captured from actual responses; configured or guessed prices must not be reported as measured cost.

## Human review

Automatic URL checks cannot establish semantic entailment, factual correctness, answer quality, conflict handling, or appropriate ambiguity handling. Each dataset case therefore defines its own review fields, such as 1–5 answer relevance, yes/no/uncertain citation entailment, part coverage, conflict visibility, and assumption control. Reviewers should work independently where feasible, record reviewer ID and notes outside the automatic metric map, and resolve disagreements explicitly. Human annotations are never inserted into automatic scores by the runner.

## Compared systems and scope decisions

The default experiment includes four configurations:

- `one_shot` is the baseline: plan once and execute one coordinator round.
- `iterative` is the candidate: use the same components and allow one gap-triggered follow-up round.
- `no_iteration_ablation` disables gap-driven continuation while preserving the iterative wrapper. It isolates iteration/planning behavior.
- `page_limit_1` is a sensitivity run with a one-page-per-round limit, compared with the candidate's three-page limit.

Both systems now use the same deterministic M6 report generator, bounded evidence selector, citation builder, and citation validator. The legacy fixture generator remains available only for isolated fixture tests; it is not used by the default evaluation configurations.

Deferred alternatives include an LLM-only answer, a different search provider, a semantic reranker, and a second model family. They would introduce unavailable credentials, model/provider confounds, or non-determinism and are not fair tests of iteration in the current scope. They are appropriate follow-up experiments after the production providers are stable.

## Analysis and threats to validity

Interpret the generated table and plot descriptively. An improvement claim requires actual repeated measurements, a stated aggregation rule, and uncertainty analysis. Always retain failures: `EvaluationRunner` emits a failed case record with null metrics instead of silently dropping it. Review failure cases by category, cause (planning, retrieval, fetch, evidence, citation, or infrastructure), impact, and possible mitigation.

The generated summary lists every actual incomplete run. Use this failure taxonomy when reviewing those records:

| Failure class | Representative cause | Impact | Mitigation or limitation |
|---|---|---|---|
| Planning | Ambiguous scope or lexical decomposition misses an objective | Irrelevant or incomplete queries | Human ambiguity review; future semantic planner comparison |
| Retrieval | Relevant source is outside the frozen corpus or provider top-k | Lower coverage | Report coverage against annotations; expand only in a separately versioned dataset |
| Fetch | Provider error, invalid page, or action budget | Missing document with a retained structured error | Preserve partial run; retry only in a separately identified configuration |
| Evidence | Lexical extractor labels a passage candidate without entailment | Unsupported interpretation risk | Human entailment review; do not equate ranking with truth |
| Citation | Missing/broken report reference or validator failure | Citation metrics become null or the run fails visibly | Preserve the failed record and inspect the M6 validation error |
| Infrastructure | Credentials, rate limit, timeout, or deployment failure | Incomplete run and biased averages if dropped | Keep the failed record; report completion rate and local fallback |

The primary threats are the small synthetic corpus, incomplete relevance annotations, lexical fixture search, hostname-as-diversity proxy, no inter-rater reliability measurement, correlated project-authored cases, and runtime sensitivity to the execution environment. The deterministic run proves replayability and integration behavior, not real-web generalization or factual superiority.

## CRISP-DM mapping

- Business understanding: answer research questions with traceable evidence while testing whether iteration adds value.
- Data understanding: inspect the categories, frozen corpus, provenance, annotations, and access constraints in the versioned JSON.
- Data preparation: validate questions, canonicalize URLs, deduplicate results, and freeze development/holdout membership.
- Modeling: configure the one-shot baseline, iterative workflow, ablation, and sensitivity variant. These are inference workflows, not trained models.
- Evaluation: calculate automatic metrics, perform the separate human review, inspect failures, and generate tables/plots.
- Deployment: use the existing M7 web application with the shared M6 report components; cloud hosting and production operations remain separate, unimplemented deployment work.

## Training and deployment decisions

No component is trained or retrained in M8. The deterministic planner and ranking rules are configured code; any future pretrained LLM is inference-only unless the project adds an explicit optimization dataset, objective, update procedure, and saved learned artifact.

Cloud deployment remains unimplemented. M7's local web application and the M6 report components are present in the current main base, but there is no selected hosting platform, production server, or durable run store. The supported fallback is the documented local command with frozen data and no credentials. Before claiming cloud availability, record the deployed URL, provider configuration, secret management, region, and a successful end-to-end evaluation run. This documented gap must remain visible if deployment is not completed.

## M6 integration status and recorded offline run

The default baseline and iterative workflows use the shared M6 components and
retain the complete evidence inventory while bounding report context. The
offline command was executed on Windows with Python 3.11.9 from repository
commit `b3e00355ff9cf4ea4aa550ced0db7d86e878a66a`, before M9 test and
documentation-only changes:

```powershell
.\.venv\Scripts\python.exe -m deep_search_agents.evaluation.cli `
  --dataset evaluation_data\v1\cases.json `
  --output-dir artifacts\m9\offline-evaluation-b3e0035
```

The run produced 20 case-system records across the five synthetic cases and
four configurations; all 20 completed, with zero incomplete runs. Recorded
macro-averages were:

| Configuration | Retrieval coverage | Citation completeness | Citation correctness | Source diversity | Duplicate rate |
|---|---:|---:|---:|---:|---:|
| `one_shot` | 0.600 | 1.000 | 1.000 | 1.000 | 0.450 |
| `iterative` | 0.900 | 1.000 | 1.000 | 1.000 | 0.387 |
| `no_iteration_ablation` | 0.600 | 1.000 | 1.000 | 1.000 | 0.450 |
| `page_limit_1` | 0.900 | 1.000 | 1.000 | 1.000 | 0.453 |

These are measurements of the checked-in, project-authored offline corpus and
the current deterministic workflows, not final measurements of real-web
research quality. Citation correctness measures source linkage, not semantic
entailment. Human-review criteria were not completed as part of this run, and
the results do not establish superiority. The generated
[`results.json`](../artifacts/m9/offline-evaluation-b3e0035/results.json),
[`results.csv`](../artifacts/m9/offline-evaluation-b3e0035/results.csv),
[`summary.md`](../artifacts/m9/offline-evaluation-b3e0035/summary.md), and
[`metrics.svg`](../artifacts/m9/offline-evaluation-b3e0035/metrics.svg) are
preserved alongside this project snapshot.
