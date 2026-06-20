"""Example finding fixtures for testing and demo purposes.

These fixtures provide realistic AuditFinding instances that can be
used in unit tests, integration tests, and demo scripts.

Usage:
    from tests.fixtures.example_findings import make_duty_language_finding
"""

from __future__ import annotations

from identifiedpen.schemas import (
    AuditFinding,
    FindingCategory,
    FindingTier,
    FindingValidationStatus,
    ResumeLocation,
    Traceability,
)


def make_traceability(agent: str = "Bullet Classification Agent") -> Traceability:
    return Traceability(
        agent_version="v1.0.0",
        produced_at="2026-06-20T14:30:25Z",
        call_id="call_abc123",
    )


def make_duty_language_finding(
    run_id: str = "run_001",
    role_index: int = 0,
    bullet_index: int = 0,
    bullet_text: str = "Responsible for managing the payments infrastructure.",
) -> AuditFinding:
    """A Critical-tier finding: duty-language bullet in the most recent role."""
    return AuditFinding(
        finding_id="find_duty_001",
        source_agent="Bullet Classification Agent",
        source_agent_id="V3-A.4",
        run_id=run_id,
        category=FindingCategory.BULLET,
        severity=4,
        tier=FindingTier.CRITICAL,
        evidence=bullet_text,
        explanation=(
            f"Bullet at role {role_index}, bullet {bullet_index} uses duty-language "
            f"(starts with 'Responsible for') rather than achievement-language."
        ),
        recommendation=(
            "Rewrite as achievement-language with a strong verb and a quantified outcome. "
            "Pattern: verb + object + scope + outcome."
        ),
        resume_location=ResumeLocation(
            section="Experience",
            role_index=role_index,
            bullet_index=bullet_index,
        ),
        confidence=0.95,
        traceability=make_traceability(),
    )


def make_keyword_gap_finding(
    run_id: str = "run_001",
    keyword: str = "Kubernetes",
) -> AuditFinding:
    """A Critical-tier finding: required JD keyword missing from resume."""
    return AuditFinding(
        finding_id="find_keyword_001",
        source_agent="Synthesis & Output Agent",
        source_agent_id="V3-A.5",
        run_id=run_id,
        category=FindingCategory.KEYWORD,
        severity=5,
        tier=FindingTier.CRITICAL,
        evidence=f"Keyword '{keyword}' not found in resume.",
        explanation=(
            f"The JD marks '{keyword}' as required, but the resume does not contain "
            f"this keyword in any section."
        ),
        recommendation=(
            f"Add '{keyword}' to the Skills section or mention it in a bullet "
            f"where the candidate has truthfully used it."
        ),
        resume_location=ResumeLocation(section="Skills"),
        confidence=1.0,
        traceability=make_traceability("JD Ingestion Agent"),
    )


def make_parseability_finding(
    run_id: str = "run_001",
) -> AuditFinding:
    """A Critical-tier finding: two-column layout detected."""
    return AuditFinding(
        finding_id="find_parse_001",
        source_agent="ATS Hygiene Agent",
        source_agent_id="V3-A.3",
        run_id=run_id,
        category=FindingCategory.PARSEABILITY,
        severity=5,
        tier=FindingTier.CRITICAL,
        evidence="Resume uses a two-column layout on page 1.",
        explanation=(
            "Two-column layouts cause ATS parsers to read content in the wrong order, "
            "frequently orphaning bullets from their parent roles."
        ),
        recommendation="Switch to a single-column layout.",
        resume_location=ResumeLocation(section="full_page"),
        confidence=0.98,
        traceability=make_traceability("ATS Hygiene Agent"),
    )


def make_metric_without_baseline_finding(
    run_id: str = "run_001",
    role_index: int = 0,
    bullet_index: int = 1,
) -> AuditFinding:
    """A High-tier finding: metric without baseline."""
    return AuditFinding(
        finding_id="find_metric_001",
        source_agent="Synthesis & Output Agent",
        source_agent_id="V3-A.5",
        run_id=run_id,
        category=FindingCategory.METRIC,
        severity=3,
        tier=FindingTier.HIGH,
        evidence="Improved performance by 50%.",
        explanation=(
            "Metric '50%' has no baseline. 'Improved by 50%' does not say from what. "
            "Reviewers cannot calibrate the improvement without a baseline."
        ),
        recommendation="Add a baseline: 'Reduced latency from 200ms to 100ms (50% reduction)'.",
        resume_location=ResumeLocation(
            section="Experience",
            role_index=role_index,
            bullet_index=bullet_index,
        ),
        confidence=0.85,
        traceability=make_traceability(),
        validation_status=FindingValidationStatus.VALIDATED,
    )
