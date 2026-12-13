"""Deterministic comparison of claims with extracted evidence."""

from __future__ import annotations

from collections.abc import Sequence

from deep_search_agents.domain import (
    Claim,
    Evidence,
    EvidenceBundle,
    ValidationError,
    VerificationReport,
    VerificationResult,
)


class DeterministicClaimVerifier:
    """Classify evidence states without asserting independent truth.

    The verifier compares explicit supporting, contradicting, inconclusive,
    candidate, and unsupported labels. It does not browse, fact-check, or
    infer that a source is authoritative.
    """

    def verify(
        self,
        claims: Sequence[Claim],
        evidence: Sequence[Evidence],
    ) -> VerificationReport:
        claim_values = self._claims(claims)
        evidence_values = self._evidence(evidence)
        results = tuple(self._verify_claim(claim, evidence_values) for claim in claim_values)
        source_urls = tuple(
            dict.fromkeys(url for result in results for url in result.source_urls)
        )
        return VerificationReport(
            results=results,
            source_urls=source_urls,
            summary=(
                "Compared explicit evidence states; results distinguish missing, "
                "conflicting, and unsupported evidence without proving factual truth."
            ),
        )

    def verify_bundle(self, bundle: EvidenceBundle) -> VerificationReport:
        if not isinstance(bundle, EvidenceBundle):
            raise ValidationError("bundle", "must be an EvidenceBundle")
        return self.verify(bundle.claims, bundle.evidence)

    @staticmethod
    def _claims(claims: Sequence[Claim]) -> tuple[Claim, ...]:
        if isinstance(claims, (str, bytes)):
            raise ValidationError("claims", "must be a sequence of Claim values")
        try:
            values = tuple(claims)
        except TypeError as error:
            raise ValidationError("claims", "must be a sequence of Claim values") from error
        if not all(isinstance(item, Claim) for item in values):
            raise ValidationError("claims", "must contain Claim values")
        return tuple(sorted(values, key=lambda item: item.claim_id))

    @staticmethod
    def _evidence(evidence: Sequence[Evidence]) -> tuple[Evidence, ...]:
        if isinstance(evidence, (str, bytes)):
            raise ValidationError("evidence", "must be a sequence of Evidence values")
        try:
            values = tuple(evidence)
        except TypeError as error:
            raise ValidationError("evidence", "must be a sequence of Evidence values") from error
        if not all(isinstance(item, Evidence) for item in values):
            raise ValidationError("evidence", "must contain Evidence values")
        return values

    @staticmethod
    def _verify_claim(claim: Claim, evidence: tuple[Evidence, ...]) -> VerificationResult:
        linked = tuple(
            item
            for item in evidence
            if item.claim_id == claim.claim_id or item.evidence_id in claim.evidence_ids
        )
        supporting = tuple(item.evidence_id for item in linked if item.status == "supporting")
        contradicting = tuple(item.evidence_id for item in linked if item.status == "contradicting")
        inconclusive = tuple(
            item.evidence_id
            for item in linked
            if item.status in {"candidate", "inconclusive"}
        )
        urls = tuple(dict.fromkeys(url for item in linked for url in item.source_urls))

        if supporting and contradicting:
            state, reason = "inconclusive", "mixed_evidence"
            explanation = (
                "Supporting and contradicting evidence are both present; "
                "the conflict is unresolved."
            )
        elif supporting:
            state, reason = "supported", "corroborated"
            explanation = "At least one linked evidence item is explicitly marked supporting."
        elif contradicting:
            state, reason = "contradicted", "contradicted"
            explanation = "At least one linked evidence item is explicitly marked contradicting."
        elif not linked:
            state, reason = "unsupported", "not_found"
            explanation = (
                "No linked evidence was found; this is not evidence that the "
                "claim is disproven."
            )
        elif any(item.status == "unsupported" for item in linked):
            state, reason = "unsupported", "unsupported_claim"
            explanation = "Linked evidence does not support the claim."
        else:
            state, reason = "inconclusive", "inconclusive_evidence"
            explanation = (
                "Linked evidence is available, but it has no explicit "
                "supporting or contradicting state."
            )

        return VerificationResult(
            claim_id=claim.claim_id,
            claim=claim.text,
            state=state,
            reason_code=reason,
            supporting_evidence_ids=supporting,
            contradicting_evidence_ids=contradicting,
            inconclusive_evidence_ids=inconclusive,
            source_urls=urls,
            explanation=explanation,
        )


__all__ = ["DeterministicClaimVerifier"]
