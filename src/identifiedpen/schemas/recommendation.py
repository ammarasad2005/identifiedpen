"""Optimization Recommendation schema (V7 D).

The atomic unit of the optimizer pipeline. Every Optimizer generator
agent produces a list of recommendations; the optimized resume is a list
of applied (verified) recommendations.

Stability: Mostly Stable (V7 H.1)
Schema version: 1.0

Dependencies: common.py (Traceability), finding.py (ResumeLocation)
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator

from .common import Traceability
from .finding import ResumeLocation


class Lever(str, Enum):
    """Optimization lever applied to produce this recommendation.

    Maps to the 8 levers defined in V1 F.2.
    """

    REWORDING = "rewording"
    REFRAMING = "reframing"
    CONDENSING = "condensing"
    EXPANDING = "expanding"
    KEYWORD_INJECTION = "keyword_injection"
    CONTEXT_ADDING = "context_adding"
    FORMATTING = "formatting"
    RESTRUCTURING = "restructuring"


class ChangeType(str, Enum):
    """Type of content change in a recommendation."""

    REWRITTEN = "rewritten"
    INJECTED = "injected"
    REORDERED = "reordered"
    REMOVED = "removed"
    ADDED = "added"


class VerificationStatus(str, Enum):
    """Verification status set by the Fabrication Risk Verifier.

    A recommendation starts as PENDING. The Verifier updates it to
    APPROVED, FLAGGED, or REJECTED. The Verifier's judgment is final.
    """

    PENDING = "pending"
    """Not yet checked by the Verifier."""

    APPROVED = "approved"
    """Verifier confirmed the change is safe. Will be applied."""

    FLAGGED = "flagged"
    """Verifier found the change suspicious. Surfaced to candidate for manual review."""

    REJECTED = "rejected"
    """Verifier found fabrication. Change reversed; original preserved."""


class ChangeRecord(BaseModel):
    """The actual content change: original + new.

    For rewrites: both original_content and new_content are set.
    For additions: only new_content is set (original_content is None).
    For removals: only original_content is set (new_content is None).
    """

    original_content: Optional[str] = Field(
        None, description="Original content (None if this is an addition)"
    )
    new_content: Optional[str] = Field(
        None, description="New content (None if this is a removal)"
    )
    change_type: ChangeType = Field(..., description="Type of change")

    @model_validator(mode="after")
    def at_least_one_content_field(self) -> "ChangeRecord":
        """At least one of original_content or new_content must be present."""
        if self.original_content is None and self.new_content is None:
            raise ValueError(
                "At least one of original_content or new_content must be present"
            )
        return self

    @model_validator(mode="after")
    def change_type_content_consistency(self) -> "ChangeRecord":
        """change_type must be consistent with which content fields are present."""
        if self.change_type == ChangeType.ADDED and self.original_content is not None:
            raise ValueError("Added changes should not have original_content set")
        if self.change_type == ChangeType.REMOVED and self.new_content is not None:
            raise ValueError("Removed changes should not have new_content set")
        return self


class OptimizationRecommendation(BaseModel):
    """An optimization recommendation (V7 D).

    Produced by Optimizer generator agents (e.g., Bullet Rewriting Agent).
    Consumed by the Fabrication Risk Verifier. The Verifier updates
    verification_status from PENDING to APPROVED/FLAGGED/REJECTED.
    """

    schema_version: str = Field("1.0", description="Contract version")
    recommendation_id: str = Field(
        ..., min_length=1, description="Unique identifier within this run"
    )
    source_agent: str = Field(
        ..., min_length=1, description="Generator agent name"
    )
    run_id: str = Field(
        ..., min_length=1, description="Run identifier, echoed from RunContext"
    )

    # Target: what's being changed
    target: ResumeLocation = Field(
        ..., description="Location of the content being changed"
    )

    # The change itself
    lever: Lever = Field(..., description="Optimization lever applied")
    change: ChangeRecord = Field(..., description="The content change record")

    # Why and where from
    rationale: str = Field(
        ..., min_length=1, description="Why this change improves the resume"
    )
    source_finding_id: Optional[str] = Field(
        None,
        description="Which audit finding triggered this recommendation",
    )

    # Verification (filled by Fabrication Risk Verifier)
    verification_status: VerificationStatus = Field(
        VerificationStatus.PENDING,
        description="Verifier verdict (starts as PENDING)",
    )
    verifier_notes: Optional[str] = Field(
        None,
        description="Verifier explanation (required when flagged or rejected)",
    )
    verified_at: Optional[str] = Field(
        None,
        description="ISO 8601 timestamp when the verifier checked this",
    )

    # Traceability
    produced_at: str = Field(
        ..., description="ISO 8601 timestamp when the generator produced this"
    )
    traceability: Traceability = Field(
        ..., description="Reproducibility metadata"
    )

    @model_validator(mode="after")
    def notes_required_when_flagged_or_rejected(self) -> "OptimizationRecommendation":
        """If flagged or rejected, verifier_notes must be present."""
        if (
            self.verification_status
            in (VerificationStatus.FLAGGED, VerificationStatus.REJECTED)
            and self.verifier_notes is None
        ):
            raise ValueError(
                "verifier_notes is required when verification_status is "
                "'flagged' or 'rejected'"
            )
        return self

    @model_validator(mode="after")
    def verified_at_required_when_not_pending(self) -> "OptimizationRecommendation":
        """If verification is complete, verified_at must be set."""
        if (
            self.verification_status != VerificationStatus.PENDING
            and self.verified_at is None
        ):
            raise ValueError(
                "verified_at is required when verification_status is not 'pending'"
            )
        return self
