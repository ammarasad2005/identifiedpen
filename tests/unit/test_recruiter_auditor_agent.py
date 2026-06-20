"""Unit tests for the RecruiterAuditorAgent.

Run: pytest tests/unit/test_recruiter_auditor_agent.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    AgentResult, Bullet, ContactBlock, ResumeObject, Role, SkillsSection,
    StructuralStatus,
)

from identifiedpen.agents.auditor.recruiter_auditor import (
    RecruiterAuditorAgent, RecruiterAuditReport, RecruiterStatus,
)


@pytest.fixture
def agent():
    return RecruiterAuditorAgent()


@pytest.fixture
def strong_resume():
    return ResumeObject(
        resume_id="res_strong",
        source_file_ref="test.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.OK,
        contact=ContactBlock(name="Jane", email="jane@test.com", phone="555-1234",
                             location="SF, CA", linkedin_url="linkedin.com/in/jane"),
        summary="Backend engineer with 6 years building Go services for fintech.",
        experience=[
            Role(role_index=0, title="Senior Software Engineer", company="Stripe",
                 start_date="2022-03", end_date="present",
                 bullets=[
                     Bullet(bullet_index=0, text="Led the migration of 12 microservices to Kubernetes, reducing deploy time by 60%."),
                     Bullet(bullet_index=1, text="Mentored 3 junior engineers through their first production deployments."),
                     Bullet(bullet_index=2, text="Built a payments service generating $2.4M/day in transaction volume."),
                 ]),
        ],
        skills=SkillsSection(grouped={"Languages": ["Go", "Python"]}),
        raw_text="Backend engineer Go Python Kubernetes Stripe payments $2.4M deploy 60%",
    )


@pytest.fixture
def weak_resume():
    return ResumeObject(
        resume_id="res_weak",
        source_file_ref="test.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.OK,
        contact=ContactBlock(name="John", email="john@test.com"),
        summary=None,
        experience=[
            Role(role_index=0, title="Engineer", company="Co", start_date="2020", end_date="present",
                 bullets=[
                     Bullet(bullet_index=0, text="Responsible for managing things."),
                     Bullet(bullet_index=1, text="Worked on stuff."),
                     Bullet(bullet_index=2, text="Helped with significantly improving."),
                 ]),
        ],
        skills=None,
        raw_text="John Engineer stuff things",
    )


class TestAuditStrongResume:
    def test_returns_report(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert isinstance(report, RecruiterAuditReport)

    def test_score_reasonable(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert report.overall_score >= 55

    def test_has_subscores(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert len(report.subscores) == 7

    def test_json_roundtrip(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        restored = RecruiterAuditReport.model_validate_json(report.model_dump_json())
        assert restored.overall_score == report.overall_score


class TestAuditWeakResume:
    def test_score_low(self, agent, weak_resume):
        report = agent.audit(weak_resume)
        assert report.overall_score < 60

    def test_has_findings(self, agent, weak_resume):
        report = agent.audit(weak_resume)
        assert len(report.findings) >= 3


class TestAgentResult:
    def test_run_returns_agent_result(self, agent, strong_resume):
        result = agent.run(strong_resume)
        assert isinstance(result, AgentResult)

    def test_run_never_raises(self, agent):
        empty = ResumeObject(
            resume_id="empty", source_file_ref="empty.pdf",
            parsed_at="2026-06-20T14:30:22Z",
            structural_status=StructuralStatus.FAILED,
            contact=ContactBlock(name="Unknown", email="unknown@email.com"),
        )
        assert isinstance(agent.run(empty), AgentResult)
