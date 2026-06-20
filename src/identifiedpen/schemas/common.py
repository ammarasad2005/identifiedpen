"""Common shared sub-types used across multiple schema files.

This module exists to prevent cross-file coupling for types that are
shared between schemas. Range and Traceability are used by ResumeObject,
AuditFinding, and OptimizationRecommendation — extracting them here means
those files don't depend on each other just for shared types.

Dependencies: None (innermost schema file).
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator


class Range(BaseModel):
    """Character offset range in raw_text.

    Used by ResumeObject.section_map and ResumeLocation.char_range.
    """

    start: int = Field(..., ge=0, description="Start character offset (inclusive)")
    end: int = Field(..., ge=0, description="End character offset (exclusive)")

    @field_validator("end")
    @classmethod
    def end_must_be_gte_start(cls, v: int, info) -> int:
        """Validate that end >= start."""
        start = info.data.get("start")
        if start is not None and v < start:
            raise ValueError(f"end ({v}) must be >= start ({start})")
        return v


class Traceability(BaseModel):
    """Reproducibility metadata for any agent-produced object.

    Used by AuditFinding, OptimizationRecommendation, and AgentResult.
    Carries the information needed to reproduce or debug a specific
    agent output.
    """

    agent_version: str = Field(..., description="Version of the agent that produced this object")
    produced_at: str = Field(..., description="ISO 8601 timestamp when the object was produced")
    call_id: Optional[str] = Field(
        None, description="LLM call identifier, if applicable (for debugging)"
    )
