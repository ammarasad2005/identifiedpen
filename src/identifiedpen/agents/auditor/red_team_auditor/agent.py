"""Red Team Auditor Agent — the final validation layer.

Does NOT audit the resume. Audits the findings from ATS, Technical,
and Recruiter Auditors. Detects contradictions, duplicates, unsupported
claims, hallucinations, confidence mismatches, and scoring inconsistencies.

Usage:
    agent = RedTeamAuditorAgent()
    report = agent.audit(ats_report, tech_report, rec_report, resume)
    print(report.overall_score)  # Audit quality (higher = better)
"""

from __future__ import annotations

import hashlib
import logging
from collections import defaultdict
from datetime import datetime, timezone

from identifiedpen.schemas import (
    AgentError, AgentErrorType, AgentResult, AuditFinding,
    FindingCategory, FindingTier, FindingValidationStatus,
    ResumeLocation, ResumeObject, ResultType, Traceability,
)

from .models import (
    ContradictionPair,
    DuplicateGroup,
    RedTeamAuditReport,
    RedTeamInput,
    RedTeamStatus,
    RedTeamSubScore,
)
from .contradiction_engine import ContradictionEngine
from .deduplication_engine import DeduplicationEngine
from .scoring import (
    compute_confidence,
    compute_overall_score,
    compute_subscore,
    generate_summary,
    get_overall_status,
)
from .validation_engine import ValidationEngine

logger = logging.getLogger(__name__)


class RedTeamAuditorAgent:
    """Agent that validates the findings of other auditors.

    The Red Team Auditor is the final validation layer. It cross-validates
    findings from ATS, Technical, and Recruiter Auditors to ensure the
    audit process is reliable, consistent, and well-supported.

    Usage:
        agent = RedTeamAuditorAgent()
        report = agent.audit(ats_report, tech_report, rec_report, resume)
        if report.status == RedTeamStatus.FAIL:
            print("Audit is unreliable:", report.summary)
    """

    def __init__(self, run_id: str = "run_red"):
        self.run_id = run_id
        self.validation_engine = ValidationEngine()
        self.dedup_engine = DeduplicationEngine()
        self.contradiction_engine = ContradictionEngine()

    def audit(
        self,
        ats_findings: list[AuditFinding],
        technical_findings: list[AuditFinding],
        recruiter_findings: list[AuditFinding],
        resume: ResumeObject,
    ) -> RedTeamAuditReport:
        """Run the Red Team audit on all three auditors' findings.

        Args:
            ats_findings: Findings from the ATS Auditor.
            technical_findings: Findings from the Technical Auditor.
            recruiter_findings: Findings from the Recruiter Auditor.
            resume: The original ResumeObject (for evidence verification).

        Returns:
            RedTeamAuditReport with audit quality scores and Red Team findings.
        """
        report_id = self._generate_report_id(resume)
        timestamp = datetime.now(timezone.utc).isoformat()

        # Assemble input
        red_team_input = RedTeamInput(
            resume=resume,
            ats_findings=ats_findings,
            technical_findings=technical_findings,
            recruiter_findings=recruiter_findings,
        )

        # Run all three engines
        validation_result = self.validation_engine.validate(red_team_input)
        dedup_result = self.dedup_engine.deduplicate(red_team_input)
        contradiction_result = self.contradiction_engine.analyze(red_team_input)

        # Collect all Red Team findings
        all_red_team_findings: list[AuditFinding] = []
        all_red_team_findings.extend(validation_result.findings)
        all_red_team_findings.extend(dedup_result.findings)
        all_red_team_findings.extend(contradiction_result.findings)

        # Add cross-auditor agreement finding if duplicates exist
        if dedup_result.total_groups > 0:
            all_red_team_findings.append(self._make_agreement_finding(
                dedup_result.total_groups,
                red_team_input.total_finding_count,
            ))

        # Group Red Team findings by dimension for scoring
        findings_by_dim = self._group_by_dimension(
            all_red_team_findings,
            validation_result,
            dedup_result,
            contradiction_result,
        )

        # Compute subscores for all dimensions
        subscores: dict[str, RedTeamSubScore] = {}
        for dim in self._all_dimensions():
            dim_findings = findings_by_dim.get(dim, [])
            subscores[dim] = compute_subscore(dim, dim_findings)

        # Compute overall score
        overall = compute_overall_score(subscores)
        confidence = compute_confidence(
            red_team_input.total_finding_count, all_red_team_findings
        )
        status = get_overall_status(overall)
        summary = generate_summary(
            overall, status, subscores,
            red_team_input.total_finding_count,
            len(all_red_team_findings),
            dedup_result.total_groups,
            len(contradiction_result.contradiction_pairs),
        )

        return RedTeamAuditReport(
            schema_version="1.0",
            report_id=report_id,
            resume_id=resume.resume_id,
            run_id=self.run_id,
            audit_timestamp=timestamp,
            overall_score=overall,
            confidence=confidence,
            subscores=subscores,
            findings=all_red_team_findings,
            duplicate_groups=dedup_result.duplicate_groups,
            contradiction_pairs=contradiction_result.contradiction_pairs,
            total_auditor_findings=red_team_input.total_finding_count,
            total_red_team_findings=len(all_red_team_findings),
            status=status,
            summary=summary,
        )

    def run(
        self,
        ats_findings: list[AuditFinding],
        technical_findings: list[AuditFinding],
        recruiter_findings: list[AuditFinding],
        resume: ResumeObject,
    ) -> AgentResult:
        """System-contract interface for orchestration."""
        try:
            report = self.audit(ats_findings, technical_findings, recruiter_findings, resume)
            return AgentResult(
                schema_version="1.0",
                agent_id="V8-RED",
                run_id=self.run_id,
                result_type=ResultType.FINDINGS,
                findings=report.findings,
                confidence=report.confidence,
                traceability=Traceability(
                    agent_version="red_team_v1.0",
                    produced_at=report.audit_timestamp,
                ),
            )
        except Exception as e:
            logger.error("Red Team audit failed: %s", e)
            return AgentResult(
                schema_version="1.0",
                agent_id="V8-RED",
                run_id=self.run_id,
                result_type=ResultType.FINDINGS,
                confidence=0.0,
                traceability=Traceability(
                    agent_version="red_team_v1.0",
                    produced_at=datetime.now(timezone.utc).isoformat(),
                ),
                error=AgentError(
                    error_type=AgentErrorType.INTERNAL,
                    message=f"Red Team audit failed: {e}",
                    recoverable=True,
                ),
            )

    def _all_dimensions(self) -> list[str]:
        from .scoring import DIMENSION_WEIGHTS
        return list(DIMENSION_WEIGHTS.keys())

    def _group_by_dimension(
        self,
        all_findings: list[AuditFinding],
        validation_result,
        dedup_result,
        contradiction_result,
    ) -> dict[str, list[AuditFinding]]:
        """Group Red Team findings by scoring dimension."""
        grouped: dict[str, list[AuditFinding]] = defaultdict(list)

        for finding in all_findings:
            # Determine dimension from finding_id prefix
            fid = finding.finding_id
            if fid.startswith("rt_001"):
                grouped["hallucination_risk"].append(finding)
            elif fid.startswith("rt_002"):
                grouped["evidence_quality"].append(finding)
            elif fid.startswith("rt_003"):
                grouped["confidence_calibration"].append(finding)
            elif fid.startswith("rt_dup"):
                grouped["cross_auditor_agreement"].append(finding)
            elif fid.startswith("rt_con"):
                if "severity" in finding.evidence.lower():
                    grouped["contradiction_rate"].append(finding)
                    grouped["finding_reliability"].append(finding)
                elif "recommendation" in finding.evidence.lower():
                    grouped["recommendation_consistency"].append(finding)
                    grouped["contradiction_rate"].append(finding)
                else:
                    grouped["contradiction_rate"].append(finding)
            elif fid.startswith("rt_agr"):
                grouped["cross_auditor_agreement"].append(finding)
            else:
                grouped["audit_integrity"].append(finding)

        # Audit integrity: factor in overall error counts
        if validation_result.hallucination_count > 0:
            grouped["audit_integrity"].append(self._make_integrity_finding(
                validation_result.hallucination_count,
                "hallucination",
            ))

        return dict(grouped)

    def _make_agreement_finding(
        self, dup_count: int, total_findings: int
    ) -> AuditFinding:
        """Create a positive finding noting cross-auditor agreement."""
        return AuditFinding(
            schema_version="1.0",
            finding_id=f"rt_agr_{datetime.now(timezone.utc).strftime('%H%M%S')}",
            source_agent="Red Team Auditor Agent",
            source_agent_id="V8-RED",
            run_id=self.run_id,
            category=FindingCategory.OTHER,
            severity=1,
            tier=FindingTier.LOW,
            evidence=f"{dup_count} duplicate groups found across {total_findings} total findings",
            explanation=f"{dup_count} issues were independently identified by multiple auditors. "
                        f"This shows cross-auditor agreement and increases confidence in those findings.",
            recommendation="No action needed. Cross-auditor agreement is a positive signal.",
            resume_location=ResumeLocation(section="full_resume"),
            confidence=0.95,
            traceability=Traceability(
                agent_version="red_team_v1.0",
                produced_at=datetime.now(timezone.utc).isoformat(),
            ),
            validation_status=FindingValidationStatus.VALIDATED,
        )

    def _make_integrity_finding(self, count: int, issue_type: str) -> AuditFinding:
        """Create a finding about overall audit integrity."""
        return AuditFinding(
            schema_version="1.0",
            finding_id=f"rt_int_{issue_type}_{count}",
            source_agent="Red Team Auditor Agent",
            source_agent_id="V8-RED",
            run_id=self.run_id,
            category=FindingCategory.OTHER,
            severity=4,
            tier=FindingTier.HIGH,
            evidence=f"{count} {issue_type} issue(s) detected across all auditors",
            explanation=f"The audit process has {count} {issue_type} issue(s). This affects "
                        f"the overall integrity of the audit findings.",
            recommendation="Review and fix the flagged issues before presenting findings to the candidate.",
            resume_location=ResumeLocation(section="full_resume"),
            confidence=0.9,
            traceability=Traceability(
                agent_version="red_team_v1.0",
                produced_at=datetime.now(timezone.utc).isoformat(),
            ),
            validation_status=FindingValidationStatus.VALIDATED,
        )

    def _generate_report_id(self, resume: ResumeObject) -> str:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        h = hashlib.md5(f"{resume.resume_id}_{ts}".encode()).hexdigest()[:6]
        return f"red_{ts}_{h}"
