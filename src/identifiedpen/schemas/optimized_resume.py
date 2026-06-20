"""Optimized Resume schema (V7 E).

The final output of the Optimizer pipeline. Contains the optimized resume
content (same structure as ResumeObject), a diff against the original, a
summary of applied levers, a list of unactioned findings, and a
verification summary.

Stability: Evolving (V7 H.1) — will grow in V2 as new features land.
Schema version: 1.0

Dependencies: resume.py (ResumeObject), finding.py (ResumeLocation),
              recommendation.py (ChangeType, Lever, VerificationStatus)
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator

from .finding import ResumeLocation
from .recommendation import ChangeType, Lever, VerificationStatus
from .resume import ResumeObject


class UnactionedReason(str, Enum):
    """Why a finding was not acted on by the Optimizer."""

    INFORMATIONAL = "informational"
    """Finding is informational; no Optimizer action possible."""

    CANDIDATE_DECLINED = "candidate_declined"
    """Candidate was asked for input and declined or timed out."""

    LOW_CONFIDENCE = "low_confidence"
    """Finding has low confidence; not safe to auto-act on."""

    CONFLICT_UNRESOLVED = "conflict_unresolved"
    """Finding is in an unresolved conflict; candidate must decide."""


class DiffEntry(BaseModel):
    """A single change in the diff against the original resume.

    Each DiffEntry corresponds to one applied OptimizationRecommendation.
    """

    change_id: str = Field(
        ..., min_length=1, description="Unique identifier within this optimized resume"
    )
    recommendation_id: str = Field(
        ..., min_length=1, description="Which recommendation produced this change"
    )
    location: ResumeLocation = Field(..., description="Where in the resume")
    change_type: ChangeType = Field(..., description="Type of change")
    original_content: Optional[str] = Field(
        None, description="Original content (None if added)"
    )
    new_content: Optional[str] = Field(
        None, description="New content (None if removed)"
    )
    lever_applied: Lever = Field(..., description="Which optimization lever was applied")
    source_finding_id: str = Field(
        ..., min_length=1, description="Which audit finding triggered this"
    )
    verification_status: VerificationStatus = Field(
        ..., description="Verifier verdict for this change"
    )
    verifier_notes: Optional[str] = Field(
        None, description="Verifier notes, if flagged or rejected"
    )


class UnactionedFinding(BaseModel):
    """A finding that the Optimizer did not act on, with a reason."""

    finding_id: str = Field(
        ..., min_length=1, description="The finding that was not acted on"
    )
    reason: UnactionedReason = Field(..., description="Why it was not acted on")
    notes: Optional[str] = Field(None, description="Additional context")


class VerificationSummary(BaseModel):
    """Summary of verification results across all recommendations."""

    total_recommendations: int = Field(
        ..., ge=0, description="Total recommendations produced"
    )
    approved: int = Field(..., ge=0, description="Number approved by the Verifier")
    flagged: int = Field(..., ge=0, description="Number flagged (surfaced to candidate)")
    rejected: int = Field(..., ge=0, description="Number rejected (reversed)")
    flagged_recommendation_ids: list[str] = Field(
        default_factory=list,
        description="IDs of flagged recommendations",
    )

    @model_validator(mode="after")
    def counts_must_sum_to_total(self) -> "VerificationSummary":
        """approved + flagged + rejected must equal total_recommendations."""
        total = self.approved + self.flagged + self.rejected
        if total != self.total_recommendations:
            raise ValueError(
                f"approved ({self.approved}) + flagged ({self.flagged}) + "
                f"rejected ({self.rejected}) = {total}, "
                f"but total_recommendations is {self.total_recommendations}"
            )
        return self

    @classmethod
    def empty(cls) -> "VerificationSummary":
        """Create an empty verification summary (no recommendations)."""
        return cls(
            total_recommendations=0,
            approved=0,
            flagged=0,
            rejected=0,
            flagged_recommendation_ids=[],
        )


class OptimizedResume(BaseModel):
    """The final output of the Optimizer pipeline (V7 E).

    Contains the optimized resume content, a diff against the original,
    a summary of applied levers, unactioned findings, and a verification
    summary.
    """

    schema_version: str = Field("1.0", description="Contract version")
    optimized_resume_id: str = Field(
        ..., min_length=1, description="Unique identifier"
    )
    source_resume_id: str = Field(
        ..., min_length=1, description="The original ResumeObject's resume_id"
    )
    run_id: str = Field(
        ..., min_length=1, description="Run identifier, echoed from RunContext"
    )
    optimized_at: str = Field(
        ..., description="ISO 8601 timestamp when optimization completed"
    )

    # The final resume content (same structure as ResumeObject)
    content: ResumeObject = Field(..., description="Optimized resume content")

    # What changed and why
    diff_against_original: list[DiffEntry] = Field(
        default_factory=list, description="Per-change record"
    )
    applied_levers_summary: dict[str, int] = Field(
        default_factory=dict, description="Lever name -> count"
    )
    unactioned_findings: list[UnactionedFinding] = Field(
        default_factory=list,
        description="Findings not acted on, with reasons",
    )

    # Verification summary
    verification_summary: VerificationSummary = Field(
        ..., description="How many recommendations were approved/flagged/rejected"
    )

    # Output artifact
    output_pdf_ref: Optional[str] = Field(
        None, description="Path to the rendered PDF file"
    )
