# Research question decomposition

M3-1 represents a research question as a `ResearchDecomposition` containing the
original `ResearchQuestion` and bounded sub-questions. Each sub-question carries
an objective and evidence targets, so later search queries can be traced back to
the objective that motivated them.

The included `DeterministicQuestionDecomposer` is an offline fallback for local
development and tests. It handles explicit multi-part punctuation and list
phrasing, keeps simple questions as one objective, marks vague references as
ambiguous, and enforces a configurable maximum. It is intentionally not claimed
to provide semantic reasoning. A future LLM-backed decomposer can implement the
`QuestionDecomposer` contract and return the same validated models.

Empty or invalid input fails at the `ResearchQuestion` validation boundary with
a structured `ValidationError`. Ambiguous input returns a bounded result with
an explanatory note so callers can request clarification or treat the scope as
provisional.
