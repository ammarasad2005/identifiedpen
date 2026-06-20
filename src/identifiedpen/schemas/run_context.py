"""Run Context schema (V7 G.4).

The envelope that every agent receives. Carries the metadata that every
agent needs for traceability, without agents having to discover it.

Stability: Stable (V7 H.1)
Schema version: 1.0

Dependencies: None
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class PipelinePhase(str, Enum):
    """Which pipeline phase the agent is being invoked in."""

    INGESTION = "ingestion"
    AUDIT = "audit"
    VALIDATION = "validation"
    OPTIMIZATION = "optimization"
    REPORT = "report"


class RunContext(BaseModel):
    """The envelope that travels with every agent invocation (V7 G.4).

    Every agent receives the RunContext plus its specific inputs. The
    RunContext carries metadata that every agent needs for traceability.
    """

    schema_version: str = Field("1.0", description="Contract version")
    run_id: str = Field(
        ..., min_length=1, description="Unique identifier for this execution"
    )
    candidate_id: str = Field(
        ..., min_length=1, description="resume_id being processed"
    )
    target_jd_id: Optional[str] = Field(
        None, description="jd_id being matched against, if a JD was provided"
    )
    resume_ref: str = Field(
        ..., min_length=1, description="Reference to the ResumeObject"
    )
    jd_keywords_ref: Optional[str] = Field(
        None, description="Reference to the JD keyword list, if available"
    )
    phase: PipelinePhase = Field(
        ..., description="Which pipeline phase we're in"
    )
    invoked_at: str = Field(
        ..., description="ISO 8601 timestamp when this context was created"
    )
