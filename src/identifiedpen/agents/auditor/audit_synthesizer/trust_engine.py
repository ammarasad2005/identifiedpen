"""Trust Engine — aggregates confidence and computes trust metrics.

Computes:
- Per-auditor confidence (from each audit report)
- Composite confidence (weighted aggregate)
- Trust metrics (from Red Team analysis)
- Overall trust score
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from identifiedpen.schemas import AuditFinding

from .models import ConfidenceMetrics, TrustMetrics

logger = logging.getLogger(__name__)

# Weights for composite confidence (must sum to 1.0)
AUDITOR_WEIGHTS = {
    "ats": 0.25,
    "technical": 0.30,
    "recruiter": 0.25,
    "red_team": 0.20,
}


@dataclass
class TrustResult:
    """Result of trust analysis."""

    confidence_metrics: ConfidenceMetrics
    trust_metrics: TrustMetrics


class TrustEngine:
    """Computes confidence and trust metrics from audit reports."""

    def compute(
        self,
        ats_confidence: float,
        tech_confidence: float,
        rec_confidence: float,
        red_team_confidence: float,
        red_team_overall_score: int,
        total_auditor_findings: int,
        duplicate_count: int,
        contradiction_count: int,
        hallucination_count: int,
    ) -> TrustResult:
        """Compute confidence and trust metrics.

        Args:
            ats_confidence: ATS Auditor's confidence score.
            tech_confidence: Technical Auditor's confidence score.
            rec_confidence: Recruiter Auditor's confidence score.
            red_team_confidence: Red Team's confidence score.
            red_team_overall_score: Red Team's audit quality score (0-100).
            total_auditor_findings: Total findings from all 3 auditors.
            duplicate_count: Number of duplicate groups (cross-auditor agreement).
            contradiction_count: Number of contradiction pairs.
            hallucination_count: Number of hallucinated findings.
        """
        # Composite confidence: weighted average
        composite_confidence = (
            ats_confidence * AUDITOR_WEIGHTS["ats"]
            + tech_confidence * AUDITOR_WEIGHTS["technical"]
            + rec_confidence * AUDITOR_WEIGHTS["recruiter"]
            + red_team_confidence * AUDITOR_WEIGHTS["red_team"]
        )

        confidence_metrics = ConfidenceMetrics(
            ats_confidence=ats_confidence,
            technical_confidence=tech_confidence,
            recruiter_confidence=rec_confidence,
            red_team_confidence=red_team_confidence,
            composite_confidence=min(1.0, composite_confidence),
        )

        # Trust metrics
        red_team_integrity = red_team_overall_score / 100.0

        cross_agreement_rate = (
            duplicate_count / total_auditor_findings
            if total_auditor_findings > 0
            else 0.0
        )

        hallucination_rate = (
            hallucination_count / total_auditor_findings
            if total_auditor_findings > 0
            else 0.0
        )

        contradiction_rate = (
            contradiction_count / total_auditor_findings
            if total_auditor_findings > 0
            else 0.0
        )

        # Overall trust: weighted combination
        # Higher integrity + higher agreement + lower hallucination + lower contradiction = higher trust
        overall_trust = (
            red_team_integrity * 0.35
            + min(1.0, cross_agreement_rate * 2) * 0.25  # Agreement is good; cap at 1.0
            + (1.0 - hallucination_rate) * 0.25  # Low hallucination is good
            + (1.0 - contradiction_rate) * 0.15  # Low contradiction is good
        )
        overall_trust = max(0.0, min(1.0, overall_trust))

        trust_metrics = TrustMetrics(
            red_team_audit_integrity=red_team_integrity,
            cross_auditor_agreement_rate=cross_agreement_rate,
            hallucination_rate=hallucination_rate,
            contradiction_rate=contradiction_rate,
            overall_trust=overall_trust,
        )

        logger.info(
            "Trust engine: composite_confidence=%.2f, overall_trust=%.2f, "
            "hallucination_rate=%.2f, contradiction_rate=%.2f",
            composite_confidence, overall_trust,
            hallucination_rate, contradiction_rate,
        )

        return TrustResult(
            confidence_metrics=confidence_metrics,
            trust_metrics=trust_metrics,
        )
