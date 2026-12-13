# Evidence verification and conflicts

M5-3 provides `DeterministicClaimVerifier`, which compares explicit evidence
states for each `Claim` and returns a serializable `VerificationReport`.
Every result retains the evidence IDs and source URLs used in the comparison,
so a report generator can cite the underlying material through
`to_report_context()`.

The verifier distinguishes these outcomes:

- `supported`: at least one linked passage is explicitly supporting;
- `contradicted`: at least one linked passage is explicitly contradicting and
  no supporting passage is present;
- `inconclusive`: supporting and contradicting passages conflict, or only
  candidate/inconclusive passages are available;
- `unsupported`: no linked evidence was found (`not_found`), or linked
  evidence is explicitly marked unsupported (`unsupported_claim`).

“Not found” is not treated as “disproven.” The implementation does not browse,
judge source authority, infer truth from wording, or independently fact-check a
claim. It compares states supplied by the extraction/provider pipeline. A
future semantic or source-verification component can replace this deterministic
comparator while retaining the same report-facing result shape.
