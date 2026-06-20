"""ATS Auditor component-local models.

ATSAuditReport and ATSSubScore are specific to the ATS Auditor agent.
They are NOT part of the global data contract (schemas/). The system-
wide contract is list[AuditFinding] wrapped in AgentResult. The
ATSAuditReport is a convenience wrapper that includes scoring.

Dependencies: schemas.finding (AuditFinding)
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator

from identifiedpen.schemas import AuditFinding


class ATSStatus(str, Enum):
    """Overall ATS pass/fail status."""

    PASS = "pass"
    WARNING = "warning"
    FAIL = "fail"


class ATSSubScore(BaseModel):
    """Score for a single ATS dimension."""

    dimension: str = Field(..., description="Dimension name (e.g., 'ats_readability')")
    score: int = Field(..., ge=0, le=100, description="Dimension score 0-100")
    weight: float = Field(..., ge=0.0, le=1.0, description="Weight in overall score")
    status: ATSStatus = Field(..., description="Pass, warning, or fail for this dimension")
    findings_count: int = Field(..., ge=0, description="Total findings in this dimension")
    critical_count: int = Field(..., ge=0, description="Critical findings in this dimension")


class ATSAuditReport(BaseModel):
    """Complete ATS audit report produced by the ATS Auditor Agent.

    Contains the overall ATS score, dimension subscores, confidence,
    all findings, and a human-readable summary.
    """

    schema_version: str = Field("1.0", description="ATS report version")
    report_id: str = Field(..., min_length=1, description="Unique report identifier")
    resume_id: str = Field(..., min_length=1, description="Resume being audited")
    run_id: str = Field(..., min_length=1, description="Run identifier")
    audit_timestamp: str = Field(..., description="ISO 8601 timestamp")
    overall_score: int = Field(..., ge=0, le=100, description="Weighted ATS score 0-100")
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="Confidence in the audit result"
    )
    subscores: dict[str, ATSSubScore] = Field(
        default_factory=dict, description="Per-dimension scores"
    )
    findings: list[AuditFinding] = Field(
        default_factory=list, description="All audit findings"
    )
    status: ATSStatus = Field(..., description="Overall pass/warning/fail status")
    summary: str = Field(..., description="Human-readable audit summary")

    @property
    def passed(self) -> bool:
        """True if the resume passes ATS screening (score >= 80)."""
        return self.overall_score >= 80
