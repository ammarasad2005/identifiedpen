"""Resume Object schema (V7 A).

The canonical representation of a parsed resume. Produced by the Resume
Ingestion Agent and consumed by every Auditor agent. Also the base
against which the Optimizer's diff is computed.

Stability: Mostly Stable (V7 H.1)
Schema version: 1.0

Dependencies: common.py (Range)
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from .common import Range


class StructuralStatus(str, Enum):
    """Status of resume ingestion."""

    OK = "ok"
    """Ingestion succeeded; all sections extracted."""

    DEGRADED = "degraded"
    """Ingestion partially succeeded; some sections missing or corrupt."""

    FAILED = "failed"
    """Ingestion failed; no usable content extracted."""


class ContactBlock(BaseModel):
    """Contact information block from the resume header."""

    name: str = Field(..., min_length=1, description="Candidate's full name")
    email: str = Field(..., min_length=1, description="Email address")
    phone: Optional[str] = Field(None, description="Phone number")
    location: Optional[str] = Field(None, description="City, State or City, Country")
    linkedin_url: Optional[str] = Field(None, description="LinkedIn profile URL")
    github_url: Optional[str] = Field(None, description="GitHub profile URL")
    website_url: Optional[str] = Field(None, description="Personal website URL")


class Bullet(BaseModel):
    """A single bullet point within a role."""

    bullet_index: int = Field(..., ge=0, description="0-based index within the role")
    text: str = Field(..., description="The bullet text content")
    char_range: Optional[Range] = Field(None, description="Location in raw_text")


class Role(BaseModel):
    """A single role entry in the Experience section."""

    role_index: int = Field(..., ge=0, description="0-based index, most-recent-first")
    title: str = Field(..., min_length=1, description="Job title")
    company: str = Field(..., min_length=1, description="Company name")
    start_date: str = Field(..., description="Start date (YYYY-MM format)")
    end_date: str = Field(..., description="End date (YYYY-MM or 'present')")
    location: Optional[str] = Field(None, description="Work location")
    bullets: list[Bullet] = Field(
        default_factory=list, description="Bullet points for this role"
    )


class EducationEntry(BaseModel):
    """A single education entry."""

    institution: str = Field(..., min_length=1, description="School or university name")
    degree: str = Field(..., min_length=1, description="Degree type (e.g., B.S., M.S.)")
    field: Optional[str] = Field(None, description="Field of study")
    start_date: Optional[str] = Field(None, description="Start date (YYYY-MM)")
    end_date: Optional[str] = Field(None, description="End or expected graduation (YYYY-MM)")
    gpa: Optional[float] = Field(None, ge=0.0, le=4.0, description="GPA on 4.0 scale")
    coursework: Optional[list[str]] = Field(None, description="Relevant coursework list")


class SkillsSection(BaseModel):
    """Skills section, either grouped by category or flat list."""

    grouped: Optional[dict[str, list[str]]] = Field(
        None, description="Skills grouped by category, e.g. {'Languages': ['Go', 'Python']}"
    )
    flat: Optional[list[str]] = Field(
        None, description="Flat list of skills, used when not grouped"
    )


class ProjectEntry(BaseModel):
    """A project entry (relevant for internship and pivot candidates)."""

    name: str = Field(..., min_length=1, description="Project name")
    description: str = Field(..., description="Project description")
    url: Optional[str] = Field(None, description="Project URL (GitHub, live site)")
    technologies: Optional[list[str]] = Field(None, description="Technologies used")


class CertEntry(BaseModel):
    """A certification entry."""

    name: str = Field(..., min_length=1, description="Certification name")
    issuer: Optional[str] = Field(None, description="Issuing organization")
    date: Optional[str] = Field(None, description="Date earned (YYYY-MM)")


class ResumeObject(BaseModel):
    """Canonical representation of a parsed resume (V7 A).

    Produced by the Resume Ingestion Agent. Consumed by every Auditor
    agent and by the Optimizer. Every field that an audit agent might
    reference has a stable location in this object.

    Stability: Mostly Stable (V7 H.1). Core fields are stable; optional
    sections may grow in V2.
    """

    schema_version: str = Field("1.0", description="Contract version")
    resume_id: str = Field(..., min_length=1, description="Unique identifier for this resume")
    source_file_ref: str = Field(..., description="Path to the original PDF file")
    parsed_at: str = Field(..., description="ISO 8601 timestamp of when ingestion ran")
    structural_status: StructuralStatus = Field(
        ..., description="Whether ingestion succeeded fully, partially, or failed"
    )

    contact: ContactBlock = Field(..., description="Contact information block")
    summary: Optional[str] = Field(None, description="Summary or objective line, if present")
    experience: list[Role] = Field(
        default_factory=list, description="Work experience entries, most-recent-first"
    )
    education: list[EducationEntry] = Field(
        default_factory=list, description="Education entries"
    )
    skills: Optional[SkillsSection] = Field(None, description="Skills section")
    projects: Optional[list[ProjectEntry]] = Field(None, description="Project entries")
    certifications: Optional[list[CertEntry]] = Field(
        None, description="Certification entries"
    )

    raw_text: str = Field("", description="Full extracted text, for reference and char offsets")
    section_map: dict[str, Range] = Field(
        default_factory=dict,
        description="Section name -> char range in raw_text",
    )
