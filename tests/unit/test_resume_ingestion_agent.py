"""Unit tests for ResumeIngestionAgent.

Tests cover:
- Full ingestion pipeline with various resume formats
- Structural status determination
- Contact parsing accuracy
- Experience parsing accuracy
- Graceful failure handling
- JSON round-trip of produced ResumeObjects

Run: pytest tests/unit/test_resume_ingestion_agent.py -v
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from identifiedpen.schemas import ResumeObject, StructuralStatus
from identifiedpen.agents.auditor.resume_ingestion import ResumeIngestionAgent


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "resumes"


@pytest.fixture
def agent():
    return ResumeIngestionAgent()


@pytest.fixture
def strong_resume_path():
    return str(FIXTURES_DIR / "sample_strong.txt")


@pytest.fixture
def weak_resume_path():
    return str(FIXTURES_DIR / "sample_weak.txt")


@pytest.fixture
def minimal_resume_path():
    return str(FIXTURES_DIR / "sample_minimal.txt")


# ---------------------------------------------------------------------------
# Happy Path Tests
# ---------------------------------------------------------------------------

class TestIngestStrongResume:
    def test_returns_resume_object(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert isinstance(result, ResumeObject)

    def test_structural_status_ok(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert result.structural_status == StructuralStatus.OK

    def test_contact_parsed(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert result.contact.name == "Jane Doe"
        assert result.contact.email == "jane.doe@email.com"
        assert result.contact.phone is not None
        assert result.contact.linkedin_url is not None
        assert result.contact.github_url is not None
        assert result.contact.location is not None

    def test_experience_parsed(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert len(result.experience) >= 2
        assert result.experience[0].title == "Senior Software Engineer"
        assert result.experience[0].company == "Stripe"
        assert len(result.experience[0].bullets) >= 2

    def test_education_parsed(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert len(result.education) >= 1
        assert "UC Berkeley" in result.education[0].institution
        assert result.education[0].degree is not None

    def test_skills_parsed_grouped(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert result.skills is not None
        assert result.skills.grouped is not None
        assert "Languages" in result.skills.grouped

    def test_section_map_populated(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert "Experience" in result.section_map
        assert "Education" in result.section_map
        assert "Skills" in result.section_map

    def test_raw_text_populated(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert len(result.raw_text) > 0
        assert "Jane Doe" in result.raw_text

    def test_schema_version_is_1_0(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert result.schema_version == "1.0"

    def test_resume_id_generated(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert result.resume_id.startswith("res_")

    def test_json_roundtrip(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        json_str = result.model_dump_json()
        restored = ResumeObject.model_validate_json(json_str)
        assert restored == result


# ---------------------------------------------------------------------------
# Degraded Mode Tests
# ---------------------------------------------------------------------------

class TestIngestWeakResume:
    def test_returns_resume_object(self, agent, weak_resume_path):
        result = agent.ingest(weak_resume_path)
        assert isinstance(result, ResumeObject)

    def test_structural_status_degraded(self, agent, weak_resume_path):
        result = agent.ingest(weak_resume_path)
        assert result.structural_status == StructuralStatus.DEGRADED

    def test_contact_email_parsed(self, agent, weak_resume_path):
        result = agent.ingest(weak_resume_path)
        assert result.contact.email == "john@email.com"

    def test_experience_parsed_duty_language(self, agent, weak_resume_path):
        result = agent.ingest(weak_resume_path)
        # The weak resume has non-bullet lines in Experience that may
        # be parsed as a single role with duty-language "bullets"
        assert len(result.experience) >= 1

    def test_raw_text_populated(self, agent, weak_resume_path):
        result = agent.ingest(weak_resume_path)
        assert len(result.raw_text) > 0


class TestIngestMinimalResume:
    def test_returns_resume_object(self, agent, minimal_resume_path):
        result = agent.ingest(minimal_resume_path)
        assert isinstance(result, ResumeObject)

    def test_experience_parsed(self, agent, minimal_resume_path):
        result = agent.ingest(minimal_resume_path)
        assert len(result.experience) >= 1
        assert result.experience[0].title == "Engineer"
        assert result.experience[0].company == "TestCo"
        assert len(result.experience[0].bullets) >= 2


# ---------------------------------------------------------------------------
# Failure Handling Tests
# ---------------------------------------------------------------------------

class TestFailureHandling:
    def test_file_not_found_returns_failed(self, agent):
        result = agent.ingest("nonexistent_file.pdf")
        assert result.structural_status == StructuralStatus.FAILED
        assert "[INGESTION_ERROR]" in result.raw_text

    def test_file_not_found_never_raises(self, agent):
        # This should not raise any exception
        result = agent.ingest("/path/that/does/not/exist.pdf")
        assert isinstance(result, ResumeObject)

    def test_empty_file_returns_failed(self, agent, tmp_path):
        empty_file = tmp_path / "empty.txt"
        empty_file.write_text("")
        result = agent.ingest(str(empty_file))
        assert result.structural_status == StructuralStatus.FAILED

    def test_unsupported_format_returns_failed(self, agent, tmp_path):
        bad_file = tmp_path / "resume.xyz"
        bad_file.write_text("some content")
        result = agent.ingest(str(bad_file))
        assert result.structural_status == StructuralStatus.FAILED
        assert "Unsupported" in result.raw_text or "unsupported" in result.raw_text

    def test_failed_resume_has_valid_schema(self, agent):
        result = agent.ingest("nonexistent.pdf")
        # Even a failed resume must be a valid ResumeObject
        assert result.schema_version == "1.0"
        assert result.contact.name == "Unknown"
        assert result.contact.email == "unknown@email.com"
        assert result.experience == []
        assert result.section_map == {}


# ---------------------------------------------------------------------------
# Section Detection Tests
# ---------------------------------------------------------------------------

class TestSectionDetection:
    def test_experience_section_detected(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert "Experience" in result.section_map

    def test_education_section_detected(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert "Education" in result.section_map

    def test_skills_section_detected(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        assert "Skills" in result.section_map

    def test_section_ranges_valid(self, agent, strong_resume_path):
        result = agent.ingest(strong_resume_path)
        for name, range_obj in result.section_map.items():
            assert range_obj.start >= 0
            assert range_obj.end >= range_obj.start
            assert range_obj.end <= len(result.raw_text)


# ---------------------------------------------------------------------------
# Date Normalization Tests
# ---------------------------------------------------------------------------

class TestDateNormalization:
    def test_jan_2022(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import normalize_date
        assert normalize_date("Jan 2022") == "2022-01"

    def test_january_2022(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import normalize_date
        assert normalize_date("January 2022") == "2022-01"

    def test_year_only(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import normalize_date
        assert normalize_date("2022") == "2022"

    def test_present(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import normalize_date
        assert normalize_date("Present") == "present"

    def test_current(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import normalize_date
        assert normalize_date("Current") == "present"

    def test_empty_string(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import normalize_date
        assert normalize_date("") == ""

    def test_unparseable(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import normalize_date
        assert normalize_date("some random text") == ""


# ---------------------------------------------------------------------------
# Bullet Detection Tests
# ---------------------------------------------------------------------------

class TestBulletDetection:
    def test_dash_bullet(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import is_bullet_line
        assert is_bullet_line("- Did some work.")

    def test_dot_bullet(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import is_bullet_line
        assert is_bullet_line("• Did some work.")

    def test_numbered_bullet(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import is_bullet_line
        assert is_bullet_line("1. First item.")

    def test_not_a_bullet(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import is_bullet_line
        assert not is_bullet_line("Senior Software Engineer")

    def test_strip_bullet_prefix(self):
        from identifiedpen.agents.auditor.resume_ingestion.utils import strip_bullet_prefix
        assert strip_bullet_prefix("- Did some work.") == "Did some work."
        assert strip_bullet_prefix("• Built something.") == "Built something."
