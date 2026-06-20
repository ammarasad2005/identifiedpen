"""Integration tests for the technical audit pipeline.

Tests verify the full flow: ResumeIngestion → TechnicalAudit → Report.

Run: pytest tests/integration/test_technical_audit_pipeline.py -v
"""

from __future__ import annotations

from pathlib import Path

import pytest

from identifiedpen.schemas import ResumeObject
from identifiedpen.agents.auditor.resume_ingestion import ResumeIngestionAgent
from identifiedpen.agents.auditor.technical_auditor import (
    TechnicalAuditorAgent,
    TechnicalAuditReport,
)


FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "resumes"


@pytest.fixture
def ingestion_agent():
    return ResumeIngestionAgent()


@pytest.fixture
def tech_agent():
    return TechnicalAuditorAgent()


class TestFullPipeline:
    def test_strong_resume_pipeline(self, ingestion_agent, tech_agent):
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)
        report = tech_agent.audit(resume)

        assert isinstance(report, TechnicalAuditReport)
        assert 0 <= report.overall_score <= 100
        assert len(report.subscores) == 6

    def test_weak_resume_pipeline(self, ingestion_agent, tech_agent):
        file_path = str(FIXTURES_DIR / "sample_weak.txt")
        resume = ingestion_agent.ingest(file_path)
        report = tech_agent.audit(resume)

        assert isinstance(report, TechnicalAuditReport)
        # Weak resume should have findings
        assert len(report.findings) > 0

    def test_findings_are_valid(self, ingestion_agent, tech_agent):
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)
        report = tech_agent.audit(resume)

        for finding in report.findings:
            assert finding.schema_version == "1.0"
            assert finding.source_agent == "Technical Auditor Agent"
            assert finding.category is not None
            assert finding.tier is not None

    def test_json_roundtrip(self, ingestion_agent, tech_agent):
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)
        report = tech_agent.audit(resume)

        json_str = report.model_dump_json()
        restored = TechnicalAuditReport.model_validate_json(json_str)
        assert restored.overall_score == report.overall_score
