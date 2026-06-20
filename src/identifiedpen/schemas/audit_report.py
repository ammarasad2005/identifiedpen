"""Audit Report schema (V7 F).

The single deliverable that crosses the pipeline boundary back to the user.
Aggregates everything: audit findings, validation results, optimization
recommendations, a reference to the Optimized Resume, unresolved conflicts,
degraded agents, and the final format check.

Stability: Evolving (V7 H.1) — will grow in V2 as new features land.
Schema version: 1.0

Dependencies: resume.py (StructuralStatus), finding.py (AuditFinding),
              validation.py (ValidationResult),
              recommendation.py (OptimizationRecommendation)
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator

from .finding import AuditFinding, FindingTier
from .recommendation import OptimizationRecommendation
from .resume import StructuralStatus
from .validation import ValidationResult


class ConfidenceSummary(BaseModel):
    """Counts of findings by confidence level.

    high: confidence >= 0.8
    medium: 0.5 <= confidence < 0.8
    low: confidence < 0.5
    """

    high: int = Field(..., ge=0, description="Findings with confidence >= 0.8")
    medium: int = Field(..., ge=0, description="Findings with confidence 0.5-0.8")
    low: int = Field(..., ge=0, description="Findings with confidence < 0.5")

    @classmethod
    def empty(cls) -> "ConfidenceSummary":
        """Create an empty confidence summary (no findings)."""
        return cls(high=0, medium=0, low=0)


class ConflictResolution(str, Enum):
    """How a conflict between findings was resolved (V9 E)."""

    TIER_HIERARCHY = "tier_hierarchy"
    """Higher-tier finding won (Critical > High > Medium > Low)."""

    FABRICATION_WINS = "fabrication_wins"
    """Fabrication risk verdict overrode a generator recommendation."""

    SPECIFIC_WINS = "specific_wins"
    """More specific finding (precise location) won."""

    RECENCY_WINS = "recency_wins"
    """Timeline Integrity finding won on a recency matter."""

    UNRESOLVED = "unresolved"
    """Conflict could not be auto-resolved; surfaced to candidate."""


class ConflictEntry(BaseModel):
    """A conflict between findings, surfaced to the candidate for transparency."""

    conflict_id: str = Field(
        ..., min_length=1, description="Unique identifier for this conflict"
    )
    findings: list[str] = Field(
        ..., min_length=2, description="finding_ids in conflict (at least 2)"
    )
    description: str = Field(
        ..., min_length=1, description="Why these findings conflict"
    )
    resolution: Optional[ConflictResolution] = Field(
        None,
        description="How it was resolved (None if unresolved/surfaced to candidate)",
    )


class FinalFormatCheck(BaseModel):
    """Result of the closed-loop re-check (V2 feature; null in V1).

    The Output Formatting Agent re-runs ATS Hygiene checks against the
    output PDF to verify it passes the same checks the input was audited
    against.
    """

    ats_hygiene_score: int = Field(
        ..., ge=0, le=100, description="ATS hygiene score 0-100"
    )
    parseability_risk: str = Field(
        ..., description="Risk level: 'low', 'medium', or 'high'"
    )
    passes: bool = Field(
        ..., description="Does the output PDF pass ATS safety checks?"
    )
    checked_at: str = Field(
        ..., description="ISO 8601 timestamp when the check ran"
    )


class RunMetadata(BaseModel):
    """Metadata about the run that produced this report."""

    run_id: str = Field(..., min_length=1, description="Run identifier")
    candidate_id: str = Field(..., min_length=1, description="resume_id")
    target_jd_id: Optional[str] = Field(
        None, description="jd_id, if a JD was provided"
    )
    schema_version: str = Field(
        "1.0", description="Contract version for this run"
    )


class AuditReport(BaseModel):
    """The composite audit report — the single user-facing deliverable (V7 F).

    Aggregates everything: audit findings, validation results, optimization
    recommendations, a reference to the Optimized Resume, unresolved
    conflicts, degraded agents, and the final format check.
    """

    schema_version: str = Field("1.0", description="Contract version")
    report_id: str = Field(
        ..., min_length=1, description="Unique identifier for this report"
    )
    run_metadata: RunMetadata = Field(..., description="Run context metadata")

    # Status flags
    structural_status: StructuralStatus = Field(
        ..., description="Did the audit run fully, partially, or fail?"
    )
    confidence_summary: ConfidenceSummary = Field(
        ..., description="Counts of high/medium/low confidence findings"
    )

    # Core content
    audit_findings: list[AuditFinding] = Field(
        default_factory=list, description="All findings, tiered"
    )
    validation_results: list[ValidationResult] = Field(
        default_factory=list, description="VP1 and VP2 results"
    )
    optimization_recommendations: list[OptimizationRecommendation] = Field(
        default_factory=list, description="All recommendations"
    )
    optimized_resume_ref: Optional[str] = Field(
        None, description="optimized_resume_id, if optimization ran"
    )

    # Transparency
    unresolved_conflicts: list[ConflictEntry] = Field(
        default_factory=list,
        description="Conflicts surfaced to candidate",
    )
    degraded_agents: list[str] = Field(
        default_factory=list,
        description="agent_ids that ran in degraded mode",
    )

    # Final integrity check (V2 feature; null in V1)
    final_format_check: Optional[FinalFormatCheck] = Field(
        None, description="Closed-loop re-check result"
    )

    # Timestamps
    audit_started_at: str = Field(
        ..., description="ISO 8601 timestamp when audit phase started"
    )
    audit_completed_at: str = Field(
        ..., description="ISO 8601 timestamp when audit phase completed"
    )
    optimization_started_at: Optional[str] = Field(
        None, description="ISO 8601 timestamp when optimization started"
    )
    optimization_completed_at: Optional[str] = Field(
        None, description="ISO 8601 timestamp when optimization completed"
    )
    report_generated_at: str = Field(
        ..., description="ISO 8601 timestamp when the report was generated"
    )
