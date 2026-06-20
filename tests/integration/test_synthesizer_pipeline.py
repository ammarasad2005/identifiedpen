"""Integration tests for the audit synthesizer pipeline.

Tests verify: ResumeIngestion → ATS/Tech/Recruiter/RedTeam → Synthesizer.

Run: pytest tests/integration/test_synthesizer_pipeline.py -v
"""

from __future__ import annotations

from pathlib import Path

import pytest

from identifiedpen.agents.auditor.resume_ingestion import ResumeIngestionAgent
from identifiedpen.agents.auditor.ats_auditor import ATSAuditorAgent
from identifiedpen.agents.auditor.technical_auditor import TechnicalAuditorAgent
from identifiedpen.agents.auditor.recruiter_auditor import RecruiterAuditorAgent
from identifiedpen.agents.auditor.red_team_auditor import RedTeamAuditorAgent
from identifiedpen.agents.auditor.audit_synthesizer import (
    AuditSynthesizerAgent, CompositeAuditReport, FindingStatus,
)


FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "resumes"


@pytest.fixture
def agents():
    return {
        "ingestion": ResumeIngestionAgent(),
        "ats": ATSAuditorAgent(),
        "tech": TechnicalAuditorAgent(),
        "rec": RecruiterAuditorAgent(),
        "red": RedTeamAuditorAgent(),
        "synth": AuditSynthesizerAgent(),
    }


class TestFullPipeline:
    """End-to-end: file → all auditors → synthesizer → composite report."""

    def test_strong_resume_full_pipeline(self, agents):
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = agents["ingestion"].ingest(file_path)

        ats = agents["ats"].audit(resume)
        tech = agents["tech"].audit(resume)
        rec = agents["rec"].audit(resume)
        red = agents["red"].audit(ats.findings, tech.findings, rec.findings, resume)

        composite = agents["synth"].synthesize(ats, tech, rec, red, resume)

        assert isinstance(composite, CompositeAuditReport)
        assert 0 <= composite.overall_resume_score <= 100
        assert composite.total_auditor_findings > 0
        assert composite.total_composite_findings > 0

    def test_weak_resume_full_pipeline(self, agents):
        file_path = str(FIXTURES_DIR / "sample_weak.txt")
        resume = agents["ingestion"].ingest(file_path)

        ats = agents["ats"].audit(resume)
        tech = agents["tech"].audit(resume)
        rec = agents["rec"].audit(resume)
        red = agents["red"].audit(ats.findings, tech.findings, rec.findings, resume)

        composite = agents["synth"].synthesize(ats, tech, rec, red, resume)

        assert isinstance(composite, CompositeAuditReport)
        # Weak resume should have more findings
        assert composite.total_composite_findings > 0

    def test_optimization_queue_generated(self, agents):
        file_path = str(FIXTURES_DIR / "sample_weak.txt")
        resume = agents["ingestion"].ingest(file_path)

        ats = agents["ats"].audit(resume)
        tech = agents["tech"].audit(resume)
        rec = agents["rec"].audit(resume)
        red = agents["red"].audit(ats.findings, tech.findings, rec.findings, resume)

        composite = agents["synth"].synthesize(ats, tech, rec, red, resume)

        # Weak resume should produce optimization tasks
        assert len(composite.optimization_queue) > 0

    def test_findings_categorized(self, agents):
        """Findings are properly categorized by status."""
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = agents["ingestion"].ingest(file_path)

        ats = agents["ats"].audit(resume)
        tech = agents["tech"].audit(resume)
        rec = agents["rec"].audit(resume)
        red = agents["red"].audit(ats.findings, tech.findings, rec.findings, resume)

        composite = agents["synth"].synthesize(ats, tech, rec, red, resume)

        total = (
            composite.total_accepted
            + composite.total_disputed
            + composite.total_rejected
            + composite.total_deferred
        )
        assert total == composite.total_composite_findings

    def test_json_roundtrip(self, agents):
        file_path = str(FIXTURES_DIR / "sample_strong.txt")
        resume = agents["ingestion"].ingest(file_path)

        ats = agents["ats"].audit(resume)
        tech = agents["tech"].audit(resume)
        rec = agents["rec"].audit(resume)
        red = agents["red"].audit(ats.findings, tech.findings, rec.findings, resume)

        composite = agents["synth"].synthesize(ats, tech, rec, red, resume)

        json_str = composite.model_dump_json()
        restored = CompositeAuditReport.model_validate_json(json_str)
        assert restored.overall_resume_score == composite.overall_resume_score
        assert len(restored.all_findings) == len(composite.all_findings)
        assert len(restored.optimization_queue) == len(composite.optimization_queue)
