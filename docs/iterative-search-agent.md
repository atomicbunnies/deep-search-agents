# Gap-driven iterative search

M4-2 adds `IterativeSearchAgent` on top of the M4-1 bounded coordinator. A
replaceable `GapAnalyzer` returns explicit `ResearchGap` records classified as
`unanswered`, `weak`, or `conflicting`. Each follow-up query includes the gap
identifier and reason in its purpose and remains linked to the originating
sub-question objective.

The default `NoOpGapAnalyzer` stops after the first round because M5-1 evidence
analysis is not implemented yet. Tests inject a deterministic analyzer to
exercise continuation, maximum-round stopping, duplicate-query prevention,
source reprocessing prevention, and partial follow-up failures.

This interface is intentionally temporary and narrow: M4-2 does not rank
evidence, verify sources, resolve conflicts, or claim that a gap is genuinely
resolved. A future M5-1 implementation can provide evidence-backed gap
assessments through the same boundary.
