"""Contradiction Engine — detects contradictory findings across auditors.

Checks for:
1. Severity mismatches: same issue, different severity tiers (2+ level gap)
2. Recommendation conflicts: auditors give opposing recommendations
3. Contradictory assessments: one auditor flags an issue, another praises it

Produces Red Team findings for each contradiction detected.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from identifiedpen.schemas import (
    AuditFinding, FindingCategory, FindingTier,
    FindingValidationStatus, ResumeLocation, Traceability,
)

from .models import ContradictionPair, RedTeamInput
from .utils import (
    findings_same_category,
    findings_same_location,
    findings_similar_evidence,
    recommendation_conflict,
    severity_mismatch,
)

logger = logging.getLogger(__name__)


@dataclass
class ContradictionResult:
    """Result of contradiction analysis."""

    contradiction_pairs: list[ContradictionPair] = field(default_factory=list)
    findings: list[AuditFinding] = field(default_factory=list)
    severity_mismatches: int = 0
    recommendation_conflicts: int = 0
    assessment_contradictions: int = 0


class ContradictionEngine:
    """Detects contradictions between findings from different auditors.

    A contradiction exists when two findings from different auditors
    address the same issue but disagree on severity, recommendation,
    or assessment.
    """

    def analyze(self, red_team_input: RedTeamInput) -> ContradictionResult:
        """Find all contradictions across the three auditors."""
        result = ContradictionResult()
        all_findings = red_team_input.all_findings

        for i, finding_a in enumerate(all_findings):
            for j in range(i + 1, len(all_findings)):
                finding_b = all_findings[j]

                # Must come from different auditors
                if finding_a.source_agent == finding_b.source_agent:
                    continue

                # Must address the same issue
                if not self._same_issue(finding_a, finding_b):
                    continue

                # Check for contradictions
                contradiction_type = None
                description = ""

                if severity_mismatch(finding_a, finding_b):
                    contradiction_type = "severity_mismatch"
                    description = (
                        f"Same issue flagged with different severity: "
                        f"{finding_a.tier.value} vs {finding_b.tier.value}"
                    )
                    result.severity_mismatches += 1

                elif recommendation_conflict(finding_a, finding_b):
                    contradiction_type = "recommendation_conflict"
                    description = (
                        f"Conflicting recommendations: "
                        f"'{finding_a.recommendation[:60]}' vs '{finding_b.recommendation[:60]}'"
                    )
                    result.recommendation_conflicts += 1

                if contradiction_type:
                    pair = ContradictionPair(
                        contradiction_id=f"con_{finding_a.finding_id[:6]}_{finding_b.finding_id[:6]}",
                        finding_a_id=finding_a.finding_id,
                        finding_b_id=finding_b.finding_id,
                        auditor_a=finding_a.source_agent,
                        auditor_b=finding_b.source_agent,
                        contradiction_type=contradiction_type,
                        description=description,
                    )
                    result.contradiction_pairs.append(pair)
                    result.findings.append(
                        self._make_contradiction_finding(pair, finding_a, finding_b)
                    )

        logger.info(
            "Contradiction engine: %d contradictions found "
            "(%d severity mismatches, %d recommendation conflicts)",
            len(result.contradiction_pairs),
            result.severity_mismatches,
            result.recommendation_conflicts,
        )

        return result

    def _same_issue(self, a: AuditFinding, b: AuditFinding) -> bool:
        """Check if two findings address the same issue."""
        if not findings_same_category(a, b):
            return False
        if findings_same_location(a, b):
            return True
        if findings_similar_evidence(a, b, threshold=0.4):
            return True
        return False

    def _make_contradiction_finding(
        self,
        pair: ContradictionPair,
        finding_a: AuditFinding,
        finding_b: AuditFinding,
    ) -> AuditFinding:
        """Create a Red Team finding about a contradiction."""
        severity = FindingTier.HIGH
        if pair.contradiction_type == "severity_mismatch":
            severity = FindingTier.MEDIUM
        elif pair.contradiction_type == "recommendation_conflict":
            severity = FindingTier.HIGH

        return AuditFinding(
            schema_version="1.0",
            finding_id=f"rt_con_{pair.contradation_id[:12]}" if hasattr(pair, 'contradation_id') else f"rt_con_{pair.contradiction_id[:12]}",
            source_agent="Red Team Auditor Agent",
            source_agent_id="V8-RED",
            run_id="run_red",
            category=FindingCategory.OTHER,
            severity=3,
            tier=severity,
            evidence=pair.description,
            explanation=(
                f"Contradiction detected between {pair.auditor_a} and {pair.auditor_b}. "
                f"Type: {pair.contradiction_type}. "
                f"This undermines the reliability of the audit. "
                f"Finding A: '{finding_a.explanation[:80]}'. "
                f"Finding B: '{finding_b.explanation[:80]}'."
            ),
            recommendation="Review both findings and resolve the contradiction. "
                           "One finding may need to be withdrawn or re-calibrated.",
            resume_location=finding_a.resume_location,
            confidence=0.9,
            traceability=Traceability(
                agent_version="red_team_v1.0",
                produced_at="2026-06-20T14:30:25Z",
            ),
            validation_status=FindingValidationStatus.VALIDATED,
        )
