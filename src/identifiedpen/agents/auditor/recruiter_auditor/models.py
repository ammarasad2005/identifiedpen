"""Recruiter Auditor component-local models."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from identifiedpen.schemas import AuditFinding


class RecruiterStatus(str, Enum):
    """Overall recruiter screening status."""

    PASS = "pass"
    WARNING = "warning"
    FAIL = "fail"


class RecruiterSubScore(BaseModel):
    """Score for a single recruiter dimension."""

    dimension: str = Field(..., description="Dimension name")
    score: int = Field(..., ge=0, le=100, description="Dimension score 0-100")
    weight: float = Field(..., ge=0.0, le=1.0, description="Weight in overall score")
    status: RecruiterStatus = Field(..., description="Pass, warning, or fail")
    findings_count: int = Field(..., ge=0, description="Total findings")
    critical_count: int = Field(..., ge=0, description="Critical findings")


class RecruiterAuditReport(BaseModel):
    """Complete recruiter audit report."""

    schema_version: str = Field("1.0", description="Report version")
    report_id: str = Field(..., min_length=1, description="Unique report identifier")
    resume_id: str = Field(..., min_length=1, description="Resume being audited")
    run_id: str = Field(..., min_length=1, description="Run identifier")
    audit_timestamp: str = Field(..., description="ISO 8601 timestamp")
    overall_score: int = Field(..., ge=0, le=100, description="Weighted score 0-100")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence in result")
    subscores: dict[str, RecruiterSubScore] = Field(default_factory=dict)
    findings: list[AuditFinding] = Field(default_factory=list)
    status: RecruiterStatus = Field(..., description="Overall status")
    summary: str = Field(..., description="Human-readable summary")

    @property
    def passed(self) -> bool:
        return self.overall_score >= 70
