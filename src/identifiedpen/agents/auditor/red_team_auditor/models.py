"""Red Team Auditor component-local models.

RedTeamAuditReport evaluates the QUALITY of the audit process, not
the resume. A high score means the audit findings are reliable,
consistent, and well-supported. A low score means the audit has
problems (contradictions, unsupported claims, hallucinations).

Dependencies: schemas (AuditFinding, ResumeObject)
              ats_auditor.models (ATSAuditReport)
              technical_auditor.models (TechnicalAuditReport)
              recruiter_auditor.models (RecruiterAuditReport)
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from identifiedpen.schemas import AuditFinding, ResumeObject


class RedTeamStatus(str, Enum):
    """Overall audit reliability status."""

    PASS = "pass"
    """Audit findings are reliable and consistent."""

    WARNING = "warning"
    """Some audit issues detected; findings are mostly reliable."""

    FAIL = "fail"
    """Significant audit problems; findings may be unreliable."""


class RedTeamSubScore(BaseModel):
    """Score for a single Red Team dimension."""

    dimension: str = Field(..., description="Dimension name")
    score: int = Field(..., ge=0, le=100, description="Dimension score 0-100")
    weight: float = Field(..., ge=0.0, le=1.0, description="Weight in overall score")
    status: RedTeamStatus = Field(..., description="Pass, warning, or fail")
    findings_count: int = Field(..., ge=0, description="Total findings in this dimension")
    critical_count: int = Field(..., ge=0, description="Critical findings")


class RedTeamInput(BaseModel):
    """Input to the Red Team Auditor: all three audit reports + the resume.

    The Red Team Auditor needs all three reports to cross-validate
    findings across auditors. It also needs the resume to verify
    that findings' evidence actually exists in the resume.
    """

    resume: ResumeObject = Field(..., description="The original resume being audited")
    ats_findings: list[AuditFinding] = Field(
        default_factory=list, description="Findings from ATS Auditor"
    )
    technical_findings: list[AuditFinding] = Field(
        default_factory=list, description="Findings from Technical Auditor"
    )
    recruiter_findings: list[AuditFinding] = Field(
        default_factory=list, description="Findings from Recruiter Auditor"
    )

    @property
    def all_findings(self) -> list[AuditFinding]:
        """All findings from all three auditors, combined."""
        return self.ats_findings + self.technical_findings + self.recruiter_findings

    @property
    def total_finding_count(self) -> int:
        return len(self.all_findings)


class DuplicateGroup(BaseModel):
    """A group of duplicate findings from different auditors."""

    group_id: str = Field(..., description="Unique group identifier")
    finding_ids: list[str] = Field(..., description="Finding IDs in this duplicate group")
    source_auditors: list[str] = Field(..., description="Which auditors produced these")
    category: str = Field(..., description="Shared category")
    resolution: str = Field(..., description="How the duplicate was resolved")


class ContradictionPair(BaseModel):
    """A pair of contradictory findings from different auditors."""

    contradiction_id: str = Field(..., description="Unique identifier")
    finding_a_id: str = Field(..., description="First finding ID")
    finding_b_id: str = Field(..., description="Second finding ID")
    auditor_a: str = Field(..., description="First auditor")
    auditor_b: str = Field(..., description="Second auditor")
    contradiction_type: str = Field(..., description="Type of contradiction")
    description: str = Field(..., description="Why they contradict")


class RedTeamAuditReport(BaseModel):
    """Complete Red Team audit report.

    Evaluates the quality and reliability of the audit process.
    A high score means the audit findings are trustworthy.
    A low score means the audit has problems.

    This report contains:
    - Red Team findings (issues with the audit, not the resume)
    - Duplicate groups (findings that say the same thing)
    - Contradiction pairs (findings that disagree)
    - Per-dimension scores for audit quality
    """

    schema_version: str = Field("1.0", description="Report version")
    report_id: str = Field(..., min_length=1, description="Unique report identifier")
    resume_id: str = Field(..., min_length=1, description="Resume being audited")
    run_id: str = Field(..., min_length=1, description="Run identifier")
    audit_timestamp: str = Field(..., description="ISO 8601 timestamp")

    # Overall audit quality score (higher = better audit)
    overall_score: int = Field(
        ..., ge=0, le=100,
        description="Audit quality score 0-100 (higher = more reliable audit)",
    )
    confidence: float = Field(
        ..., ge=0.0, le=1.0,
        description="Confidence in the Red Team assessment",
    )
    subscores: dict[str, RedTeamSubScore] = Field(default_factory=dict)

    # Red Team findings (issues with the audit process)
    findings: list[AuditFinding] = Field(
        default_factory=list,
        description="Red Team findings about audit quality issues",
    )

    # Cross-auditor analysis results
    duplicate_groups: list[DuplicateGroup] = Field(
        default_factory=list,
        description="Groups of duplicate findings across auditors",
    )
    contradiction_pairs: list[ContradictionPair] = Field(
        default_factory=list,
        description="Pairs of contradictory findings across auditors",
    )

    # Audit metadata
    total_auditor_findings: int = Field(
        ..., ge=0, description="Total findings from all three auditors"
    )
    total_red_team_findings: int = Field(
        ..., ge=0, description="Total Red Team findings about audit quality"
    )

    status: RedTeamStatus = Field(..., description="Overall audit reliability status")
    summary: str = Field(..., description="Human-readable summary")

    @property
    def passed(self) -> bool:
        """True if the audit is reliable (score >= 75)."""
        return self.overall_score >= 75
