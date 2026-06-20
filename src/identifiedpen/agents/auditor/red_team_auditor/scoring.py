"""Red Team scoring methodology.

Computes 8 dimension subscores and the overall audit quality score.
Higher overall score = more reliable audit.

Scoring rule:
- Each dimension starts at 100 (perfect audit quality).
- Red Team findings deduct points:
    Critical: -25, High: -15, Medium: -8, Low: -3
- Floor at 0.
- Overall = weighted sum of dimensions.

Thresholds: >= 75 PASS (audit reliable), 50-74 WARNING, < 50 FAIL
"""

from __future__ import annotations

from identifiedpen.schemas import AuditFinding, FindingTier

from .models import RedTeamStatus, RedTeamSubScore

DIMENSION_WEIGHTS: dict[str, float] = {
    "evidence_quality": 0.15,
    "finding_reliability": 0.15,
    "recommendation_consistency": 0.15,
    "cross_auditor_agreement": 0.15,
    "contradiction_rate": 0.15,
    "hallucination_risk": 0.10,
    "confidence_calibration": 0.10,
    "audit_integrity": 0.05,
}

SEVERITY_PENALTIES: dict[FindingTier, int] = {
    FindingTier.CRITICAL: 25,
    FindingTier.HIGH: 15,
    FindingTier.MEDIUM: 8,
    FindingTier.LOW: 3,
}

PASS_THRESHOLD = 75
WARNING_THRESHOLD = 50


def compute_subscore(dimension: str, findings: list[AuditFinding]) -> RedTeamSubScore:
    """Compute subscore for a dimension. Higher = better audit quality."""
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
        status = RedTeamStatus.PASS
    elif score >= WARNING_THRESHOLD:
        status = RedTeamStatus.WARNING
    else:
        status = RedTeamStatus.FAIL

    return RedTeamSubScore(
        dimension=dimension,
        score=score,
        weight=weight,
        status=status,
        findings_count=len(findings),
        critical_count=critical_count,
    )


def compute_overall_score(subscores: dict[str, RedTeamSubScore]) -> int:
    """Weighted sum of subscores."""
    return round(sum(s.score * s.weight for s in subscores.values()))


def compute_confidence(
    total_findings_checked: int,
    red_team_findings: list[AuditFinding],
) -> float:
    """Compute confidence in the Red Team assessment.

    Higher confidence when we checked more findings and found fewer issues.
    """
    if total_findings_checked == 0:
        return 0.3  # Nothing to validate; low confidence

    issue_rate = len(red_team_findings) / total_findings_checked if total_findings_checked > 0 else 0
    # More findings checked = higher base confidence
    # More issues found = lower confidence in the audit
    base = min(0.9, 0.5 + total_findings_checked * 0.01)
    penalty = min(0.4, issue_rate * 0.5)

    return max(0.2, base - penalty)


def get_overall_status(score: int) -> RedTeamStatus:
    if score >= PASS_THRESHOLD:
        return RedTeamStatus.PASS
    elif score >= WARNING_THRESHOLD:
        return RedTeamStatus.WARNING
    else:
        return RedTeamStatus.FAIL


def generate_summary(
    score: int,
    status: RedTeamStatus,
    subscores: dict[str, RedTeamSubScore],
    total_auditor_findings: int,
    total_red_team_findings: int,
    duplicate_count: int,
    contradiction_count: int,
) -> str:
    """Generate a human-readable summary of the Red Team audit."""
    critical = sum(
        1 for s in subscores.values() for f in range(s.critical_count)
    )

    parts = [
        f"Audit Quality Score: {score}/100 ({status.value})",
        f"Auditor findings checked: {total_auditor_findings}",
        f"Red Team findings: {total_red_team_findings}",
        f"Duplicates: {duplicate_count}, Contradictions: {contradiction_count}",
    ]

    worst = sorted(subscores.values(), key=lambda s: s.score)[:3]
    if worst and worst[0].score < PASS_THRESHOLD:
        names = ", ".join(
            f"{s.dimension} ({s.score})" for s in worst if s.score < PASS_THRESHOLD
        )
        parts.append(f"Audit quality concerns: {names}")

    return ". ".join(parts)
