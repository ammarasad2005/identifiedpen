"""Unit tests for the ATSAuditorAgent.

Tests cover:
- Full audit pipeline (ResumeObject → ATSAuditReport)
- Score computation
- Status determination (pass/warning/fail)
- AgentResult wrapping
- Error handling
- JSON serialization

Run: pytest tests/unit/test_ats_auditor_agent.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    AgentResult,
    Bullet,
    ContactBlock,
    EducationEntry,
    ResumeObject,
    Role,
    SkillsSection,
    StructuralStatus,
)

from identifiedpen.agents.auditor.ats_auditor import (
    ATSAuditorAgent,
    ATSAuditReport,
    ATSStatus,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def agent():
    return ATSAuditorAgent()


@pytest.fixture
def strong_resume():
    """A well-formatted resume that should score well."""
    return ResumeObject(
        resume_id="res_strong_001",
        source_file_ref="strong.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.OK,
        contact=ContactBlock(
            name="Jane Doe",
            email="jane.doe@email.com",
            phone="+1-555-0123",
            location="San Francisco, CA",
            linkedin_url="linkedin.com/in/janedoe",
            github_url="github.com/janedoe",
        ),
        summary="Backend engineer with 6 years of experience.",
        experience=[
            Role(
                role_index=0,
                title="Senior Software Engineer",
                company="Stripe",
                start_date="2022-03",
                end_date="present",
                bullets=[
                    Bullet(bullet_index=0, text="Owned the payments infrastructure in Go, processing $2.4M/day."),
                    Bullet(bullet_index=1, text="Migrated auth from JWT to OAuth2 using Kubernetes, reducing failures by 80%."),
                    Bullet(bullet_index=2, text="Built a PostgreSQL-backed analytics service with Python and Kafka."),
                ],
            ),
        ],
        education=[
            EducationEntry(institution="UC Berkeley", degree="B.S.", field="Computer Science", end_date="2018-05"),
        ],
        skills=SkillsSection(grouped={
            "Languages": ["Go", "Python", "TypeScript"],
            "Infrastructure": ["Kubernetes", "AWS", "Terraform"],
        }),
        raw_text="Jane Doe\nBackend engineer\nGo Python Kubernetes AWS PostgreSQL Kafka Docker React TypeScript Terraform\nExperience\nSenior Software Engineer\nStripe\nOwned the payments infrastructure in Go.\nEducation\nUC Berkeley\nB.S. Computer Science",
        section_map={"Experience": __import__("identifiedpen.schemas", fromlist=["Range"]).Range(start=100, end=300)},
    )


@pytest.fixture
def weak_resume():
    """A poorly formatted resume that should score poorly."""
    return ResumeObject(
        resume_id="res_weak_001",
        source_file_ref="weak.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.DEGRADED,
        contact=ContactBlock(
            name="John Smith",
            email="unknown@email.com",
        ),
        experience=[
            Role(
                role_index=0,
                title="Engineer",
                company="Unknown",
                start_date="2020",
                end_date="present",
                bullets=[
                    Bullet(bullet_index=0, text="Responsible for managing things."),
                    Bullet(bullet_index=1, text="Worked on stuff."),
                    Bullet(bullet_index=2, text="Helped with significantly improving things."),
                ],
            ),
        ],
        education=[],
        skills=None,
        raw_text="John Smith\nWorked on things.",
        section_map={},
    )


@pytest.fixture
def failed_resume():
    """A resume where ingestion completely failed."""
    return ResumeObject(
        resume_id="res_failed_001",
        source_file_ref="failed.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.FAILED,
        contact=ContactBlock(name="Unknown", email="unknown@email.com"),
        experience=[],
        education=[],
        raw_text="[INGESTION_ERROR] File not found",
        section_map={},
    )


# ---------------------------------------------------------------------------
# Audit Tests
# ---------------------------------------------------------------------------

class TestAuditStrongResume:
    def test_returns_audit_report(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert isinstance(report, ATSAuditReport)

    def test_score_is_reasonable(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert report.overall_score >= 60  # Should score well

    def test_has_subscores(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert len(report.subscores) == 9  # All dimensions

    def test_has_findings(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        # Even a strong resume may have some findings (e.g., no GitHub)
        assert isinstance(report.findings, list)

    def test_confidence_is_high(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert report.confidence >= 0.8

    def test_summary_not_empty(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert len(report.summary) > 0

    def test_json_roundtrip(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        json_str = report.model_dump_json()
        restored = ATSAuditReport.model_validate_json(json_str)
        assert restored.overall_score == report.overall_score


class TestAuditWeakResume:
    def test_returns_audit_report(self, agent, weak_resume):
        report = agent.audit(weak_resume)
        assert isinstance(report, ATSAuditReport)

    def test_score_is_low(self, agent, weak_resume):
        report = agent.audit(weak_resume)
        assert report.overall_score < 60

    def test_has_critical_findings(self, agent, weak_resume):
        report = agent.audit(weak_resume)
        critical = [f for f in report.findings if f.tier.value == "Critical"]
        assert len(critical) >= 1

    def test_confidence_is_low(self, agent, weak_resume):
        report = agent.audit(weak_resume)
        assert report.confidence < 0.7

    def test_status_is_fail(self, agent, weak_resume):
        report = agent.audit(weak_resume)
        assert report.status == ATSStatus.FAIL


class TestAuditFailedResume:
    def test_returns_audit_report(self, agent, failed_resume):
        report = agent.audit(failed_resume)
        assert isinstance(report, ATSAuditReport)

    def test_score_is_very_low(self, agent, failed_resume):
        report = agent.audit(failed_resume)
        assert report.overall_score < 30

    def test_confidence_is_very_low(self, agent, failed_resume):
        report = agent.audit(failed_resume)
        assert report.confidence < 0.2

    def test_has_critical_findings(self, agent, failed_resume):
        report = agent.audit(failed_resume)
        critical = [f for f in report.findings if f.tier.value == "Critical"]
        assert len(critical) >= 2  # Failed ingestion + missing email + missing experience


# ---------------------------------------------------------------------------
# AgentResult Interface Tests
# ---------------------------------------------------------------------------

class TestAgentResultInterface:
    def test_run_returns_agent_result(self, agent, strong_resume):
        result = agent.run(strong_resume)
        assert isinstance(result, AgentResult)

    def test_run_result_has_findings(self, agent, strong_resume):
        result = agent.run(strong_resume)
        assert result.findings is not None
        assert isinstance(result.findings, list)

    def test_run_result_has_confidence(self, agent, strong_resume):
        result = agent.run(strong_resume)
        assert 0.0 <= result.confidence <= 1.0

    def test_run_result_type_is_findings(self, agent, strong_resume):
        result = agent.run(strong_resume)
        assert result.result_type.value == "findings"

    def test_run_never_raises(self, agent, failed_resume):
        # Even with a failed resume, run() should return an AgentResult
        result = agent.run(failed_resume)
        assert isinstance(result, AgentResult)


# ---------------------------------------------------------------------------
# Scoring Tests
# ---------------------------------------------------------------------------

class TestScoring:
    def test_all_subscores_present(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        expected_dims = [
            "ats_readability", "section_completeness", "contact_quality",
            "experience_quality", "skills_quality", "keyword_coverage",
            "formatting_risks", "education_quality", "parseability",
        ]
        for dim in expected_dims:
            assert dim in report.subscores

    def test_subscore_scores_in_range(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        for subscore in report.subscores.values():
            assert 0 <= subscore.score <= 100

    def test_overall_score_in_range(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert 0 <= report.overall_score <= 100

    def test_pass_threshold(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        if report.overall_score >= 80:
            assert report.status == ATSStatus.PASS
        elif report.overall_score >= 60:
            assert report.status == ATSStatus.WARNING
        else:
            assert report.status == ATSStatus.FAIL
