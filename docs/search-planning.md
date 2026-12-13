# Search planning and query generation

M3-2 produces a validated `SearchPlan` from the M3-1 decomposition. The plan
keeps the original question, structured objectives, assumptions, risks,
stopping conditions, query limits, and one or more `SearchQuery` objects for
each objective. Every query stores the originating objective ID and a purpose.

`DeterministicSearchPlanner` is the default offline implementation. It
normalizes and deduplicates query text, bounds query count and length, and
creates direct and evidence-targeted lexical queries where capacity allows.
It does not claim semantic query expansion or model-based planning. A future
provider can implement the existing `Planner` contract while returning the
same inspectable models.

Plans are deliberately safe for local tests: they do not call a network service,
require an API key, or embed research answers. Ambiguous questions remain
marked as provisional through the decomposition notes and plan risks.
