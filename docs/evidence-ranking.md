# Evidence extraction, ranking, and deduplication

`DeterministicEvidenceAnalyzer` extracts non-empty sentences from retrieved
documents and associates them with the supplied research objective. It
canonicalizes source URLs and clusters exact duplicates or near-duplicates
whose token-set Jaccard similarity is at least `0.85`. The first-seen passage
is the deterministic representative, while all clustered source URLs remain in
the evidence record.

Each representative receives five explainable signals: lexical relevance,
passage specificity, source-title quality, known retrieval freshness, and
objective-term coverage. The weighted score and every component are stored in
the evidence record along with a human-readable explanation. These are
deterministic heuristics, not semantic model judgments or source verification.
