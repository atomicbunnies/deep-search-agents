# Citation-backed report generation

M6 provides `CitationBackedReportGenerator` and `CitationValidator`.
Generation is deterministic and offline: it organizes the original question,
objective-level findings, evidence-state labels, citations, and limitations
into structured `ReportSection` values and rendered Markdown in
`ResearchReport.content`.

Each generated citation links to one or more evidence identifiers and retains
the source URL, source record identifier when available, source title, and
locator. The validator checks citation identifiers, evidence links, source
links, duplicate bibliography entries, section references, and deterministic
report serialization without making network requests.

Supporting, contradicting, candidate, inconclusive, and unsupported evidence
is labeled explicitly. Conflicts remain visible, while missing or insufficient
evidence is reported as unresolved rather than presented as fact. The
generator is a transparent deterministic fallback; it does not claim semantic
summarization, independent source authority, or factual verification beyond the
M5 evidence states.
