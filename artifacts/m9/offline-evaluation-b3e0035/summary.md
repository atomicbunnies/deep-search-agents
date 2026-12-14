# Evaluation summary

Dataset: `deep-search-agents-offline-evaluation` version `1.0.0`.

Values below are macro-averages over available case metrics. `n/a` means the required artifact was absent; it is not treated as zero.

| System | retrieval_coverage | citation_completeness | citation_correctness | source_diversity | duplicate_rate | unsupported_claim_rate |
|---|---:|---:|---:|---:|---:|---:|
| iterative | 0.900 | 1.000 | 1.000 | 1.000 | 0.387 | 0.000 |
| no_iteration_ablation | 0.600 | 1.000 | 1.000 | 1.000 | 0.450 | 0.000 |
| one_shot | 0.600 | 1.000 | 1.000 | 1.000 | 0.450 | 0.000 |
| page_limit_1 | 0.900 | 1.000 | 1.000 | 1.000 | 0.453 | 0.000 |

## Failure and incomplete-run analysis

No failed or incomplete runs were recorded.

## Interpretation guardrails

- These measurements describe the checked-in deterministic corpus unless a different dataset/result file is named.
- Citation correctness validates source linkage only; human review is required for entailment and factual accuracy.
- Differences are descriptive. No superiority claim is justified without repeated live runs and uncertainty analysis.
- Execution time depends on the machine and providers and is retained per case rather than used as a quality score.
