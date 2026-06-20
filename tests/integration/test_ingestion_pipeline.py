"""Integration tests for the resume ingestion pipeline.

These tests verify the full pipeline: file → ResumeObject, including
JSON serialization, section detection, and cross-component integration.

Run: pytest tests/integration/test_ingestion_pipeline.py -v
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from identifiedpen.schemas import ResumeObject, StructuralStatus
from identifiedpen.agents.auditor.resume_ingestion import ResumeIngestionAgent


FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "resumes"


@pytest.fixture
def agent():
    return ResumeIngestionAgent()


class TestFullPipeline:
    """End-to-end tests: file → ResumeObject → JSON → ResumeObject."""

    def test_strong_resume_full_pipeline(self, agent):
        """A well-formatted resume produces a complete ResumeObject."""
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = agent.ingest(file_path)

        # Structural status
        assert resume.structural_status == StructuralStatus.OK

        # Contact
        assert resume.contact.name == "Jane Doe"
        assert "@" in resume.contact.email

        # Experience
        assert len(resume.experience) >= 2
        first_role = resume.experience[0]
        assert first_role.title
        assert first_role.company
        assert len(first_role.bullets) >= 2

        # Education
        assert len(resume.education) >= 1

        # Skills
        assert resume.skills is not None

        # Section map
        assert len(resume.section_map) >= 3

        # JSON round-trip
        json_str = resume.model_dump_json()
        restored = ResumeObject.model_validate_json(json_str)
        assert restored == resume

    def test_weak_resume_full_pipeline(self, agent):
        """A poorly formatted resume produces a DEGRADED ResumeObject."""
        file_path = str(FIXTURES_DIR / "sample_weak.txt")
        resume = agent.ingest(file_path)

        assert resume.structural_status == StructuralStatus.DEGRADED
        assert len(resume.raw_text) > 0

        # JSON round-trip should still work
        json_str = resume.model_dump_json()
        restored = ResumeObject.model_validate_json(json_str)
        assert restored == resume

    def test_minimal_resume_full_pipeline(self, agent):
        """A minimal resume (contact + experience only) still works."""
        file_path = str(FIXTURES_DIR / "sample_minimal.txt")
        resume = agent.ingest(file_path)

        assert resume.contact.email == "test@test.com"
        assert len(resume.experience) >= 1
        assert resume.experience[0].title == "Engineer"

        # JSON round-trip
        json_str = resume.model_dump_json()
        restored = ResumeObject.model_validate_json(json_str)
        assert restored == resume

    def test_failed_ingestion_still_produces_valid_object(self, agent):
        """Even on failure, a valid ResumeObject is returned."""
        resume = agent.ingest("/nonexistent/file.pdf")

        assert resume.structural_status == StructuralStatus.FAILED
        assert resume.schema_version == "1.0"
        assert resume.contact.name == "Unknown"

        # JSON round-trip
        json_str = resume.model_dump_json()
        restored = ResumeObject.model_validate_json(json_str)
        assert restored == resume


class TestCrossComponentIntegration:
    """Tests that verify schemas and ingestion work together correctly."""

    def test_produced_resume_passes_schema_validation(self, agent):
        """The ResumeObject produced by the agent passes Pydantic validation."""
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = agent.ingest(file_path)

        # Re-validate from dict (catches any serialization issues)
        data = resume.model_dump()
        re_validated = ResumeObject.model_validate(data)
        assert re_validated == resume

    def test_section_ranges_within_raw_text_bounds(self, agent):
        """All section_map ranges are within raw_text bounds."""
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = agent.ingest(file_path)

        raw_len = len(resume.raw_text)
        for name, range_obj in resume.section_map.items():
            assert 0 <= range_obj.start < raw_len, f"{name}: start out of bounds"
            assert 0 < range_obj.end <= raw_len, f"{name}: end out of bounds"
            assert range_obj.start <= range_obj.end, f"{name}: start > end"

    def test_experience_role_indices_sequential(self, agent):
        """Role indices are 0-based and sequential."""
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = agent.ingest(file_path)

        for i, role in enumerate(resume.experience):
            assert role.role_index == i

    def test_bullet_indices_sequential_per_role(self, agent):
        """Bullet indices within each role are 0-based and sequential."""
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = agent.ingest(file_path)

        for role in resume.experience:
            for i, bullet in enumerate(role.bullets):
                assert bullet.bullet_index == i
