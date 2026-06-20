"""Unit tests for individual technical audit rules.

Run: pytest tests/unit/test_technical_rules.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    Bullet,
    ContactBlock,
    EducationEntry,
    ProjectEntry,
    ResumeObject,
    Role,
    SkillsSection,
    StructuralStatus,
)

from identifiedpen.agents.auditor.technical_auditor.rules import (
    check_advanced_tech_without_evidence,
    check_career_progression,
    check_contradictory_tech_claims,
    check_experience_gaps,
    check_implausible_metrics,
    check_junior_title_with_senior_claims,
    check_leadership_evidence_for_senior,
    check_missing_technical_depth,
    check_overscaled_claims,
    check_project_complexity_vs_skills,
    check_projects_have_technologies,
    check_senior_title_with_junior_evidence,
    check_short_tenures,
    check_skill_count_reasonable,
    check_skills_demonstrated_in_bullets,
    check_system_design_evidence_for_senior,
    check_tech_stack_coherence,
    check_technologies_in_bullets_have_context,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_resume(
    experience=None,
    skills=None,
    projects=None,
    raw_text="",
) -> ResumeObject:
    return ResumeObject(
        resume_id="res_tech_test",
        source_file_ref="test.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.OK,
        contact=ContactBlock(name="Test", email="test@test.com"),
        experience=experience or [],
        education=[],
        skills=skills,
        projects=projects,
        raw_text=raw_text,
        section_map={},
    )


def make_role(
    title="Software Engineer",
    company="TestCo",
    start="2020-01",
    end="2022-01",
    bullets=None,
):
    return Role(
        role_index=0,
        title=title,
        company=company,
        start_date=start,
        end_date=end,
        bullets=bullets or [],
    )


# ---------------------------------------------------------------------------
# Evidence Coverage Rules
# ---------------------------------------------------------------------------

class TestSkillsDemonstratedInBullets:
    def test_undemonstrated_skills_triggers(self):
        skills = SkillsSection(flat=["Python", "Go", "Kubernetes", "React", "Terraform"])
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Did some work on the backend."),
        ])
        resume = make_resume(experience=[role], skills=skills)
        finding = check_skills_demonstrated_in_bullets(resume)
        assert finding is not None

    def test_demonstrated_skills_no_finding(self):
        skills = SkillsSection(flat=["Go", "PostgreSQL"])
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Built a Go microservice with PostgreSQL backend."),
        ])
        resume = make_resume(experience=[role], skills=skills)
        assert check_skills_demonstrated_in_bullets(resume) is None


class TestContextlessTechMentions:
    def test_contextless_triggers(self):
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Used Python."),
            Bullet(bullet_index=1, text="Used Go."),
            Bullet(bullet_index=2, text="Used Kubernetes."),
        ])
        resume = make_resume(experience=[role])
        finding = check_technologies_in_bullets_have_context(resume)
        assert finding is not None

    def test_contextual_no_finding(self):
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Built a Python service handling 8K QPS with PostgreSQL."),
        ])
        resume = make_resume(experience=[role])
        assert check_technologies_in_bullets_have_context(resume) is None


# ---------------------------------------------------------------------------
# Skill Validation Rules
# ---------------------------------------------------------------------------

class TestAdvancedTechWithoutEvidence:
    def test_kafka_in_skills_not_in_bullets(self):
        skills = SkillsSection(flat=["Python", "Kafka", "Kubernetes"])
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Built a Python web app."),
        ])
        resume = make_resume(experience=[role], skills=skills)
        finding = check_advanced_tech_without_evidence(resume)
        assert finding is not None
        assert "Kafka" in finding.evidence or "kafka" in finding.evidence.lower()

    def test_advanced_tech_in_bullets_no_finding(self):
        skills = SkillsSection(flat=["Kafka", "Kubernetes"])
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Deployed Kafka cluster on Kubernetes."),
        ])
        resume = make_resume(experience=[role], skills=skills)
        assert check_advanced_tech_without_evidence(resume) is None


class TestTechStackCoherence:
    def test_too_many_primary_langs_triggers(self):
        skills = SkillsSection(flat=["Go", "Java", "Python", "C#", "Ruby"])
        resume = make_resume(skills=skills)
        finding = check_tech_stack_coherence(resume)
        assert finding is not None

    def test_reasonable_langs_no_finding(self):
        skills = SkillsSection(flat=["Go", "Python"])
        resume = make_resume(skills=skills)
        assert check_tech_stack_coherence(resume) is None


class TestSkillCount:
    def test_too_many_skills_triggers(self):
        skills = SkillsSection(flat=[f"Tech{i}" for i in range(35)])
        resume = make_resume(skills=skills)
        finding = check_skill_count_reasonable(resume)
        assert finding is not None


# ---------------------------------------------------------------------------
# Project Credibility Rules
# ---------------------------------------------------------------------------

class TestProjectComplexity:
    def test_shallow_description_triggers(self):
        projects = [ProjectEntry(name="App", description="Built it.", technologies=["Go"])]
        resume = make_resume(projects=projects)
        finding = check_project_complexity_vs_skills(resume)
        assert finding is not None

    def test_detailed_description_no_finding(self):
        projects = [ProjectEntry(
            name="Rate Limiter",
            description="Built a distributed rate limiter in Go with Redis backing store, handling 10K req/sec.",
            technologies=["Go", "Redis"],
        )]
        resume = make_resume(projects=projects)
        assert check_project_complexity_vs_skills(resume) is None


class TestProjectTechnologies:
    def test_missing_tech_triggers(self):
        projects = [ProjectEntry(name="App", description="Built an app.")]
        resume = make_resume(projects=projects)
        finding = check_projects_have_technologies(resume)
        assert finding is not None


# ---------------------------------------------------------------------------
# Experience Consistency Rules
# ---------------------------------------------------------------------------

class TestCareerProgression:
    def test_no_progression_triggers(self):
        roles = [
            make_role(title="Software Engineer", start="2018", end="2020"),
            make_role(title="Software Engineer", start="2020", end="2022"),
            make_role(title="Software Engineer", start="2022", end="present"),
        ]
        for i, r in enumerate(roles):
            r.role_index = i
        resume = make_resume(experience=roles)
        finding = check_career_progression(resume)
        assert finding is not None

    def test_progression_no_finding(self):
        roles = [
            make_role(title="Senior Engineer", start="2020", end="2022"),
            make_role(title="Engineer", start="2018", end="2020"),
        ]
        for i, r in enumerate(roles):
            r.role_index = i
        resume = make_resume(experience=roles)
        assert check_career_progression(resume) is None


class TestExperienceGaps:
    def test_large_gap_triggers(self):
        roles = [
            make_role(start="2024-01", end="present"),
            make_role(start="2018-01", end="2019-01"),
        ]
        for i, r in enumerate(roles):
            r.role_index = i
        resume = make_resume(experience=roles)
        finding = check_experience_gaps(resume)
        assert finding is not None


class TestShortTenures:
    def test_multiple_short_tenures_triggers(self):
        roles = [
            make_role(start="2023-01", end="2023-06"),
            make_role(start="2022-01", end="2022-06"),
            make_role(start="2021-01", end="2021-06"),
        ]
        for i, r in enumerate(roles):
            r.role_index = i
        resume = make_resume(experience=roles)
        finding = check_short_tenures(resume)
        assert finding is not None


# ---------------------------------------------------------------------------
# Seniority Alignment Rules
# ---------------------------------------------------------------------------

class TestSeniorTitleJuniorEvidence:
    def test_senior_with_weak_bullets_triggers(self):
        role = make_role(
            title="Senior Software Engineer",
            bullets=[
                Bullet(bullet_index=0, text="Responsible for managing the database."),
                Bullet(bullet_index=1, text="Worked on the API."),
            ],
        )
        resume = make_resume(experience=[role])
        finding = check_senior_title_with_junior_evidence(resume)
        assert finding is not None
        assert finding.tier.value == "High"

    def test_senior_with_strong_bullets_no_finding(self):
        role = make_role(
            title="Senior Software Engineer",
            bullets=[
                Bullet(bullet_index=0, text="Led the migration of 12 microservices to Kubernetes, reducing deploy time by 60%."),
                Bullet(bullet_index=1, text="Mentored 3 junior engineers through their first production deployments."),
            ],
        )
        resume = make_resume(experience=[role])
        assert check_senior_title_with_junior_evidence(resume) is None


class TestJuniorTitleSeniorClaims:
    def test_junior_with_senior_claims_triggers(self):
        role = make_role(
            title="Junior Developer",
            bullets=[
                Bullet(bullet_index=0, text="Architected the entire system from scratch."),
                Bullet(bullet_index=1, text="Led the team in migrating to microservices."),
            ],
        )
        resume = make_resume(experience=[role])
        finding = check_junior_title_with_senior_claims(resume)
        assert finding is not None


class TestLeadershipEvidence:
    def test_senior_no_leadership_triggers(self):
        role = make_role(
            title="Staff Engineer",
            bullets=[
                Bullet(bullet_index=0, text="Built a Go service handling 8K QPS."),
                Bullet(bullet_index=1, text="Optimized PostgreSQL queries, reducing latency by 40%."),
            ],
        )
        resume = make_resume(experience=[role])
        finding = check_leadership_evidence_for_senior(resume)
        assert finding is not None

    def test_senior_with_leadership_no_finding(self):
        role = make_role(
            title="Staff Engineer",
            bullets=[
                Bullet(bullet_index=0, text="Mentored 5 engineers and led code reviews."),
            ],
        )
        resume = make_resume(experience=[role])
        assert check_leadership_evidence_for_senior(resume) is None


class TestSystemDesignEvidence:
    def test_senior_no_design_triggers(self):
        role = make_role(
            title="Principal Engineer",
            bullets=[
                Bullet(bullet_index=0, text="Fixed bugs in the Python backend."),
                Bullet(bullet_index=1, text="Maintained the CI/CD pipeline."),
            ],
        )
        resume = make_resume(experience=[role])
        finding = check_system_design_evidence_for_senior(resume)
        assert finding is not None

    def test_senior_with_design_no_finding(self):
        role = make_role(
            title="Principal Engineer",
            bullets=[
                Bullet(bullet_index=0, text="Designed a distributed caching layer using Redis."),
            ],
        )
        resume = make_resume(experience=[role])
        assert check_system_design_evidence_for_senior(resume) is None


# ---------------------------------------------------------------------------
# Technical Plausibility Rules
# ---------------------------------------------------------------------------

class TestImplausibleMetrics:
    def test_large_metric_without_context_triggers(self):
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Processed 2 billion events with a simple script."),
        ])
        resume = make_resume(experience=[role])
        finding = check_implausible_metrics(resume)
        assert finding is not None


class TestOverscaledClaims:
    def test_scale_without_infra_triggers(self):
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Served millions of users with a Node.js app."),
        ])
        resume = make_resume(experience=[role])
        finding = check_overscaled_claims(resume)
        assert finding is not None

    def test_scale_with_infra_no_finding(self):
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Served millions of users using Kubernetes with sharded PostgreSQL."),
        ])
        resume = make_resume(experience=[role])
        assert check_overscaled_claims(resume) is None


class TestTechnicalDepth:
    def test_shallow_bullets_triggers(self):
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Fixed bugs."),
            Bullet(bullet_index=1, text="Wrote code."),
            Bullet(bullet_index=2, text="Did work."),
        ])
        resume = make_resume(experience=[role])
        finding = check_missing_technical_depth(resume)
        assert finding is not None

    def test_detailed_bullets_no_finding(self):
        role = make_role(bullets=[
            Bullet(bullet_index=0, text="Built a Go microservice handling 8K QPS with PostgreSQL."),
        ])
        resume = make_resume(experience=[role])
        assert check_missing_technical_depth(resume) is None
