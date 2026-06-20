"""Unit tests for the RedTeamAuditorAgent.

Run: pytest tests/unit/test_red_team_auditor_agent.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    AgentResult, AuditFinding, Bullet, ContactBlock, FindingCategory,
    FindingTier, FindingValidationStatus, ResumeLocation, ResumeObject,
    Role, StructuralStatus, Traceability,
)

from identifiedpen.agents.auditor.red_team_auditor import (
    RedTeamAuditorAgent, RedTeamAuditReport, RedTeamStatus,
)


def make_finding(
    finding_id="find_001",
    source_agent="ATS Auditor Agent",
    tier=FindingTier.HIGH,
    confidence=0.9,
    evidence="Responsible for managing the payments infrastructure.",
    recommendation="Rewrite this bullet.",
    category=FindingCategory.BULLET,
) -> AuditFinding:
    return AuditFinding(
        schema_version="1.0",
        finding_id=finding_id,
        source_agent=source_agent,
        source_agent_id="V8-ATS",
        run_id="run_001",
        category=category,
        severity=3,
        tier=tier,
        evidence=evidence,
        explanation="Test explanation.",
        recommendation=recommendation,
        resume_location=ResumeLocation(section="Experience", role_index=0, bullet_index=0),
        confidence=confidence,
        traceability=Traceability(agent_version="v1.0", produced_at="2026-06-20T14:30:25Z"),
        validation_status=FindingValidationStatus.VALIDATED,
    )


def make_resume(raw_text="Responsible for managing the payments infrastructure. Go Python Kubernetes.") -> ResumeObject:
    return ResumeObject(
        resume_id="res_test",
        source_file_ref="test.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.OK,
        contact=ContactBlock(name="Test", email="test@test.com"),
        experience=[
            Role(
                role_index=0, title="Engineer", company="Co",
                start_date="2022-01", end_date="present",
                bullets=[Bullet(bullet_index=0, text="Responsible for managing the payments infrastructure.")],
            )
        ],
        raw_text=raw_text,
    )


@pytest.fixture
def agent():
    return RedTeamAuditorAgent()


class TestAudit:
    def test_returns_report(self, agent):
        resume = make_resume()
        report = agent.audit([], [], [], resume)
        assert isinstance(report, RedTeamAuditReport)

    def test_no_findings_high_score(self, agent):
        """No auditor findings = no issues = high audit quality score."""
        resume = make_resume()
        report = agent.audit([], [], [], resume)
        assert report.overall_score >= 80

    def test_valid_findings_still_high_score(self, agent):
        """Well-supported findings = high audit quality."""
        resume = make_resume()
        finding = make_finding(
            evidence="Responsible for managing the payments infrastructure.",
            tier=FindingTier.HIGH,
            confidence=0.9,
        )
        report = agent.audit([finding], [], [], resume)
        assert report.overall_score >= 60

    def test_hallucinated_finding_lowers_score(self, agent):
        """Unsupported finding = lower audit quality."""
        resume = make_resume(raw_text="Some completely different text.")
        finding = make_finding(
            evidence="Built a quantum computing cluster with Q# and teleportation",
            tier=FindingTier.CRITICAL,
            confidence=0.9,
        )
        report = agent.audit([finding], [], [], resume)
        assert report.overall_score < 90

    def test_has_subscores(self, agent):
        resume = make_resume()
        report = agent.audit([], [], [], resume)
        assert len(report.subscores) == 8

    def test_has_duplicate_detection(self, agent):
        """Cross-auditor duplicates are detected."""
        resume = make_resume()
        ats = make_finding(finding_id="ats_001", source_agent="ATS Auditor Agent")
        rec = make_finding(finding_id="rec_001", source_agent="Recruiter Auditor Agent")
        report = agent.audit([ats], [], [rec], resume)
        assert len(report.duplicate_groups) >= 1

    def test_json_roundtrip(self, agent):
        resume = make_resume()
        report = agent.audit([], [], [], resume)
        json_str = report.model_dump_json()
        restored = RedTeamAuditReport.model_validate_json(json_str)
        assert restored.overall_score == report.overall_score


class TestAgentResult:
    def test_run_returns_agent_result(self, agent):
        resume = make_resume()
        result = agent.run([], [], [], resume)
        assert isinstance(result, AgentResult)

    def test_run_never_raises(self, agent):
        resume = make_resume()
        result = agent.run([], [], [], resume)
        assert isinstance(result, AgentResult)
        assert result.error is None
