"""Unit tests for the Red Team deduplication engine.

Run: pytest tests/unit/test_red_team_deduplication.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    AuditFinding, ContactBlock, FindingCategory, FindingTier,
    FindingValidationStatus, ResumeLocation, ResumeObject,
    StructuralStatus, Traceability,
)

from identifiedpen.agents.auditor.red_team_auditor.models import RedTeamInput
from identifiedpen.agents.auditor.red_team_auditor.deduplication_engine import DeduplicationEngine


def make_finding(
    finding_id="find_001",
    source_agent="ATS Auditor Agent",
    category=FindingCategory.BULLET,
    evidence="Responsible for managing the payments infrastructure.",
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
        tier=FindingTier.HIGH,
        evidence=evidence,
        explanation="Test explanation.",
        recommendation="Test recommendation.",
        resume_location=ResumeLocation(section=section, role_index=role_index, bullet_index=bullet_index),
        confidence=0.9,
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
        raw_text="Test resume text.",
    )


class TestDeduplication:
    def test_no_duplicates(self):
        """Findings from same auditor are not duplicates."""
        findings = [
            make_finding(finding_id="f1", source_agent="ATS Auditor Agent"),
            make_finding(finding_id="f2", source_agent="ATS Auditor Agent"),
        ]
        inp = RedTeamInput(resume=make_resume(), ats_findings=findings)
        engine = DeduplicationEngine()
        result = engine.deduplicate(inp)
        assert result.total_groups == 0

    def test_cross_auditor_duplicate(self):
        """Same issue from different auditors = duplicate."""
        ats = make_finding(finding_id="ats_001", source_agent="ATS Auditor Agent")
        rec = make_finding(finding_id="rec_001", source_agent="Recruiter Auditor Agent")
        inp = RedTeamInput(
            resume=make_resume(),
            ats_findings=[ats],
            recruiter_findings=[rec],
        )
        engine = DeduplicationEngine()
        result = engine.deduplicate(inp)
        assert result.total_groups == 1
        assert result.total_duplicates == 2

    def test_different_category_not_duplicate(self):
        """Different categories = not duplicate."""
        ats = make_finding(
            finding_id="ats_001",
            source_agent="ATS Auditor Agent",
            category=FindingCategory.PARSEABILITY,
        )
        rec = make_finding(
            finding_id="rec_001",
            source_agent="Recruiter Auditor Agent",
            category=FindingCategory.BULLET,
        )
        inp = RedTeamInput(
            resume=make_resume(),
            ats_findings=[ats],
            recruiter_findings=[rec],
        )
        engine = DeduplicationEngine()
        result = engine.deduplicate(inp)
        assert result.total_groups == 0

    def test_three_auditor_duplicate(self):
        """All three auditors flag the same issue."""
        ats = make_finding(finding_id="ats_001", source_agent="ATS Auditor Agent")
        tech = make_finding(finding_id="tech_001", source_agent="Technical Auditor Agent")
        rec = make_finding(finding_id="rec_001", source_agent="Recruiter Auditor Agent")
        inp = RedTeamInput(
            resume=make_resume(),
            ats_findings=[ats],
            technical_findings=[tech],
            recruiter_findings=[rec],
        )
        engine = DeduplicationEngine()
        result = engine.deduplicate(inp)
        assert result.total_groups == 1
        assert result.total_duplicates == 3
