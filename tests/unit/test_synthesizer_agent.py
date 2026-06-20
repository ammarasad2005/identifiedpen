"""Unit tests for the AuditSynthesizerAgent.

Run: pytest tests/unit/test_synthesizer_agent.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    AgentResult, AuditFinding, Bullet, ContactBlock, FindingCategory,
    FindingTier, FindingValidationStatus, ResumeLocation, ResumeObject,
    Role, StructuralStatus, Traceability,
)

from identifiedpen.agents.auditor.ats_auditor.models import ATSAuditReport, ATSStatus, ATSSubScore
from identifiedpen.agents.auditor.technical_auditor.models import (
    TechnicalAuditReport, TechnicalStatus, TechnicalSubScore,
)
from identifiedpen.agents.auditor.recruiter_auditor.models import (
    RecruiterAuditReport, RecruiterStatus, RecruiterSubScore,
)
from identifiedpen.agents.auditor.red_team_auditor.models import (
    RedTeamAuditReport, RedTeamStatus, RedTeamSubScore,
)
from identifiedpen.agents.auditor.audit_synthesizer import (
    AuditSynthesizerAgent, CompositeAuditReport, FindingStatus,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def make_finding(
    finding_id="find_001",
    source_agent="ATS Auditor Agent",
    tier=FindingTier.HIGH,
    confidence=0.9,
    evidence="Responsible for managing the payments infrastructure.",
    category=FindingCategory.BULLET,
    section="Experience",
    role_index=0,
    bullet_index=0,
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
        recommendation="Rewrite this bullet.",
        resume_location=ResumeLocation(section=section, role_index=role_index, bullet_index=bullet_index),
        confidence=confidence,
        traceability=Traceability(agent_version="v1.0", produced_at="2026-06-20T14:30:25Z"),
        validation_status=FindingValidationStatus.VALIDATED,
    )


def make_resume() -> ResumeObject:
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
                bullets=[Bullet(bullet_index=0, text="Responsible for managing things.")],
            )
        ],
        raw_text="Test resume text with Go Python Kubernetes.",
    )


def make_ats_report(findings=None, score=75, confidence=0.9) -> ATSAuditReport:
    return ATSAuditReport(
        schema_version="1.0",
        report_id="ats_001",
        resume_id="res_test",
        run_id="run_001",
        audit_timestamp="2026-06-20T14:30:25Z",
        overall_score=score,
        confidence=confidence,
        subscores={},
        findings=findings or [],
        status=ATSStatus.WARNING,
        summary="ATS summary.",
    )


def make_tech_report(findings=None, score=70, confidence=0.85) -> TechnicalAuditReport:
    return TechnicalAuditReport(
        schema_version="1.0",
        report_id="tech_001",
        resume_id="res_test",
        run_id="run_001",
        audit_timestamp="2026-06-20T14:30:25Z",
        overall_score=score,
        confidence=confidence,
        subscores={},
        findings=findings or [],
        status=TechnicalStatus.WARNING,
        summary="Tech summary.",
    )


def make_rec_report(findings=None, score=65, confidence=0.8) -> RecruiterAuditReport:
    return RecruiterAuditReport(
        schema_version="1.0",
        report_id="rec_001",
        resume_id="res_test",
        run_id="run_001",
        audit_timestamp="2026-06-20T14:30:25Z",
        overall_score=score,
        confidence=confidence,
        subscores={},
        findings=findings or [],
        status=RecruiterStatus.WARNING,
        summary="Rec summary.",
    )


def make_red_team_report(
    findings=None, score=80, confidence=0.9,
    duplicate_groups=None, contradiction_pairs=None,
) -> RedTeamAuditReport:
    from identifiedpen.agents.auditor.red_team_auditor.models import (
        DuplicateGroup, ContradictionPair,
    )
    return RedTeamAuditReport(
        schema_version="1.0",
        report_id="red_001",
        resume_id="res_test",
        run_id="run_001",
        audit_timestamp="2026-06-20T14:30:25Z",
        overall_score=score,
        confidence=confidence,
        subscores={},
        findings=findings or [],
        duplicate_groups=duplicate_groups or [],
        contradiction_pairs=contradiction_pairs or [],
        total_auditor_findings=0,
        total_red_team_findings=0,
        status=RedTeamStatus.PASS,
        summary="Red Team summary.",
    )


@pytest.fixture
def agent():
    return AuditSynthesizerAgent()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestSynthesize:
    def test_returns_composite_report(self, agent):
        resume = make_resume()
        result = agent.synthesize(
            make_ats_report(), make_tech_report(), make_rec_report(),
            make_red_team_report(), resume,
        )
        assert isinstance(result, CompositeAuditReport)

    def test_no_findings_empty_queue(self, agent):
        resume = make_resume()
        result = agent.synthesize(
            make_ats_report(), make_tech_report(), make_rec_report(),
            make_red_team_report(), resume,
        )
        assert len(result.optimization_queue) == 0
        assert len(result.all_findings) == 0

    def test_single_finding_accepted(self, agent):
        """A single-auditor finding should be ACCEPTED_WITH_WARNING."""
        resume = make_resume()
        finding = make_finding(
            finding_id="ats_001",
            source_agent="ATS Auditor Agent",
            evidence="Responsible for managing the payments infrastructure.",
        )
        result = agent.synthesize(
            make_ats_report(findings=[finding]),
            make_tech_report(),
            make_rec_report(),
            make_red_team_report(),
            resume,
        )
        assert len(result.all_findings) == 1
        assert result.all_findings[0].status == FindingStatus.ACCEPTED_WITH_WARNING

    def test_dual_auditor_agreement_accepted(self, agent):
        """Two auditors flagging the same issue = ACCEPTED."""
        resume = make_resume()
        ats_finding = make_finding(
            finding_id="ats_001", source_agent="ATS Auditor Agent",
            evidence="Responsible for managing the payments infrastructure.",
        )
        rec_finding = make_finding(
            finding_id="rec_001", source_agent="Recruiter Auditor Agent",
            evidence="Responsible for managing the payments infrastructure.",
        )
        result = agent.synthesize(
            make_ats_report(findings=[ats_finding]),
            make_tech_report(),
            make_rec_report(findings=[rec_finding]),
            make_red_team_report(),
            resume,
        )
        assert len(result.all_findings) == 1
        assert result.all_findings[0].status == FindingStatus.ACCEPTED

    def test_has_optimization_queue(self, agent):
        """Accepted findings generate optimization tasks."""
        resume = make_resume()
        finding = make_finding(
            finding_id="ats_001",
            source_agent="ATS Auditor Agent",
            evidence="Responsible for managing the payments infrastructure.",
            category=FindingCategory.BULLET,
        )
        result = agent.synthesize(
            make_ats_report(findings=[finding]),
            make_tech_report(),
            make_rec_report(),
            make_red_team_report(),
            resume,
        )
        assert len(result.optimization_queue) >= 1

    def test_has_confidence_metrics(self, agent):
        resume = make_resume()
        result = agent.synthesize(
            make_ats_report(), make_tech_report(), make_rec_report(),
            make_red_team_report(), resume,
        )
        assert result.confidence_metrics is not None
        assert 0 <= result.confidence_metrics.composite_confidence <= 1.0

    def test_has_trust_metrics(self, agent):
        resume = make_resume()
        result = agent.synthesize(
            make_ats_report(), make_tech_report(), make_rec_report(),
            make_red_team_report(), resume,
        )
        assert result.trust_metrics is not None
        assert 0 <= result.trust_metrics.overall_trust <= 1.0

    def test_json_roundtrip(self, agent):
        resume = make_resume()
        result = agent.synthesize(
            make_ats_report(), make_tech_report(), make_rec_report(),
            make_red_team_report(), resume,
        )
        json_str = result.model_dump_json()
        restored = CompositeAuditReport.model_validate_json(json_str)
        assert restored.overall_resume_score == result.overall_resume_score


class TestAgentResult:
    def test_run_returns_agent_result(self, agent):
        resume = make_resume()
        result = agent.run(
            make_ats_report(), make_tech_report(), make_rec_report(),
            make_red_team_report(), resume,
        )
        assert isinstance(result, AgentResult)

    def test_run_never_raises(self, agent):
        resume = make_resume()
        result = agent.run(
            make_ats_report(), make_tech_report(), make_rec_report(),
            make_red_team_report(), resume,
        )
        assert isinstance(result, AgentResult)
        assert result.error is None
