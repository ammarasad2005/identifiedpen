"""Integration tests for the Red Team audit pipeline.

Tests verify the full flow: ResumeIngestion → ATS/Tech/Recruiter Audit → Red Team.

Run: pytest tests/integration/test_red_team_pipeline.py -v
"""

from __future__ import annotations

from pathlib import Path

import pytest

from identifiedpen.agents.auditor.resume_ingestion import ResumeIngestionAgent
from identifiedpen.agents.auditor.ats_auditor import ATSAuditorAgent
from identifiedpen.agents.auditor.technical_auditor import TechnicalAuditorAgent
from identifiedpen.agents.auditor.recruiter_auditor import RecruiterAuditorAgent
from identifiedpen.agents.auditor.red_team_auditor import (
    RedTeamAuditorAgent, RedTeamAuditReport, RedTeamStatus,
)


FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "resumes"


@pytest.fixture
def ingestion_agent():
    return ResumeIngestionAgent()


@pytest.fixture
def ats_agent():
    return ATSAuditorAgent()


@pytest.fixture
def tech_agent():
    return TechnicalAuditorAgent()


@pytest.fixture
def rec_agent():
    return RecruiterAuditorAgent()


@pytest.fixture
def red_team_agent():
    return RedTeamAuditorAgent()


class TestFullPipeline:
    """End-to-end: file → ResumeObject → 3 Auditors → Red Team."""

    def test_full_pipeline_strong_resume(
        self, ingestion_agent, ats_agent, tech_agent, rec_agent, red_team_agent
    ):
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)

        ats_report = ats_agent.audit(resume)
        tech_report = tech_agent.audit(resume)
        rec_report = rec_agent.audit(resume)

        red_team_report = red_team_agent.audit(
            ats_report.findings,
            tech_report.findings,
            rec_report.findings,
            resume,
        )

        assert isinstance(red_team_report, RedTeamAuditReport)
        assert 0 <= red_team_report.overall_score <= 100
        assert len(red_team_report.subscores) == 8
        assert red_team_report.total_auditor_findings > 0

    def test_full_pipeline_weak_resume(
        self, ingestion_agent, ats_agent, tech_agent, rec_agent, red_team_agent
    ):
        file_path = str(FIXTURES_DIR / "sample_weak.txt")
        resume = ingestion_agent.ingest(file_path)

        ats_report = ats_agent.audit(resume)
        tech_report = tech_agent.audit(resume)
        rec_report = rec_agent.audit(resume)

        red_team_report = red_team_agent.audit(
            ats_report.findings,
            tech_report.findings,
            rec_report.findings,
            resume,
        )

        assert isinstance(red_team_report, RedTeamAuditReport)
        # Weak resumes produce more findings → more to validate
        assert red_team_report.total_auditor_findings > 0

    def test_red_team_findings_are_valid(self, red_team_agent):
        """Red Team findings have proper structure."""
        from identifiedpen.schemas import (
            AuditFinding, ContactBlock, FindingCategory, FindingTier,
            FindingValidationStatus, ResumeLocation, ResumeObject,
            StructuralStatus, Traceability,
        )

        resume = ResumeObject(
            resume_id="res_test",
            source_file_ref="test.pdf",
            parsed_at="2026-06-20T14:30:22Z",
            structural_status=StructuralStatus.OK,
            contact=ContactBlock(name="Test", email="test@test.com"),
            raw_text="Test resume with Go Python Kubernetes.",
        )

        finding = AuditFinding(
            schema_version="1.0",
            finding_id="test_001",
            source_agent="ATS Auditor Agent",
            source_agent_id="V8-ATS",
            run_id="run_001",
            category=FindingCategory.BULLET,
            severity=3,
            tier=FindingTier.HIGH,
            evidence="Responsible for managing things",
            explanation="Test.",
            recommendation="Rewrite.",
            resume_location=ResumeLocation(section="Experience"),
            confidence=0.9,
            traceability=Traceability(agent_version="v1.0", produced_at="2026-06-20T14:30:25Z"),
            validation_status=FindingValidationStatus.VALIDATED,
        )

        report = red_team_agent.audit([finding], [], [], resume)

        for f in report.findings:
            assert f.schema_version == "1.0"
            assert f.source_agent == "Red Team Auditor Agent"
            assert f.category is not None
            assert f.tier is not None

    def test_json_roundtrip(
        self, ingestion_agent, ats_agent, tech_agent, rec_agent, red_team_agent
    ):
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)
        ats_report = ats_agent.audit(resume)
        tech_report = tech_agent.audit(resume)
        rec_report = rec_agent.audit(resume)

        report = red_team_agent.audit(
            ats_report.findings, tech_report.findings, rec_report.findings, resume
        )

        json_str = report.model_dump_json()
        restored = RedTeamAuditReport.model_validate_json(json_str)
        assert restored.overall_score == report.overall_score
        assert len(restored.findings) == len(report.findings)
