"""JD Keyword List schema.

The structured keyword list extracted from a job description by the JD
Ingestion Agent. Consumed by the Synthesis Agent for keyword coverage
analysis (comparing resume keywords to JD keywords).

Stability: Mostly Stable (V7 H.1)
Schema version: 1.0

Dependencies: None
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class KeywordRequirement(str, Enum):
    """Whether a keyword is required or nice-to-have in the JD."""

    REQUIRED = "required"
    """JD explicitly marks this as required ('must-have', 'required', etc.)."""

    NICE_TO_HAVE = "nice_to_have"
    """JD marks this as preferred ('nice-to-have', 'preferred', 'a plus')."""

    UNSPECIFIED = "unspecified"
    """JD does not explicitly classify this keyword's requirement level."""


class JDKeyword(BaseModel):
    """A single keyword extracted from a job description."""

    term: str = Field(..., min_length=1, description="The keyword as it appears in the JD")
    canonical_form: str = Field(
        ..., min_length=1, description="Canonical form (e.g., 'ReactJS' -> 'React')"
    )
    frequency: int = Field(
        ..., ge=1, description="Number of times the keyword appears in the JD"
    )
    requirement: KeywordRequirement = Field(
        KeywordRequirement.UNSPECIFIED,
        description="Whether the JD marks this as required or nice-to-have",
    )


class JDKeywordList(BaseModel):
    """Structured keyword list extracted from a job description.

    Produced by the JD Ingestion Agent (V8 A.2). Consumed by the Synthesis
    Agent (V8 A.5) for keyword coverage analysis.
    """

    schema_version: str = Field("1.0", description="Contract version")
    jd_id: str = Field(..., min_length=1, description="Unique identifier for this JD")
    source_text_ref: Optional[str] = Field(
        None, description="Reference to the source JD text, if persisted"
    )
    extracted_at: str = Field(
        ..., description="ISO 8601 timestamp of when keyword extraction ran"
    )
    keywords: list[JDKeyword] = Field(
        default_factory=list, description="Extracted keywords"
    )
