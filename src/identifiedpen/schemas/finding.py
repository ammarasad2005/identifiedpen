"""Audit Finding schema (V7 B).

The atomic unit of the audit pipeline. Every Auditor agent produces a list
of findings; the composite audit report is a list of findings. The finding
is the most important object in the system — get it right and everything
else composes.

Stability: Stable (V7 H.1) — the most stable object in the system.
Schema version: 1.0

Dependencies: common.py (Range)
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from .common import Range, Traceability


class FindingCategory(str, Enum):
    """Category that classifies the finding type for filtering and grouping."""

    PARSEABILITY = "parseability"
    KEYWORD = "keyword"
    BULLET = "bullet"
    METRIC = "metric"
    STRUCTURE = "structure"
    CONTACT = "contact"
    TIMELINE = "timeline"
    TITLE = "title"
    SCOPE = "scope"
    RED_FLAG = "red_flag"
    SIGNAL = "signal"
    OTHER = "other"


class FindingTier(str, Enum):
    """Cross-cutting importance level.

    Drives the strict-hierarchy conflict resolution model (V9 E.1):
    Critical > High > Medium > Low.
    """

    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class FindingValidationStatus(str, Enum):
    """Whether this finding has passed validation.

    Set by the validation layer (VP1, VP2, confidence checks).
    """

    VALIDATED = "validated"
    """Finding passed validation; safe to act on."""

    LOW_CONFIDENCE = "low_confidence"
    """Finding has low confidence; flagged for review."""

    CANDIDATE_CONFIRM = "candidate_confirm"
    """Finding requires candidate confirmation before action."""


class ResumeLocation(BaseModel):
    """Where in the resume a finding (or recommendation) applies."""

    section: str = Field(
        ..., min_length=1, description="Section name (e.g., 'Experience', 'Skills')"
    )
    role_index: Optional[int] = Field(
        None, ge=0, description="0-based role index, if in Experience"
    )
    bullet_index: Optional[int] = Field(
        None, ge=0, description="0-based bullet index, if in a role"
    )
    char_range: Optional[Range] = Field(
        None, description="Precise character range in raw_text"
    )


class AuditFinding(BaseModel):
    """An audit finding — the atomic unit of the audit pipeline (V7 B).

    Every Auditor agent produces a list of AuditFinding objects. The
    composite audit report is a list of AuditFinding objects.

    The 5 required fields (from the project brief) are:
    category, severity, evidence, explanation, recommendation.

    Stability: Stable (V7 H.1). The 5 required fields are the contract's
    load-bearing wall. Do not change them.
    """

    schema_version: str = Field("1.0", description="Contract version")

    # Identification
    finding_id: str = Field(
        ..., min_length=1, description="Unique identifier within this run"
    )
    source_agent: str = Field(
        ..., min_length=1, description="Agent name (e.g., 'ATS Hygiene Agent')"
    )
    source_agent_id: str = Field(
        ..., min_length=1, description="Agent identifier (e.g., 'V3-A.2')"
    )
    run_id: str = Field(
        ..., min_length=1, description="Run identifier, echoed from RunContext"
    )

    # The 5 required fields
    category: FindingCategory = Field(
        ..., description="Finding type for filtering and grouping"
    )
    severity: int = Field(
        ..., ge=1, le=5, description="Within-tier severity (1-5, 5 = most severe)"
    )
    tier: FindingTier = Field(
        ..., description="Cross-cutting importance level"
    )
    evidence: str = Field(
        ...,
        description="The specific resume content that triggered this finding",
    )
    explanation: str = Field(
        ...,
        description="What was found, stated factually (not prescriptive)",
    )
    recommendation: str = Field(
        ...,
        description="What the Optimizer could do about it (advisory, not mandatory)",
    )

    # Supporting fields
    resume_location: ResumeLocation = Field(
        ..., description="Where in the resume this finding applies"
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Agent self-assessed confidence (0.0-1.0)",
    )
    traceability: Traceability = Field(
        ..., description="Reproducibility metadata"
    )
    validation_status: FindingValidationStatus = Field(
        FindingValidationStatus.VALIDATED,
        description="Whether this finding passed validation",
    )
    conflicts_with: Optional[list[str]] = Field(
        None,
        description="finding_ids that this finding overrode in conflict resolution",
    )
