"""Technical Auditor Agent — evaluates technical credibility of a resume.

Consumes a ResumeObject and produces a TechnicalAuditReport with an
overall credibility score (0-100), dimension subscores, confidence,
and structured findings.

The agent also provides a run() method returning AgentResult for
orchestration integration.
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
    ResumeObject,
    ResultType,
    StructuralStatus,
    Traceability,
)

from .models import TechnicalAuditReport, TechnicalStatus, TechnicalSubScore
from .rule_engine import TechnicalRuleEngine
from .scoring import (
    compute_confidence,
    compute_overall_score,
    compute_subscore,
    generate_summary,
    get_overall_status,
)

logger = logging.getLogger(__name__)


class TechnicalAuditorAgent:
    """Agent that evaluates technical credibility of a resume.

    Usage:
        agent = TechnicalAuditorAgent()
        report = agent.audit(resume)
        print(report.overall_score)
    """

    def __init__(self, run_id: str = "run_tech"):
        self.run_id = run_id
        self.engine = TechnicalRuleEngine()

    def audit(self, resume: ResumeObject) -> TechnicalAuditReport:
        """Run the full technical audit."""
        report_id = self._generate_report_id(resume)
        timestamp = datetime.now(timezone.utc).isoformat()

        engine_result = self.engine.evaluate(resume)
        findings = engine_result.findings

        findings_by_dim = self.engine.get_findings_by_dimension(findings)

        subscores: dict[str, TechnicalSubScore] = {}
        for dimension in self._all_dimensions():
            dim_findings = findings_by_dim.get(dimension, [])
            subscores[dimension] = compute_subscore(dimension, dim_findings)

        overall = compute_overall_score(subscores)
        confidence = compute_confidence(findings, bool(resume.experience))
        status = get_overall_status(overall)
        summary = generate_summary(overall, status, subscores, findings)

        return TechnicalAuditReport(
            schema_version="1.0",
            report_id=report_id,
            resume_id=resume.resume_id,
            run_id=self.run_id,
            audit_timestamp=timestamp,
            overall_score=overall,
            confidence=confidence,
            subscores=subscores,
            findings=findings,
            status=status,
            summary=summary,
        )

    def run(self, resume: ResumeObject) -> AgentResult:
        """System-contract interface for orchestration."""
        try:
            report = self.audit(resume)
            return AgentResult(
                schema_version="1.0",
                agent_id="V8-TECH",
                run_id=self.run_id,
                result_type=ResultType.FINDINGS,
                findings=report.findings,
                confidence=report.confidence,
                traceability=Traceability(
                    agent_version="tech_auditor_v1.0",
                    produced_at=report.audit_timestamp,
                ),
            )
        except Exception as e:
            logger.error("Technical audit failed: %s", e)
            return AgentResult(
                schema_version="1.0",
                agent_id="V8-TECH",
                run_id=self.run_id,
                result_type=ResultType.FINDINGS,
                confidence=0.0,
                traceability=Traceability(
                    agent_version="tech_auditor_v1.0",
                    produced_at=datetime.now(timezone.utc).isoformat(),
                ),
                error=AgentError(
                    error_type=AgentErrorType.INTERNAL,
                    message=f"Technical audit failed: {e}",
                    recoverable=True,
                ),
            )

    def _all_dimensions(self) -> list[str]:
        from .scoring import DIMENSION_WEIGHTS
        return list(DIMENSION_WEIGHTS.keys())

    def _generate_report_id(self, resume: ResumeObject) -> str:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        h = hashlib.md5(f"{resume.resume_id}_{ts}".encode()).hexdigest()[:6]
        return f"tech_{ts}_{h}"
