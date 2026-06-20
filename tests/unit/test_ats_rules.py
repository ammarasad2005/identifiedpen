"""Unit tests for individual ATS rules.

Each test creates a minimal ResumeObject and verifies that the rule
fires (or doesn't fire) correctly.

Run: pytest tests/unit/test_ats_rules.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    Bullet,
    ContactBlock,
    EducationEntry,
    ResumeObject,
    Role,
    SkillsSection,
    StructuralStatus,
)

from identifiedpen.agents.auditor.ats_auditor.rules import (
    check_duty_language,
    check_email_valid,
    check_experience_present,
    check_education_present,
    check_education_complete,
    check_keywords_in_bullets,
    check_keyword_diversity,
    check_linkedin_present,
    check_location_present,
    check_missing_metrics,
    check_mojibake,
    check_multicolumn_layout,
    check_phone_present,
    check_resume_length,
    check_section_headings_standard,
    check_section_map_populated,
    check_skills_grouped,
    check_skills_not_inflated,
    check_skills_present,
    check_structural_status_degraded,
    check_structural_status_ok,
    check_vague_quantifiers,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_resume(
    structural_status=StructuralStatus.OK,
    contact=None,
    experience=None,
    education=None,
    skills=None,
    raw_text="",
    section_map=None,
) -> ResumeObject:
    """Create a ResumeObject with defaults for testing."""
    if contact is None:
        contact = ContactBlock(
            name="Test User",
            email="test@test.com",
            phone="+1-555-0123",
            location="San Francisco, CA",
            linkedin_url="linkedin.com/in/testuser",
        )
    return ResumeObject(
        resume_id="res_test_001",
        source_file_ref="test.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=structural_status,
        contact=contact,
        experience=experience or [],
        education=education or [],
        skills=skills,
        raw_text=raw_text,
        section_map=section_map or {},
    )


def make_role(title="Engineer", company="TestCo", bullets=None, start="2022-01", end="present"):
    return Role(
        role_index=0,
        title=title,
        company=company,
        start_date=start,
        end_date=end,
        bullets=bullets or [],
    )


# ---------------------------------------------------------------------------
# ATS Readability Rules
# ---------------------------------------------------------------------------

class TestStructuralStatusOK:
    def test_failed_status_triggers_finding(self):
        resume = make_resume(structural_status=StructuralStatus.FAILED)
        finding = check_structural_status_ok(resume)
        assert finding is not None
        assert finding.tier.value == "Critical"

    def test_ok_status_no_finding(self):
        resume = make_resume(structural_status=StructuralStatus.OK)
        assert check_structural_status_ok(resume) is None


class TestStructuralStatusDegraded:
    def test_degraded_triggers_finding(self):
        resume = make_resume(structural_status=StructuralStatus.DEGRADED)
        finding = check_structural_status_degraded(resume)
        assert finding is not None
        assert finding.tier.value == "High"

    def test_ok_no_finding(self):
        resume = make_resume(structural_status=StructuralStatus.OK)
        assert check_structural_status_degraded(resume) is None


class TestMultiColumnLayout:
    def test_multicolumn_detected(self):
        text = "\n".join(["Some text here          more text here"] * 6)
        resume = make_resume(raw_text=text)
        finding = check_multicolumn_layout(resume)
        assert finding is not None
        assert finding.tier.value == "Critical"

    def test_no_multicolumn(self):
        resume = make_resume(raw_text="Normal text without large gaps.")
        assert check_multicolumn_layout(resume) is None


# ---------------------------------------------------------------------------
# Section Completeness Rules
# ---------------------------------------------------------------------------

class TestExperiencePresent:
    def test_empty_experience_triggers(self):
        resume = make_resume(experience=[])
        finding = check_experience_present(resume)
        assert finding is not None
        assert finding.tier.value == "Critical"

    def test_non_empty_experience_no_finding(self):
        role = make_role(bullets=[Bullet(bullet_index=0, text="Did work.")])
        resume = make_resume(experience=[role])
        assert check_experience_present(resume) is None


class TestEducationPresent:
    def test_empty_education_triggers(self):
        resume = make_resume(education=[])
        finding = check_education_present(resume)
        assert finding is not None
        assert finding.tier.value == "High"

    def test_education_present_no_finding(self):
        edu = EducationEntry(institution="MIT", degree="B.S.", end_date="2020")
        resume = make_resume(education=[edu])
        assert check_education_present(resume) is None


class TestSkillsPresent:
    def test_no_skills_triggers(self):
        resume = make_resume(skills=None)
        finding = check_skills_present(resume)
        assert finding is not None
        assert finding.tier.value == "High"

    def test_skills_present_no_finding(self):
        skills = SkillsSection(flat=["Python", "Go"])
        resume = make_resume(skills=skills)
        assert check_skills_present(resume) is None


# ---------------------------------------------------------------------------
# Contact Quality Rules
# ---------------------------------------------------------------------------

class TestEmailValid:
    def test_missing_email_triggers(self):
        contact = ContactBlock(name="Test", email="unknown@email.com")
        resume = make_resume(contact=contact)
        finding = check_email_valid(resume)
        assert finding is not None
        assert finding.tier.value == "Critical"

    def test_invalid_email_triggers(self):
        contact = ContactBlock(name="Test", email="not-an-email")
        resume = make_resume(contact=contact)
        finding = check_email_valid(resume)
        assert finding is not None

    def test_valid_email_no_finding(self):
        contact = ContactBlock(name="Test", email="test@test.com")
        resume = make_resume(contact=contact)
        assert check_email_valid(resume) is None


class TestPhonePresent:
    def test_no_phone_triggers(self):
        contact = ContactBlock(name="Test", email="t@t.com", phone=None)
        resume = make_resume(contact=contact)
        finding = check_phone_present(resume)
        assert finding is not None
        assert finding.tier.value == "Medium"

    def test_phone_present_no_finding(self):
        contact = ContactBlock(name="Test", email="t@t.com", phone="555-1234")
        resume = make_resume(contact=contact)
        assert check_phone_present(resume) is None


class TestLinkedInPresent:
    def test_no_linkedin_triggers(self):
        contact = ContactBlock(name="Test", email="t@t.com", linkedin_url=None)
        resume = make_resume(contact=contact)
        finding = check_linkedin_present(resume)
        assert finding is not None
        assert finding.tier.value == "Low"

    def test_linkedin_present_no_finding(self):
        contact = ContactBlock(
            name="Test", email="t@t.com", linkedin_url="linkedin.com/in/test"
        )
        resume = make_resume(contact=contact)
        assert check_linkedin_present(resume) is None


class TestLocationPresent:
    def test_no_location_triggers(self):
        contact = ContactBlock(name="Test", email="t@t.com", location=None)
        resume = make_resume(contact=contact)
        finding = check_location_present(resume)
        assert finding is not None
        assert finding.tier.value == "Medium"


# ---------------------------------------------------------------------------
# Experience Quality Rules
# ---------------------------------------------------------------------------

class TestDutyLanguage:
    def test_duty_bullet_triggers(self):
        bullet = Bullet(bullet_index=0, text="Responsible for managing the database.")
        role = make_role(bullets=[bullet])
        resume = make_resume(experience=[role])
        finding = check_duty_language(resume)
        assert finding is not None
        assert "duty" in finding.explanation.lower() or "weak" in finding.explanation.lower()

    def test_achievement_bullet_no_finding(self):
        bullet = Bullet(bullet_index=0, text="Shipped a Go microservice handling 8K QPS.")
        role = make_role(bullets=[bullet])
        resume = make_resume(experience=[role])
        assert check_duty_language(resume) is None

    def test_worked_triggers(self):
        bullet = Bullet(bullet_index=0, text="Worked on the payments system.")
        role = make_role(bullets=[bullet])
        resume = make_resume(experience=[role])
        finding = check_duty_language(resume)
        assert finding is not None


class TestMissingMetrics:
    def test_no_metrics_triggers(self):
        bullet = Bullet(bullet_index=0, text="Built a web application for users.")
        role = make_role(bullets=[bullet])
        resume = make_resume(experience=[role])
        finding = check_missing_metrics(resume)
        assert finding is not None

    def test_has_metrics_no_finding(self):
        bullet = Bullet(bullet_index=0, text="Reduced latency by 40% (200ms to 120ms).")
        role = make_role(bullets=[bullet])
        resume = make_resume(experience=[role])
        assert check_missing_metrics(resume) is None


class TestVagueQuantifiers:
    def test_significantly_triggers(self):
        bullet = Bullet(bullet_index=0, text="Significantly improved performance.")
        role = make_role(bullets=[bullet])
        resume = make_resume(experience=[role])
        finding = check_vague_quantifiers(resume)
        assert finding is not None

    def test_specific_number_no_finding(self):
        bullet = Bullet(bullet_index=0, text="Improved performance by 40%.")
        role = make_role(bullets=[bullet])
        resume = make_resume(experience=[role])
        assert check_vague_quantifiers(resume) is None


# ---------------------------------------------------------------------------
# Skills Quality Rules
# ---------------------------------------------------------------------------

class TestSkillsInflation:
    def test_too_many_skills_triggers(self):
        skills = SkillsSection(flat=[f"Skill{i}" for i in range(30)])
        resume = make_resume(skills=skills)
        finding = check_skills_not_inflated(resume)
        assert finding is not None
        assert finding.tier.value == "Medium"

    def test_reasonable_skills_no_finding(self):
        skills = SkillsSection(flat=["Go", "Python", "Kubernetes"])
        resume = make_resume(skills=skills)
        assert check_skills_not_inflated(resume) is None


class TestSkillsGrouped:
    def test_flat_skills_triggers(self):
        skills = SkillsSection(flat=["Go", "Python", "Kubernetes"])
        resume = make_resume(skills=skills)
        finding = check_skills_grouped(resume)
        assert finding is not None

    def test_grouped_skills_no_finding(self):
        skills = SkillsSection(grouped={"Languages": ["Go", "Python"]})
        resume = make_resume(skills=skills)
        assert check_skills_grouped(resume) is None


# ---------------------------------------------------------------------------
# Keyword Coverage Rules
# ---------------------------------------------------------------------------

class TestKeywordsInBullets:
    def test_low_keyword_density_triggers(self):
        bullet = Bullet(bullet_index=0, text="Did some work on the system.")
        role = make_role(bullets=[bullet])
        resume = make_resume(experience=[role])
        finding = check_keywords_in_bullets(resume)
        assert finding is not None

    def test_good_keyword_density_no_finding(self):
        bullet = Bullet(bullet_index=0, text="Built a Go microservice using PostgreSQL and Kafka.")
        role = make_role(bullets=[bullet])
        resume = make_resume(experience=[role])
        assert check_keywords_in_bullets(resume) is None


class TestKeywordDiversity:
    def test_low_diversity_triggers(self):
        resume = make_resume(raw_text="Worked on some things. Did stuff. Made things.")
        finding = check_keyword_diversity(resume)
        assert finding is not None

    def test_good_diversity_no_finding(self):
        text = "Python Go Kubernetes AWS PostgreSQL Kafka Docker React TypeScript Terraform"
        resume = make_resume(raw_text=text)
        assert check_keyword_diversity(resume) is None


# ---------------------------------------------------------------------------
# Parseability Rules
# ---------------------------------------------------------------------------

class TestMojibake:
    def test_mojibake_detected(self):
        resume = make_resume(raw_text="Some text with \ufffd replacement chars.")
        finding = check_mojibake(resume)
        assert finding is not None

    def test_no_mojibake(self):
        resume = make_resume(raw_text="Clean text without encoding issues.")
        assert check_mojibake(resume) is None


class TestSectionMapPopulated:
    def test_empty_section_map_triggers(self):
        resume = make_resume(section_map={})
        finding = check_section_map_populated(resume)
        assert finding is not None

    def test_populated_section_map_no_finding(self):
        from identifiedpen.schemas import Range
        resume = make_resume(section_map={"Experience": Range(start=0, end=100)})
        assert check_section_map_populated(resume) is None


# ---------------------------------------------------------------------------
# Formatting Rules
# ---------------------------------------------------------------------------

class TestResumeLength:
    def test_too_long_triggers(self):
        resume = make_resume(raw_text="x" * 10000)  # ~3.3 pages
        finding = check_resume_length(resume)
        assert finding is not None

    def test_normal_length_no_finding(self):
        resume = make_resume(raw_text="x" * 2000)  # < 1 page
        assert check_resume_length(resume) is None


class TestSectionHeadingsStandard:
    def test_non_standard_triggers(self):
        from identifiedpen.schemas import Range
        resume = make_resume(section_map={"My Journey": Range(start=0, end=100)})
        finding = check_section_headings_standard(resume)
        assert finding is not None

    def test_standard_no_finding(self):
        from identifiedpen.schemas import Range
        resume = make_resume(section_map={"Experience": Range(start=0, end=100)})
        assert check_section_headings_standard(resume) is None
