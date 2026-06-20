"""Unit tests for recruiter audit rules.

Run: pytest tests/unit/test_recruiter_rules.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    Bullet, ContactBlock, ResumeObject, Role, SkillsSection, StructuralStatus,
)

from identifiedpen.agents.auditor.recruiter_auditor.rules import (
    check_career_coherence, check_career_progression, check_duty_language_bullets,
    check_excessive_jargon, check_generic_achievements, check_job_hopping,
    check_missing_leadership_for_senior, check_missing_quantified_impact,
    check_metrics_without_baselines, check_resume_too_long, check_short_bullets,
    check_summary_aligns_with_experience, check_summary_is_specific,
    check_summary_present, check_title_regression, check_too_many_bullets_per_role,
    check_unique_value_proposition, check_vague_quantifiers, check_weak_action_verbs,
)


def make_resume(experience=None, skills=None, summary=None, raw_text="") -> ResumeObject:
    return ResumeObject(
        resume_id="res_rec_test",
        source_file_ref="test.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.OK,
        contact=ContactBlock(name="Test", email="test@test.com"),
        summary=summary,
        experience=experience or [],
        education=[],
        skills=skills,
        raw_text=raw_text,
    )


def make_role(title="Engineer", company="Co", start="2020-01", end="2022-01", bullets=None):
    return Role(role_index=0, title=title, company=company, start_date=start, end_date=end, bullets=bullets or [])


class TestSummaryPresent:
    def test_missing_summary_triggers(self):
        resume = make_resume(summary=None)
        assert check_summary_present(resume) is not None

    def test_short_summary_triggers(self):
        resume = make_resume(summary="Hi")
        assert check_summary_present(resume) is not None

    def test_good_summary_no_finding(self):
        resume = make_resume(summary="Backend engineer with 6 years of experience.")
        assert check_summary_present(resume) is None


class TestSummarySpecific:
    def test_generic_summary_triggers(self):
        resume = make_resume(summary="Team player and results-oriented engineer.")
        assert check_summary_is_specific(resume) is not None

    def test_specific_summary_no_finding(self):
        resume = make_resume(summary="Go backend engineer with 6 years at fintech scale.")
        assert check_summary_is_specific(resume) is None


class TestDutyLanguage:
    def test_duty_bullet_triggers(self):
        bullet = Bullet(bullet_index=0, text="Responsible for managing the database.")
        resume = make_resume(experience=[make_role(bullets=[bullet])])
        assert check_duty_language_bullets(resume) is not None

    def test_achievement_bullet_no_finding(self):
        bullet = Bullet(bullet_index=0, text="Shipped a Go microservice handling 8K QPS.")
        resume = make_resume(experience=[make_role(bullets=[bullet])])
        assert check_duty_language_bullets(resume) is None


class TestMissingQuantifiedImpact:
    def test_no_metrics_triggers(self):
        bullet = Bullet(bullet_index=0, text="Built a web application for users.")
        resume = make_resume(experience=[make_role(bullets=[bullet])])
        assert check_missing_quantified_impact(resume) is not None

    def test_has_metrics_no_finding(self):
        bullet = Bullet(bullet_index=0, text="Reduced latency by 40% (200ms to 120ms).")
        resume = make_resume(experience=[make_role(bullets=[bullet])])
        assert check_missing_quantified_impact(resume) is None


class TestVagueQuantifiers:
    def test_significantly_triggers(self):
        bullet = Bullet(bullet_index=0, text="Significantly improved performance.")
        resume = make_resume(experience=[make_role(bullets=[bullet])])
        assert check_vague_quantifiers(resume) is not None


class TestMetricsWithoutBaselines:
    def test_percentage_without_baseline_triggers(self):
        bullet = Bullet(bullet_index=0, text="Reduced latency by 50%.")
        bullet2 = Bullet(bullet_index=1, text="Improved throughput by 30%.")
        bullet3 = Bullet(bullet_index=2, text="Cut error rate by 80%.")
        resume = make_resume(experience=[make_role(bullets=[bullet, bullet2, bullet3])])
        assert check_metrics_without_baselines(resume) is not None

    def test_with_baseline_no_finding(self):
        bullet = Bullet(bullet_index=0, text="Reduced latency from 200ms to 100ms (50% reduction).")
        resume = make_resume(experience=[make_role(bullets=[bullet])])
        assert check_metrics_without_baselines(resume) is None


class TestCareerProgression:
    def test_no_progression_triggers(self):
        roles = [make_role(title="Engineer"), make_role(title="Engineer"), make_role(title="Engineer")]
        for i, r in enumerate(roles):
            r.role_index = i
        resume = make_resume(experience=roles)
        assert check_career_progression(resume) is not None

    def test_progression_no_finding(self):
        roles = [make_role(title="Senior Engineer"), make_role(title="Engineer")]
        for i, r in enumerate(roles):
            r.role_index = i
        resume = make_resume(experience=roles)
        assert check_career_progression(resume) is None


class TestJobHopping:
    def test_multiple_short_tenures_triggers(self):
        roles = [
            make_role(start="2023-01", end="2023-06"),
            make_role(start="2022-01", end="2022-06"),
            make_role(start="2021-01", end="2021-06"),
        ]
        for i, r in enumerate(roles):
            r.role_index = i
        resume = make_resume(experience=roles)
        assert check_job_hopping(resume) is not None


class TestLeadershipForSenior:
    def test_senior_no_leadership_triggers(self):
        role = make_role(
            title="Senior Engineer",
            bullets=[Bullet(bullet_index=0, text="Built a Go service handling 8K QPS.")],
        )
        resume = make_resume(experience=[role])
        assert check_missing_leadership_for_senior(resume) is not None

    def test_senior_with_leadership_no_finding(self):
        role = make_role(
            title="Senior Engineer",
            bullets=[Bullet(bullet_index=0, text="Mentored 3 junior engineers on Go best practices.")],
        )
        resume = make_resume(experience=[role])
        assert check_missing_leadership_for_senior(resume) is None


class TestShortBullets:
    def test_short_bullets_triggers(self):
        bullets = [
            Bullet(bullet_index=0, text="Fixed bugs."),
            Bullet(bullet_index=1, text="Wrote code."),
            Bullet(bullet_index=2, text="Did work."),
            Bullet(bullet_index=3, text="Made things."),
        ]
        resume = make_resume(experience=[make_role(bullets=bullets)])
        assert check_short_bullets(resume) is not None


class TestTooManyBullets:
    def test_too_many_triggers(self):
        bullets = [Bullet(bullet_index=i, text=f"Built thing number {i}.") for i in range(10)]
        resume = make_resume(experience=[make_role(bullets=bullets)])
        assert check_too_many_bullets_per_role(resume) is not None


class TestGenericAchievements:
    def test_generic_phrases_triggers(self):
        bullet = Bullet(bullet_index=0, text="Team player who worked in cross-functional teams.")
        resume = make_resume(experience=[make_role(bullets=[bullet])])
        assert check_generic_achievements(resume) is not None


class TestUniqueValueProposition:
    def test_no_impact_signals_triggers(self):
        bullet = Bullet(bullet_index=0, text="Built a Go service with PostgreSQL.")
        bullet2 = Bullet(bullet_index=1, text="Deployed to AWS using Terraform.")
        bullet3 = Bullet(bullet_index=2, text="Wrote tests for the API.")
        resume = make_resume(experience=[make_role(bullets=[bullet, bullet2, bullet3])])
        assert check_unique_value_proposition(resume) is not None

    def test_has_impact_no_finding(self):
        bullet = Bullet(bullet_index=0, text="Built a Go service that generated $2M in revenue.")
        resume = make_resume(experience=[make_role(bullets=[bullet])])
        assert check_unique_value_proposition(resume) is None
