"""Unit tests for the Red Team contradiction engine.

Run: pytest tests/unit/test_red_team_contradiction.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    AuditFinding, ContactBlock, FindingCategory, FindingTier,
    FindingValidationStatus, ResumeLocation, ResumeObject,
    StructuralStatus, Traceability,
)

from identifiedpen.agents.auditor.red_team_auditor.models import RedTeamInput
from identifiedpen.agents.auditor.red_team_auditor.contradiction_engine import ContradictionEngine


def make_finding(
    finding_id="find_001",
    source_agent="ATS Auditor Agent",
    tier=FindingTier.HIGH,
    recommendation="Rewrite this bullet.",
    evidence="Responsible for managing the payments infrastructure.",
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
        raw_text="Responsible for managing the payments infrastructure.",
    )


class TestContradiction:
    def test_no_contradiction(self):
        """Different categories, different locations = no contradiction."""
        ats = make_finding(
            finding_id="ats_001",
            source_agent="ATS Auditor Agent",
            category=FindingCategory.PARSEABILITY,
        )
        rec = make_finding(
            finding_id="rec_001",
            source_agent="Recruiter Auditor Agent",
            category=FindingCategory.SIGNAL,
        )
        inp = RedTeamInput(
            resume=make_resume(),
            ats_findings=[ats],
            recruiter_findings=[rec],
        )
        engine = ContradictionEngine()
        result = engine.analyze(inp)
        assert len(result.contradiction_pairs) == 0

    def test_severity_mismatch(self):
        """Same issue, very different severity tiers."""
        ats = make_finding(
            finding_id="ats_001",
            source_agent="ATS Auditor Agent",
            tier=FindingTier.CRITICAL,
        )
        rec = make_finding(
            finding_id="rec_001",
            source_agent="Recruiter Auditor Agent",
            tier=FindingTier.LOW,
        )
        inp = RedTeamInput(
            resume=make_resume(),
            ats_findings=[ats],
            recruiter_findings=[rec],
        )
        engine = ContradictionEngine()
        result = engine.analyze(inp)
        assert result.severity_mismatches == 1
        assert len(result.contradiction_pairs) == 1

    def test_recommendation_conflict(self):
        """Same issue, conflicting recommendations."""
        ats = make_finding(
            finding_id="ats_001",
            source_agent="ATS Auditor Agent",
            recommendation="Add more detail to this bullet.",
        )
        rec = make_finding(
            finding_id="rec_001",
            source_agent="Recruiter Auditor Agent",
            recommendation="Reduce this bullet to be more concise.",
        )
        inp = RedTeamInput(
            resume=make_resume(),
            ats_findings=[ats],
            recruiter_findings=[rec],
        )
        engine = ContradictionEngine()
        result = engine.analyze(inp)
        assert result.recommendation_conflicts == 1
