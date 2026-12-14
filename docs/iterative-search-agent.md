# Gap-driven iterative search

`IterativeSearchAgent` runs the bounded coordinator for an initial round,
passes the resulting `ResearchRun` to an injected `GapAnalyzer`, and creates
traceable follow-up queries only when the analyzer returns explicit
`unanswered`, `weak`, or `conflicting` gaps. Query and source deduplication,
round limits, partial failures, and continue/stop decisions are retained in
the run trace.

The default `NoOpGapAnalyzer` deliberately stops after the first round.
`EvidenceGapAnalyzer` is available and can classify evidence already present
on a `ResearchRun`; however, `ResearchRunCoordinator` itself returns results
and documents without running M5 evidence analysis. Consequently, the current
web demo and live web workflows use a one-round coordinator, and the M8
iterative evaluation uses a separate minimum-source gap rule. Wiring
evidence-backed gap assessment into an application iteration loop requires
an explicit composition that analyzes interim documents before each gap
assessment; the M9 workflow tests do not claim that this integration is
present.

The agent does not infer that a gap is resolved, verify factual truth, or
perform semantic contradiction detection. Evidence states are supplied by the
configured analyzer. Tests cover generated follow-up queries, bounded
stopping, duplicate prevention, invalid gap references, and partial
follow-up failures.
