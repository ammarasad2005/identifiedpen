"""Audit Synthesizer component-local models.

The CompositeAuditReport is the canonical output of the entire audit
pipeline. It is the ONLY audit report that downstream optimization
agents consume.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from identifiedpen.schemas import AuditFinding, ResumeLocation


class FindingStatus(str, Enum):
    """Lifecycle status of a finding in the composite report."""

    ACCEPTED = "accepted"
    """Finding is confirmed and will be acted on by the Optimizer."""

    ACCEPTED_WITH_WARNING = "accepted_with_warning"
    """Finding is accepted but has a Red Team warning; proceed with caution."""

    DISPUTED = "disputed"
    """Auditors disagree; candidate may need to resolve."""

    REJECTED = "rejected"
    """Finding was rejected by Red Team (hallucinated, unsupported, or overridden)."""

    DEFERRED = "deferred"
    """Finding is informational; no Optimizer action possible."""


class ConsensusLevel(str, Enum):
    """Level of cross-auditor agreement for a finding."""

    SINGLE_AUDITOR = "single_auditor"
    """Only one auditor flagged this issue."""

    DUAL_AUDITOR = "dual_auditor"
    """Two auditors independently flagged the same issue."""

    TRIPLE_AUDITOR = "triple_auditor"
    """All three auditors flagged the same issue."""

    RED_TEAM_VERIFIED = "red_team_verified"
    """Red Team confirmed the finding is well-supported."""

    RED_TEAM_CHALLENGED = "red_team_challenged"
    """Red Team flagged this finding as unsupported or hallucinated."""


class CompositeFinding(BaseModel):
    """A merged, resolved finding in the composite report.

    A CompositeFinding may originate from one or more auditor findings.
    It carries a canonical status, consensus level, trust score, and
    priority rank.
    """

    composite_id: str = Field(..., description="Unique ID in the composite report")
    canonical_finding: AuditFinding = Field(
        ..., description="The primary finding (highest tier/severity among sources)"
    )
    source_findings: list[AuditFinding] = Field(
        default_factory=list,
        description="All findings from all auditors that contributed to this composite",
    )
    source_auditors: list[str] = Field(
        default_factory=list,
        description="Names of auditors that produced source findings",
    )
    status: FindingStatus = Field(
        ..., description="Lifecycle status in the composite report"
    )
    consensus_level: ConsensusLevel = Field(
        ..., description="Level of cross-auditor agreement"
    )
    trust_score: float = Field(
        ..., ge=0.0, le=1.0,
        description="Aggregated trust score (confidence adjusted by Red Team)",
    )
    priority_rank: int = Field(
        ..., ge=1,
        description="Rank in the optimization queue (1 = highest priority)",
    )
    conflict_resolved: bool = Field(
        False, description="Whether a conflict was resolved to produce this finding"
    )
    conflict_resolution_note: Optional[str] = Field(
        None, description="How the conflict was resolved, if applicable"
    )


class OptimizationTask(BaseModel):
    """A task derived from an accepted composite finding for the Optimizer."""

    task_id: str = Field(..., description="Unique task identifier")
    composite_finding_id: str = Field(
        ..., description="The composite finding this task derives from"
    )
    finding_category: str = Field(..., description="Category of the finding")
    tier: str = Field(..., description="Tier of the finding")
    severity: int = Field(..., ge=1, le=5, description="Severity 1-5")
    target_location: ResumeLocation = Field(
        ..., description="Where in the resume the issue is"
    )
    recommendation: str = Field(
        ..., description="The recommendation from the canonical finding"
    )
    trust_score: float = Field(
        ..., ge=0.0, le=1.0, description="Trust score for prioritization"
    )
    priority_rank: int = Field(
        ..., ge=1, description="Priority in the optimization queue"
    )


class DuplicateGroupSummary(BaseModel):
    """Summary of a duplicate group found by Red Team."""

    group_id: str
    finding_ids: list[str]
    source_auditors: list[str]
    category: str
    resolution: str


class ContradictionSummary(BaseModel):
    """Summary of a contradiction found by Red Team."""

    contradiction_id: str
    finding_a_id: str
    finding_b_id: str
    auditor_a: str
    auditor_b: str
    contradiction_type: str
    description: str
    resolution: str


class ConfidenceMetrics(BaseModel):
    """Aggregated confidence metrics across all auditors."""

    ats_confidence: float = Field(..., ge=0.0, le=1.0)
    technical_confidence: float = Field(..., ge=0.0, le=1.0)
    recruiter_confidence: float = Field(..., ge=0.0, le=1.0)
    red_team_confidence: float = Field(..., ge=0.0, le=1.0)
    composite_confidence: float = Field(
        ..., ge=0.0, le=1.0,
        description="Weighted aggregate of all four confidence scores",
    )


class TrustMetrics(BaseModel):
    """Trust metrics derived from Red Team analysis."""

    red_team_audit_integrity: float = Field(
        ..., ge=0.0, le=1.0,
        description="Red Team's overall audit quality score / 100",
    )
    cross_auditor_agreement_rate: float = Field(
        ..., ge=0.0, le=1.0,
        description="Fraction of findings with dual+ auditor agreement",
    )
    hallucination_rate: float = Field(
        ..., ge=0.0, le=1.0,
        description="Fraction of findings flagged as hallucinated by Red Team",
    )
    contradiction_rate: float = Field(
        ..., ge=0.0, le=1.0,
        description="Fraction of findings involved in contradictions",
    )
    overall_trust: float = Field(
        ..., ge=0.0, le=1.0,
        description="Composite trust score for the entire audit",
    )


class CompositeAuditReport(BaseModel):
    """The canonical audit report — the ONLY report downstream agents consume.

    Produced by the Audit Synthesizer from all four audit reports.
    Contains merged findings, resolved conflicts, trust metrics, and
    the optimization queue.
    """

    schema_version: str = Field("1.0", description="Report version")
    report_id: str = Field(..., min_length=1, description="Unique report identifier")
    resume_id: str = Field(..., min_length=1, description="Resume being audited")
    run_id: str = Field(..., min_length=1, description="Run identifier")
    synthesized_at: str = Field(..., description="ISO 8601 timestamp")

    # Executive summary
    executive_summary: str = Field(..., description="Human-readable summary")
    overall_resume_score: int = Field(
        ..., ge=0, le=100,
        description="Composite resume quality score (avg of 3 auditors, adjusted by Red Team)",
    )

    # Findings categorized by lifecycle status
    priority_findings: list[CompositeFinding] = Field(
        default_factory=list,
        description="Top findings by priority (Critical/High, accepted)",
    )
    consensus_findings: list[CompositeFinding] = Field(
        default_factory=list,
        description="Findings with dual+ auditor agreement",
    )
    disputed_findings: list[CompositeFinding] = Field(
        default_factory=list,
        description="Findings where auditors disagree",
    )
    rejected_findings: list[CompositeFinding] = Field(
        default_factory=list,
        description="Findings rejected by Red Team (hallucinated/unsupported)",
    )
    deferred_findings: list[CompositeFinding] = Field(
        default_factory=list,
        description="Informational findings; no Optimizer action",
    )

    # All composite findings (superset of the above)
    all_findings: list[CompositeFinding] = Field(
        default_factory=list,
        description="All composite findings, regardless of status",
    )

    # Cross-auditor analysis
    duplicate_groups: list[DuplicateGroupSummary] = Field(default_factory=list)
    contradictions: list[ContradictionSummary] = Field(default_factory=list)

    # Metrics
    confidence_metrics: ConfidenceMetrics = Field(...)
    trust_metrics: TrustMetrics = Field(...)

    # Optimization queue (ordered by priority)
    optimization_queue: list[OptimizationTask] = Field(
        default_factory=list,
        description="Ordered queue of optimization tasks for the Optimizer pipeline",
    )

    # Counts
    total_auditor_findings: int = Field(..., ge=0)
    total_composite_findings: int = Field(..., ge=0)
    total_accepted: int = Field(..., ge=0)
    total_disputed: int = Field(..., ge=0)
    total_rejected: int = Field(..., ge=0)
    total_deferred: int = Field(..., ge=0)
