"""Recruiter audit scoring methodology.

Thresholds: >= 70 PASS, 45-69 WARNING, < 45 FAIL
"""

from __future__ import annotations

from identifiedpen.schemas import AuditFinding, FindingTier

from .models import RecruiterStatus, RecruiterSubScore

DIMENSION_WEIGHTS: dict[str, float] = {
    "recruiter_readability": 0.15,
    "achievement_quality": 0.20,
    "impact_quantification": 0.20,
    "career_narrative": 0.15,
    "progression": 0.10,
    "differentiation": 0.10,
    "hiring_potential": 0.10,
}

SEVERITY_PENALTIES: dict[FindingTier, int] = {
    FindingTier.CRITICAL: 25,
    FindingTier.HIGH: 15,
    FindingTier.MEDIUM: 8,
    FindingTier.LOW: 3,
}

PASS_THRESHOLD = 70
WARNING_THRESHOLD = 45


def compute_subscore(dimension: str, findings: list[AuditFinding]) -> RecruiterSubScore:
    weight = DIMENSION_WEIGHTS.get(dimension, 0.0)
    score = 100
    critical_count = 0
    for finding in findings:
        score -= SEVERITY_PENALTIES.get(finding.tier, 0)
        if finding.tier == FindingTier.CRITICAL:
            critical_count += 1
    score = max(0, score)
    if score >= PASS_THRESHOLD:
        status = RecruiterStatus.PASS
    elif score >= WARNING_THRESHOLD:
        status = RecruiterStatus.WARNING
    else:
        status = RecruiterStatus.FAIL
    return RecruiterSubScore(
        dimension=dimension, score=score, weight=weight, status=status,
        findings_count=len(findings), critical_count=critical_count,
    )


def compute_overall_score(subscores: dict[str, RecruiterSubScore]) -> int:
    return round(sum(s.score * s.weight for s in subscores.values()))


def compute_confidence(findings: list[AuditFinding], has_experience: bool) -> float:
    base = 0.85 if has_experience else 0.3
    return min(0.95, base + min(0.1, len(findings) * 0.005))


def get_overall_status(score: int) -> RecruiterStatus:
    if score >= PASS_THRESHOLD:
        return RecruiterStatus.PASS
    elif score >= WARNING_THRESHOLD:
        return RecruiterStatus.WARNING
    else:
        return RecruiterStatus.FAIL


def generate_summary(
    score: int, status: RecruiterStatus,
    subscores: dict[str, RecruiterSubScore],
    findings: list[AuditFinding],
) -> str:
    critical = sum(1 for f in findings if f.tier == FindingTier.CRITICAL)
    high = sum(1 for f in findings if f.tier == FindingTier.HIGH)
    parts = [
        f"Recruiter Score: {score}/100 ({status.value})",
        f"Findings: {len(findings)} ({critical} critical, {high} high)",
    ]
    worst = sorted(subscores.values(), key=lambda s: s.score)[:3]
    if worst and worst[0].score < PASS_THRESHOLD:
        names = ", ".join(f"{s.dimension} ({s.score})" for s in worst if s.score < PASS_THRESHOLD)
        parts.append(f"Needs attention: {names}")
    return ". ".join(parts)
