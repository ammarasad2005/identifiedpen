"""Technical Auditor component-local models.

TechnicalAuditReport and TechnicalSubScore are specific to the Technical
Auditor agent. They are NOT part of the global data contract (schemas/).
The system-wide contract is list[AuditFinding] wrapped in AgentResult.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from identifiedpen.schemas import AuditFinding


class TechnicalStatus(str, Enum):
    """Overall technical credibility status."""

    PASS = "pass"
    WARNING = "warning"
    FAIL = "fail"


class TechnicalSubScore(BaseModel):
    """Score for a single technical dimension."""

    dimension: str = Field(..., description="Dimension name")
    score: int = Field(..., ge=0, le=100, description="Dimension score 0-100")
    weight: float = Field(..., ge=0.0, le=1.0, description="Weight in overall score")
    status: TechnicalStatus = Field(..., description="Pass, warning, or fail")
    findings_count: int = Field(..., ge=0, description="Total findings in this dimension")
    critical_count: int = Field(..., ge=0, description="Critical findings")


class TechnicalAuditReport(BaseModel):
    """Complete technical audit report produced by the Technical Auditor Agent."""

    schema_version: str = Field("1.0", description="Report version")
    report_id: str = Field(..., min_length=1, description="Unique report identifier")
    resume_id: str = Field(..., min_length=1, description="Resume being audited")
    run_id: str = Field(..., min_length=1, description="Run identifier")
    audit_timestamp: str = Field(..., description="ISO 8601 timestamp")
    overall_score: int = Field(..., ge=0, le=100, description="Weighted score 0-100")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence in result")
    subscores: dict[str, TechnicalSubScore] = Field(default_factory=dict)
    findings: list[AuditFinding] = Field(default_factory=list)
    status: TechnicalStatus = Field(..., description="Overall status")
    summary: str = Field(..., description="Human-readable summary")

    @property
    def passed(self) -> bool:
        return self.overall_score >= 75
