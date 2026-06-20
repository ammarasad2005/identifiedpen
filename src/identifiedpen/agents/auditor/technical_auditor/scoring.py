"""Technical audit scoring methodology.

Computes per-dimension subscores and the overall technical credibility
score from findings.

Scoring rule:
- Each dimension starts at 100.
- Critical: -25, High: -15, Medium: -8, Low: -3
- Floor at 0.
- Overall = weighted sum of dimensions.

Thresholds: >= 75 PASS, 50-74 WARNING, < 50 FAIL
"""

from __future__ import annotations

from identifiedpen.schemas import AuditFinding, FindingTier

from .models import TechnicalStatus, TechnicalSubScore

DIMENSION_WEIGHTS: dict[str, float] = {
    "evidence_coverage": 0.20,
    "skill_validation": 0.20,
    "project_credibility": 0.15,
    "experience_consistency": 0.15,
    "seniority_alignment": 0.20,
    "technical_plausibility": 0.10,
}

SEVERITY_PENALTIES: dict[FindingTier, int] = {
    FindingTier.CRITICAL: 25,
    FindingTier.HIGH: 15,
    FindingTier.MEDIUM: 8,
    FindingTier.LOW: 3,
}

PASS_THRESHOLD = 75
WARNING_THRESHOLD = 50


def compute_subscore(
    dimension: str, findings: list[AuditFinding]
) -> TechnicalSubScore:
    """Compute subscore for a dimension."""
    weight = DIMENSION_WEIGHTS.get(dimension, 0.0)
    score = 100
    critical_count = 0

    for finding in findings:
        penalty = SEVERITY_PENALTIES.get(finding.tier, 0)
        score -= penalty
        if finding.tier == FindingTier.CRITICAL:
            critical_count += 1

    score = max(0, score)

    if score >= PASS_THRESHOLD:
        status = TechnicalStatus.PASS
    elif score >= WARNING_THRESHOLD:
        status = TechnicalStatus.WARNING
    else:
        status = TechnicalStatus.FAIL

    return TechnicalSubScore(
        dimension=dimension,
        score=score,
        weight=weight,
        status=status,
        findings_count=len(findings),
        critical_count=critical_count,
    )


def compute_overall_score(subscores: dict[str, TechnicalSubScore]) -> int:
    """Weighted sum of subscores."""
    total = sum(s.score * s.weight for s in subscores.values())
    return round(total)


def compute_confidence(findings: list[AuditFinding], resume_has_experience: bool) -> float:
    """Compute confidence. Base on whether experience exists."""
    base = 0.85 if resume_has_experience else 0.3
    boost = min(0.1, len(findings) * 0.005)
    return min(0.95, base + boost)


def get_overall_status(score: int) -> TechnicalStatus:
    if score >= PASS_THRESHOLD:
        return TechnicalStatus.PASS
    elif score >= WARNING_THRESHOLD:
        return TechnicalStatus.WARNING
    else:
        return TechnicalStatus.FAIL


def generate_summary(
    score: int, status: TechnicalStatus,
    subscores: dict[str, TechnicalSubScore],
    findings: list[AuditFinding],
) -> str:
    critical = sum(1 for f in findings if f.tier == FindingTier.CRITICAL)
    high = sum(1 for f in findings if f.tier == FindingTier.HIGH)
    parts = [
        f"Technical Credibility: {score}/100 ({status.value})",
        f"Findings: {len(findings)} ({critical} critical, {high} high)",
    ]
    worst = sorted(subscores.values(), key=lambda s: s.score)[:3]
    if worst and worst[0].score < PASS_THRESHOLD:
        names = ", ".join(f"{s.dimension} ({s.score})" for s in worst if s.score < PASS_THRESHOLD)
        parts.append(f"Needs attention: {names}")
    return ". ".join(parts)
