# Evidence, claims, and provenance models

M5-1 adds validated `SourceRecord`, `Claim`, `Evidence`, and `EvidenceBundle`
models. Evidence retains a source URL, source ID, source location, retrieval
timestamp, source metadata, objective/claim links, and an explicit state:
`candidate`, `supporting`, `contradicting`, `inconclusive`, or `unsupported`.

`EvidenceGapAnalyzer` is the M4-2 integration boundary. It can identify an
objective with no evidence, weak evidence, or simultaneous supporting and
contradicting evidence from an existing `ResearchRun`. It does not extract,
rank, or verify evidence; those responsibilities remain in M5-2 and M5-3.

The models serialize deterministically and preserve source links for later
reports and verification summaries. The default retrieval timestamp is the
explicit sentinel `unknown` when a caller has no timestamp; it does not imply
that retrieval time was measured.
