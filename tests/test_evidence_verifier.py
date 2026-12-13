import unittest

from deep_search_agents.domain import Claim, Evidence, EvidenceBundle, ValidationError
from deep_search_agents.evidence import DeterministicClaimVerifier


def evidence(evidence_id: str, claim_id: str, status: str, url: str) -> Evidence:
    return Evidence(
        evidence_id,
        "A claim",
        "A passage",
        url,
        source_location="paragraph-1",
        claim_id=claim_id,
        status=status,
        source_urls=(url,),
    )


class EvidenceVerifierTests(unittest.TestCase):
    def test_corroboration_preserves_all_sources(self) -> None:
        claim = Claim("claim-1", "A claim", evidence_ids=("e1", "e2"))
        report = DeterministicClaimVerifier().verify(
            (claim,),
            (
                evidence("e1", "claim-1", "supporting", "https://one.example/a"),
                evidence("e2", "claim-1", "supporting", "https://two.example/b"),
            ),
        )
        result = report.results[0]
        self.assertEqual(result.state, "supported")
        self.assertEqual(result.reason_code, "corroborated")
        self.assertEqual(result.source_urls, ("https://one.example/a", "https://two.example/b"))

    def test_conflict_is_inconclusive_and_traceable(self) -> None:
        claim = Claim("claim-1", "A claim")
        report = DeterministicClaimVerifier().verify(
            (claim,),
            (
                evidence("e1", "claim-1", "supporting", "https://one.example"),
                evidence("e2", "claim-1", "contradicting", "https://two.example"),
            ),
        )
        result = report.results[0]
        self.assertEqual((result.state, result.reason_code), ("inconclusive", "mixed_evidence"))
        self.assertEqual(result.supporting_evidence_ids, ("e1",))
        self.assertEqual(result.contradicting_evidence_ids, ("e2",))

    def test_missing_evidence_is_not_disproof(self) -> None:
        report = DeterministicClaimVerifier().verify((Claim("claim-1", "A claim"),), ())
        result = report.results[0]
        self.assertEqual((result.state, result.reason_code), ("unsupported", "not_found"))
        self.assertIn("not evidence", result.explanation)

    def test_explicit_unsupported_and_inconclusive_states(self) -> None:
        claims = (Claim("claim-1", "Unsupported"), Claim("claim-2", "Unknown"))
        report = DeterministicClaimVerifier().verify(
            claims,
            (
                evidence("e1", "claim-1", "unsupported", "https://one.example"),
                evidence("e2", "claim-2", "candidate", "https://two.example"),
            ),
        )
        self.assertEqual(report.results[0].reason_code, "unsupported_claim")
        self.assertEqual(report.results[1].reason_code, "inconclusive_evidence")

    def test_report_round_trip_and_report_context(self) -> None:
        claim = Claim("claim-1", "A claim")
        report = DeterministicClaimVerifier().verify_bundle(
            EvidenceBundle(claims=(claim,), evidence=())
        )
        restored = type(report).from_dict(report.to_dict())
        self.assertEqual(restored.to_json(), report.to_json())
        self.assertEqual(restored.to_report_context(), report.to_dict())

    def test_invalid_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            DeterministicClaimVerifier().verify(("not a claim",), ())
        with self.assertRaises(ValidationError):
            DeterministicClaimVerifier().verify((Claim("claim-1", "A claim"),), ("not evidence",))


if __name__ == "__main__":
    unittest.main()
