"""Validation Engine — verifies that each finding is supported by evidence.

Checks every finding from every auditor:
- Does the evidence exist in the resume?
- Does the finding have proper traceability?
- Is the confidence calibrated to the severity?
- Are there unsupported claims (hallucinations)?

Produces Red Team findings for any validation failures.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from identifiedpen.schemas import (
    AuditFinding, FindingCategory, FindingTier,
    FindingValidationStatus, ResumeLocation, Traceability,
)

from .models import RedTeamInput
from .utils import (
    confidence_calibrated,
    evidence_in_resume,
    get_auditor_name,
    has_traceability,
)

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of validating all findings."""

    findings: list[AuditFinding] = field(default_factory=list)
    unsupported_count: int = 0
    hallucination_count: int = 0
    missing_traceability_count: int = 0
    uncalibrated_count: int = 0
    total_checked: int = 0


class ValidationEngine:
    """Validates findings against the resume.

    For each finding from each auditor, this engine checks:
    1. Evidence support: does the evidence exist in the resume?
    2. Traceability: does the finding have proper traceability metadata?
    3. Confidence calibration: is confidence appropriate for the tier?
    4. Hallucination detection: does the finding reference content not in the resume?
    """

    def validate(self, red_team_input: RedTeamInput) -> ValidationResult:
        """Validate all findings from all auditors."""
        result = ValidationResult()
        all_findings = red_team_input.all_findings
        resume = red_team_input.resume

        for finding in all_findings:
            result.total_checked += 1

            # Check 1: Evidence in resume (hallucination detection)
            if not evidence_in_resume(finding, resume):
                result.hallucination_count += 1
                result.findings.append(self._make_red_team_finding(
                    rule_id="rt_001",
                    target_finding=finding,
                    dimension="hallucination_risk",
                    severity=FindingTier.CRITICAL,
                    category=FindingCategory.OTHER,
                    evidence=f"Finding '{finding.finding_id}' evidence not found in resume: '{finding.evidence[:100]}'",
                    explanation=f"Finding from {get_auditor_name(finding)} references evidence that does not "
                                f"appear in the resume. This may be a hallucinated or unsupported claim.",
                    recommendation="Verify the finding against the resume. If the evidence is not "
                                   "present, the finding should be withdrawn.",
                ))

            # Check 2: Traceability
            if not has_traceability(finding):
                result.missing_traceability_count += 1
                result.findings.append(self._make_red_team_finding(
                    rule_id="rt_002",
                    target_finding=finding,
                    dimension="evidence_quality",
                    severity=FindingTier.MEDIUM,
                    category=FindingCategory.OTHER,
                    evidence=f"Finding '{finding.finding_id}' missing traceability metadata",
                    explanation=f"Finding from {get_auditor_name(finding)} lacks proper traceability "
                                f"(agent_version or produced_at). Without traceability, the finding "
                                f"cannot be reproduced or debugged.",
                    recommendation="Add traceability metadata to the finding.",
                ))

            # Check 3: Confidence calibration
            if not confidence_calibrated(finding):
                result.uncalibrated_count += 1
                result.findings.append(self._make_red_team_finding(
                    rule_id="rt_003",
                    target_finding=finding,
                    dimension="confidence_calibration",
                    severity=FindingTier.MEDIUM,
                    category=FindingCategory.OTHER,
                    evidence=f"Finding '{finding.finding_id}' tier={finding.tier.value} confidence={finding.confidence}",
                    explanation=f"Finding from {get_auditor_name(finding)} has tier '{finding.tier.value}' "
                                f"but confidence {finding.confidence:.2f}. Critical findings should have "
                                f"confidence >= 0.7. This is a calibration issue.",
                    recommendation="Recalibrate the confidence score to match the finding's severity tier.",
                ))

        logger.info(
            "Validation engine: %d findings checked, %d unsupported, %d hallucinations, "
            "%d missing traceability, %d uncalibrated",
            result.total_checked, result.unsupported_count, result.hallucination_count,
            result.missing_traceability_count, result.uncalibrated_count,
        )

        return result

    def _make_red_team_finding(
        self,
        rule_id: str,
        target_finding: AuditFinding,
        dimension: str,
        severity: FindingTier,
        category: FindingCategory,
        evidence: str,
        explanation: str,
        recommendation: str,
    ) -> AuditFinding:
        """Create a Red Team finding about an auditor's finding."""
        return AuditFinding(
            schema_version="1.0",
            finding_id=f"{rule_id}_{target_finding.finding_id[:8]}",
            source_agent="Red Team Auditor Agent",
            source_agent_id="V8-RED",
            run_id="run_red",
            category=category,
            severity=3,
            tier=severity,
            evidence=evidence[:500],
            explanation=explanation,
            recommendation=recommendation,
            resume_location=target_finding.resume_location,
            confidence=0.9,
            traceability=Traceability(
                agent_version="red_team_v1.0",
                produced_at="2026-06-20T14:30:25Z",
            ),
            validation_status=FindingValidationStatus.VALIDATED,
        )
