"""Integration tests for the ATS audit pipeline.

Tests verify the full flow: ResumeIngestion → ATSAudit → ATSAuditReport,
including JSON serialization and cross-component integration.

Run: pytest tests/integration/test_ats_audit_pipeline.py -v
"""

from __future__ import annotations

from pathlib import Path

import pytest

from identifiedpen.schemas import ResumeObject, StructuralStatus
from identifiedpen.agents.auditor.resume_ingestion import ResumeIngestionAgent
from identifiedpen.agents.auditor.ats_auditor import (
    ATSAuditorAgent,
    ATSAuditReport,
    ATSStatus,
)


FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "resumes"


@pytest.fixture
def ingestion_agent():
    return ResumeIngestionAgent()


@pytest.fixture
def ats_agent():
    return ATSAuditorAgent()


class TestFullPipeline:
    """End-to-end: file → ResumeObject → ATSAuditReport."""

    def test_strong_resume_through_pipeline(self, ingestion_agent, ats_agent):
        """A well-formatted resume produces a high-scoring audit report."""
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)
        report = ats_agent.audit(resume)

        assert isinstance(report, ATSAuditReport)
        assert report.overall_score >= 50  # Should score reasonably
        assert len(report.subscores) == 9
        assert len(report.summary) > 0

    def test_weak_resume_through_pipeline(self, ingestion_agent, ats_agent):
        """A poorly formatted resume produces a low-scoring audit report."""
        file_path = str(FIXTURES_DIR / "sample_weak.txt")
        resume = ingestion_agent.ingest(file_path)
        report = ats_agent.audit(resume)

        assert isinstance(report, ATSAuditReport)
        assert report.overall_score < 70  # Should score poorly

    def test_json_roundtrip(self, ingestion_agent, ats_agent):
        """ATSAuditReport can be serialized to JSON and back."""
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)
        report = ats_agent.audit(resume)

        json_str = report.model_dump_json()
        restored = ATSAuditReport.model_validate_json(json_str)
        assert restored.overall_score == report.overall_score
        assert len(restored.findings) == len(report.findings)

    def test_findings_are_valid_audit_findings(self, ingestion_agent, ats_agent):
        """All findings in the report are valid AuditFinding objects."""
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)
        report = ats_agent.audit(resume)

        for finding in report.findings:
            assert finding.schema_version == "1.0"
            assert finding.source_agent == "ATS Auditor Agent"
            assert finding.category is not None
            assert finding.tier is not None
            assert len(finding.evidence) > 0
            assert len(finding.explanation) > 0
            assert len(finding.recommendation) > 0

    def test_failed_ingestion_produces_low_score(self, ingestion_agent, ats_agent):
        """A failed ingestion produces a very low ATS score."""
        resume = ingestion_agent.ingest("nonexistent.pdf")
        report = ats_agent.audit(resume)

        assert report.overall_score < 30
        assert report.status == ATSStatus.FAIL
