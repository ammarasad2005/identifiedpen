"""Unit tests for the Red Team validation engine.

Run: pytest tests/unit/test_red_team_validation.py -v
"""

from __future__ import annotations

import pytest

from identifiedpen.schemas import (
    AuditFinding, Bullet, ContactBlock, FindingCategory, FindingTier,
    FindingValidationStatus, ResumeLocation, ResumeObject, Role,
    StructuralStatus, Traceability,
)

from identifiedpen.agents.auditor.red_team_auditor.models import RedTeamInput
from identifiedpen.agents.auditor.red_team_auditor.validation_engine import ValidationEngine
from identifiedpen.agents.auditor.red_team_auditor.utils import (
    confidence_calibrated, evidence_in_resume, has_traceability,
)


def make_finding(
    finding_id="find_001",
    source_agent="ATS Auditor Agent",
    evidence="Responsible for managing the payments infrastructure.",
    tier=FindingTier.HIGH,
    confidence=0.9,
    traceability=None,
) -> AuditFinding:
    if traceability is None:
        traceability = Traceability(
            agent_version="v1.0", produced_at="2026-06-20T14:30:25Z"
        )
    return AuditFinding(
        schema_version="1.0",
        finding_id=finding_id,
        source_agent=source_agent,
        source_agent_id="V8-ATS",
        run_id="run_001",
        category=FindingCategory.BULLET,
        severity=3,
        tier=tier,
        evidence=evidence,
        explanation="Test explanation.",
        recommendation="Test recommendation.",
        resume_location=ResumeLocation(section="Experience", role_index=0, bullet_index=0),
        confidence=confidence,
        traceability=traceability,
        validation_status=FindingValidationStatus.VALIDATED,
    )


def make_resume(raw_text="Responsible for managing the payments infrastructure. Go Python Kubernetes.") -> ResumeObject:
    return ResumeObject(
        resume_id="res_test",
        source_file_ref="test.pdf",
        parsed_at="2026-06-20T14:30:22Z",
        structural_status=StructuralStatus.OK,
        contact=ContactBlock(name="Test", email="test@test.com"),
        experience=[],
        raw_text=raw_text,
    )


class TestEvidenceInResume:
    def test_evidence_present(self):
        finding = make_finding(evidence="Responsible for managing the payments")
        resume = make_resume(raw_text="Responsible for managing the payments infrastructure.")
        assert evidence_in_resume(finding, resume) is True

    def test_evidence_absent(self):
        finding = make_finding(evidence="Built a quantum computing cluster with Q#")
        resume = make_resume(raw_text="Responsible for managing the payments infrastructure.")
        assert evidence_in_resume(finding, resume) is False

    def test_generic_evidence_skipped(self):
        finding = make_finding(evidence="experience list is empty")
        resume = make_resume(raw_text="Some text.")
        assert evidence_in_resume(finding, resume) is True


class TestConfidenceCalibrated:
    def test_critical_high_confidence_ok(self):
        finding = make_finding(tier=FindingTier.CRITICAL, confidence=0.9)
        assert confidence_calibrated(finding) is True

    def test_critical_low_confidence_bad(self):
        finding = make_finding(tier=FindingTier.CRITICAL, confidence=0.5)
        assert confidence_calibrated(finding) is False

    def test_high_low_confidence_bad(self):
        finding = make_finding(tier=FindingTier.HIGH, confidence=0.3)
        assert confidence_calibrated(finding) is False

    def test_low_any_confidence_ok(self):
        finding = make_finding(tier=FindingTier.LOW, confidence=0.1)
        assert confidence_calibrated(finding) is True


class TestValidationEngine:
    def test_valid_finding_no_issue(self):
        finding = make_finding(
            evidence="Responsible for managing the payments",
            tier=FindingTier.HIGH,
            confidence=0.9,
        )
        resume = make_resume(raw_text="Responsible for managing the payments infrastructure.")
        inp = RedTeamInput(resume=resume, ats_findings=[finding])
        engine = ValidationEngine()
        result = engine.validate(inp)
        assert len(result.findings) == 0

    def test_hallucinated_evidence_flagged(self):
        finding = make_finding(
            evidence="Built a quantum computing cluster with Q# and teleportation",
            tier=FindingTier.HIGH,
            confidence=0.9,
        )
        resume = make_resume(raw_text="Responsible for managing the payments infrastructure.")
        inp = RedTeamInput(resume=resume, ats_findings=[finding])
        engine = ValidationEngine()
        result = engine.validate(inp)
        assert result.hallucination_count == 1
        assert len(result.findings) >= 1

    def test_missing_traceability_flagged(self):
        finding = make_finding(
            traceability=Traceability(agent_version="", produced_at="2026-06-20T14:30:25Z"),
        )
        resume = make_resume()
        inp = RedTeamInput(resume=resume, ats_findings=[finding])
        engine = ValidationEngine()
        result = engine.validate(inp)
        assert result.missing_traceability_count == 1

    def test_uncalibrated_confidence_flagged(self):
        finding = make_finding(tier=FindingTier.CRITICAL, confidence=0.4)
        resume = make_resume()
        inp = RedTeamInput(resume=resume, ats_findings=[finding])
        engine = ValidationEngine()
        result = engine.validate(inp)
        assert result.uncalibrated_count == 1
