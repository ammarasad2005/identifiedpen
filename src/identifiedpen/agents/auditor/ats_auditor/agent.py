"""ATS Auditor Agent — the main entry point for ATS auditing.

Consumes a ResumeObject and produces an ATSAuditReport with an overall
ATS score (0-100), dimension subscores, confidence, and structured
findings.

The agent also provides a `run()` method that returns findings wrapped
in an AgentResult, for integration with the orchestration system.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone

from identifiedpen.schemas import (
    AgentError,
    AgentErrorType,
    AgentResult,
    AuditFinding,
    FindingCategory,
    FindingTier,
    FindingValidationStatus,
    ResumeLocation,
    ResumeObject,
    ResultType,
    StructuralStatus,
    Traceability,
)

from .models import ATSAuditReport, ATSStatus, ATSSubScore
from .rule_engine import ATSRuleEngine
from .scoring import (
    compute_confidence,
    compute_overall_score,
    compute_subscore,
    generate_summary,
    get_overall_status,
)

logger = logging.getLogger(__name__)


class ATSAuditorAgent:
    """Agent that evaluates a ResumeObject against ATS standards.

    Usage:
        agent = ATSAuditorAgent()
        report = agent.audit(resume)
        print(report.overall_score)
        print(report.status)
        for finding in report.findings:
            print(f"  [{finding.tier}] {finding.explanation}")
    """

    def __init__(self, run_id: str = "run_ats"):
        self.run_id = run_id
        self.engine = ATSRuleEngine()

    def audit(self, resume: ResumeObject) -> ATSAuditReport:
        """Run the full ATS audit on a resume.

        Args:
            resume: The ResumeObject to audit.

        Returns:
            ATSAuditReport with score, subscores, findings, and summary.
        """
        report_id = self._generate_report_id(resume)
        audit_timestamp = datetime.now(timezone.utc).isoformat()

        # Run all rules
        engine_result = self.engine.evaluate(resume)
        findings = engine_result.findings

        # Group findings by dimension
        findings_by_dim = self.engine.get_findings_by_dimension(findings)

        # Compute subscores for all dimensions (even those with no findings)
        subscores: dict[str, ATSSubScore] = {}
        for dimension in self._all_dimensions():
            dim_findings = findings_by_dim.get(dimension, [])
            subscores[dimension] = compute_subscore(dimension, dim_findings)

        # Compute overall score
        overall_score = compute_overall_score(subscores)

        # Compute confidence
        structural_ok = resume.structural_status == StructuralStatus.OK
        confidence = compute_confidence(findings, structural_ok)

        # Determine overall status
        status = get_overall_status(overall_score)

        # Generate summary
        summary = generate_summary(overall_score, status, subscores, findings)

        return ATSAuditReport(
            schema_version="1.0",
            report_id=report_id,
            resume_id=resume.resume_id,
            run_id=self.run_id,
            audit_timestamp=audit_timestamp,
            overall_score=overall_score,
            confidence=confidence,
            subscores=subscores,
            findings=findings,
            status=status,
            summary=summary,
        )

    def run(self, resume: ResumeObject) -> AgentResult:
        """System-contract interface: returns AgentResult with findings.

        This is the method the Orchestrator calls. It wraps the audit
        findings in an AgentResult envelope.
        """
        try:
            report = self.audit(resume)

            return AgentResult(
                schema_version="1.0",
                agent_id="V8-ATS",
                run_id=self.run_id,
                result_type=ResultType.FINDINGS,
                findings=report.findings,
                confidence=report.confidence,
                traceability=Traceability(
                    agent_version="ats_auditor_v1.0",
                    produced_at=report.audit_timestamp,
                ),
            )
        except Exception as e:
            logger.error("ATS audit failed: %s", e)
            return AgentResult(
                schema_version="1.0",
                agent_id="V8-ATS",
                run_id=self.run_id,
                result_type=ResultType.FINDINGS,
                confidence=0.0,
                traceability=Traceability(
                    agent_version="ats_auditor_v1.0",
                    produced_at=datetime.now(timezone.utc).isoformat(),
                ),
                error=AgentError(
                    error_type=AgentErrorType.INTERNAL,
                    message=f"ATS audit failed: {e}",
                    recoverable=True,
                ),
            )

    def _all_dimensions(self) -> list[str]:
        """Return all scoring dimensions in weight order."""
        from .scoring import DIMENSION_WEIGHTS
        return list(DIMENSION_WEIGHTS.keys())

    def _generate_report_id(self, resume: ResumeObject) -> str:
        """Generate a unique report ID."""
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        hash_part = hashlib.md5(
            f"{resume.resume_id}_{timestamp}".encode()
        ).hexdigest()[:6]
        return f"ats_{timestamp}_{hash_part}"
