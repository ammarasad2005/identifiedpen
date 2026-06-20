"""Integration tests for the recruiter audit pipeline.

Run: pytest tests/integration/test_recruiter_audit_pipeline.py -v
"""

from __future__ import annotations

from pathlib import Path

import pytest

from identifiedpen.agents.auditor.resume_ingestion import ResumeIngestionAgent
from identifiedpen.agents.auditor.recruiter_auditor import (
    RecruiterAuditorAgent, RecruiterAuditReport,
)


FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "resumes"


@pytest.fixture
def ingestion_agent():
    return ResumeIngestionAgent()


@pytest.fixture
def recruiter_agent():
    return RecruiterAuditorAgent()


class TestFullPipeline:
    def test_strong_resume_pipeline(self, ingestion_agent, recruiter_agent):
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)
        report = recruiter_agent.audit(resume)
        assert isinstance(report, RecruiterAuditReport)
        assert 0 <= report.overall_score <= 100
        assert len(report.subscores) == 7

    def test_weak_resume_pipeline(self, ingestion_agent, recruiter_agent):
        file_path = str(FIXTURES_DIR / "sample_weak.txt")
        resume = ingestion_agent.ingest(file_path)
        report = recruiter_agent.audit(resume)
        assert isinstance(report, RecruiterAuditReport)
        assert len(report.findings) > 0

    def test_findings_are_valid(self, ingestion_agent, recruiter_agent):
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)
        report = recruiter_agent.audit(resume)
        for f in report.findings:
            assert f.source_agent == "Recruiter Auditor Agent"
            assert f.category is not None
            assert f.tier is not None

    def test_json_roundtrip(self, ingestion_agent, recruiter_agent):
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = ingestion_agent.ingest(file_path)
        report = recruiter_agent.audit(resume)
        restored = RecruiterAuditReport.model_validate_json(report.model_dump_json())
        assert restored.overall_score == report.overall_score
