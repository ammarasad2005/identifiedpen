"""Validation Result schema (V7 C).

Produced at validation points (VP1 structural integrity, VP2 fabrication
gate) and consumed by the Orchestrator to decide whether to proceed.
Also included in the final Audit Report for transparency.

Stability: Mostly Stable (V7 H.1)
Schema version: 1.0

Dependencies: finding.py (FindingTier)
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator

from .finding import FindingTier


class ValidationType(str, Enum):
    """Type of validation performed at a validation point."""

    STRUCTURAL_INTEGRITY = "structural_integrity"
    """VP1: Did ingestion succeed? Are sections extractable?"""

    FABRICATION_GATE = "fabrication_gate"
    """VP2: Did the Verifier catch fabrications in generator output?"""

    CONFIDENCE_CHECK = "confidence_check"
    """V2: Are low-confidence findings flagged before action?"""

    DEDUP_CONFLICT = "dedup_conflict"
    """V2: Were duplicate/conflicting findings resolved?"""


class ValidationResult(BaseModel):
    """Result of a validation check at a validation point (V7 C).

    The Orchestrator uses `passed` to decide whether to proceed to the
    next phase. If `passed` is False, `severity_if_failed` must be set
    so the Orchestrator can decide between halt and degraded-continue.
    """

    schema_version: str = Field("1.0", description="Contract version")
    validation_id: str = Field(
        ..., min_length=1, description="Unique identifier within this run"
    )
    run_id: str = Field(
        ..., min_length=1, description="Run identifier, echoed from RunContext"
    )
    validated_object_ref: str = Field(
        ...,
        description="Reference to the validated object (e.g., resume_id, recommendation_id)",
    )
    validation_type: ValidationType = Field(
        ..., description="Type of validation performed"
    )
    validator_agent: str = Field(
        ..., min_length=1, description="Which agent or component performed the validation"
    )
    passed: bool = Field(..., description="Did the validation pass?")
    severity_if_failed: Optional[FindingTier] = Field(
        None,
        description="Severity of failure (required when passed=False)",
    )
    notes: str = Field(
        ..., min_length=1, description="Human-readable explanation of the result"
    )
    affected_findings: Optional[list[str]] = Field(
        None,
        description="finding_ids affected by this validation, if applicable",
    )
    timestamp: str = Field(
        ..., description="ISO 8601 timestamp when the validation ran"
    )

    @model_validator(mode="after")
    def severity_required_on_failure(self) -> "ValidationResult":
        """If validation failed, severity_if_failed must be set."""
        if not self.passed and self.severity_if_failed is None:
            raise ValueError(
                "severity_if_failed is required when passed=False"
            )
        return self
