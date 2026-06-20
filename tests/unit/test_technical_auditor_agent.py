"""Unit tests for the TechnicalAuditorAgent.

Run: pytest tests/unit/test_technical_auditor_agent.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    AgentResult,
    Bullet,
    ContactBlock,
    ResumeObject,
    Role,
    SkillsSection,
    StructuralStatus,
)

from identifiedpen.agents.auditor.technical_auditor import (
    TechnicalAuditorAgent,
    TechnicalAuditReport,
    TechnicalStatus,
)


@pytest.fixture
def agent():
    return TechnicalAuditorAgent()


@pytest.fixture
def strong_resume():
    return ResumeObject(
        resume_id="res_strong",
        source_file_ref="test.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.OK,
        contact=ContactBlock(name="Jane", email="jane@test.com"),
        experience=[
            Role(
                role_index=0,
                title="Senior Software Engineer",
                company="Stripe",
                start_date="2022-03",
                end_date="present",
                bullets=[
                    Bullet(bullet_index=0, text="Led the migration of 12 microservices to Kubernetes, reducing deploy time by 60%."),
                    Bullet(bullet_index=1, text="Designed a distributed caching layer using Redis, cutting p99 latency from 480ms to 95ms."),
                    Bullet(bullet_index=2, text="Mentored 3 junior engineers through their first production deployments."),
                ],
            ),
        ],
        skills=SkillsSection(grouped={
            "Languages": ["Go", "Python"],
            "Infrastructure": ["Kubernetes", "AWS"],
        }),
        raw_text="Go Python Kubernetes AWS Redis",
    )


@pytest.fixture
def weak_resume():
    return ResumeObject(
        resume_id="res_weak",
        source_file_ref="test.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.OK,
        contact=ContactBlock(name="John", email="john@test.com"),
        experience=[
            Role(
                role_index=0,
                title="Senior Software Engineer",
                company="Unknown",
                start_date="2020",
                end_date="present",
                bullets=[
                    Bullet(bullet_index=0, text="Responsible for things."),
                    Bullet(bullet_index=1, text="Worked on stuff."),
                    Bullet(bullet_index=2, text="Helped with significantly improving."),
                ],
            ),
        ],
        skills=SkillsSection(flat=[f"Tech{i}" for i in range(35)]),
        raw_text="Some text.",
    )


class TestAuditStrongResume:
    def test_returns_report(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert isinstance(report, TechnicalAuditReport)

    def test_score_reasonable(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert report.overall_score >= 60

    def test_has_subscores(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert len(report.subscores) == 6

    def test_confidence_high(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        assert report.confidence >= 0.8

    def test_json_roundtrip(self, agent, strong_resume):
        report = agent.audit(strong_resume)
        json_str = report.model_dump_json()
        restored = TechnicalAuditReport.model_validate_json(json_str)
        assert restored.overall_score == report.overall_score


class TestAuditWeakResume:
    def test_score_low(self, agent, weak_resume):
        report = agent.audit(weak_resume)
        assert report.overall_score < 60

    def test_has_findings(self, agent, weak_resume):
        report = agent.audit(weak_resume)
        assert len(report.findings) >= 3

    def test_status_fail_or_warning(self, agent, weak_resume):
        report = agent.audit(weak_resume)
        assert report.status in (TechnicalStatus.FAIL, TechnicalStatus.WARNING)


class TestAgentResultInterface:
    def test_run_returns_agent_result(self, agent, strong_resume):
        result = agent.run(strong_resume)
        assert isinstance(result, AgentResult)

    def test_run_has_findings(self, agent, strong_resume):
        result = agent.run(strong_resume)
        assert result.findings is not None

    def test_run_never_raises(self, agent):
        empty_resume = ResumeObject(
            resume_id="empty",
            source_file_ref="empty.pdf",
            parsed_at="2026-06-20T14:30:22Z",
            structural_status=StructuralStatus.FAILED,
            contact=ContactBlock(name="Unknown", email="unknown@email.com"),
        )
        result = agent.run(empty_resume)
        assert isinstance(result, AgentResult)
