"""ATS scoring methodology.

Computes per-dimension subscores and the overall ATS score from
findings produced by the rule engine.

Scoring rule:
- Each dimension starts at 100.
- Findings deduct points by severity:
    Critical: -25, High: -15, Medium: -8, Low: -3
- Floor at 0.
- Overall score = weighted sum of dimension scores.

Pass/fail thresholds:
- >= 80: PASS
- 60-79: WARNING
- < 60: FAIL
"""

from __future__ import annotations

from identifiedpen.schemas import AuditFinding, FindingTier

from .models import ATSStatus, ATSSubScore

# ---------------------------------------------------------------------------
# Dimension Weights (must sum to 1.0)
# ---------------------------------------------------------------------------

DIMENSION_WEIGHTS: dict[str, float] = {
    "ats_readability": 0.20,
    "section_completeness": 0.15,
    "contact_quality": 0.10,
    "experience_quality": 0.10,
    "skills_quality": 0.10,
    "keyword_coverage": 0.15,
    "formatting_risks": 0.10,
    "education_quality": 0.05,
    "parseability": 0.05,
}

# ---------------------------------------------------------------------------
# Severity Penalties
# ---------------------------------------------------------------------------

SEVERITY_PENALTIES: dict[FindingTier, int] = {
    FindingTier.CRITICAL: 25,
    FindingTier.HIGH: 15,
    FindingTier.MEDIUM: 8,
    FindingTier.LOW: 3,
}

# ---------------------------------------------------------------------------
# Thresholds
# ---------------------------------------------------------------------------

PASS_THRESHOLD = 80
WARNING_THRESHOLD = 60


def compute_subscore(
    dimension: str,
    findings: list[AuditFinding],
) -> ATSSubScore:
    """Compute the subscore for a single dimension.

    Starts at 100, deducts penalties per finding, floors at 0.
    """
    weight = DIMENSION_WEIGHTS.get(dimension, 0.0)
    score = 100

    findings_count = len(findings)
    critical_count = 0

    for finding in findings:
        penalty = SEVERITY_PENALTIES.get(finding.tier, 0)
        score -= penalty
        if finding.tier == FindingTier.CRITICAL:
            critical_count += 1

    score = max(0, score)

    if score >= PASS_THRESHOLD:
        status = ATSStatus.PASS
    elif score >= WARNING_THRESHOLD:
        status = ATSStatus.WARNING
    else:
        status = ATSStatus.FAIL

    return ATSSubScore(
        dimension=dimension,
        score=score,
        weight=weight,
        status=status,
        findings_count=findings_count,
        critical_count=critical_count,
    )


def compute_overall_score(subscores: dict[str, ATSSubScore]) -> int:
    """Compute the overall ATS score as a weighted sum of subscores.

    overall = sum(subscore.score * subscore.weight) for all dimensions
    """
    total = 0.0
    for dimension, subscore in subscores.items():
        total += subscore.score * subscore.weight
    return round(total)


def compute_confidence(
    findings: list[AuditFinding],
    structural_status_ok: bool,
) -> float:
    """Compute confidence in the audit result.

    Base confidence:
    - Structural status OK: 0.9
    - Structural status DEGRADED: 0.5
    - Structural status FAILED: 0.1

    Adjusted by: more findings = slightly higher confidence (we found issues).
    Capped at 0.95.
    """
    if structural_status_ok:
        base = 0.9
    elif structural_status_ok is False:
        base = 0.1
    else:
        base = 0.5

    # Slight boost for finding more issues (we're more confident in a thorough audit)
    finding_boost = min(0.05, len(findings) * 0.005)

    return min(0.95, base + finding_boost)


def get_overall_status(score: int) -> ATSStatus:
    """Determine overall pass/warning/fail status from score."""
    if score >= PASS_THRESHOLD:
        return ATSStatus.PASS
    elif score >= WARNING_THRESHOLD:
        return ATSStatus.WARNING
    else:
        return ATSStatus.FAIL


def generate_summary(
    overall_score: int,
    status: ATSStatus,
    subscores: dict[str, ATSSubScore],
    findings: list[AuditFinding],
) -> str:
    """Generate a human-readable audit summary."""
    critical_count = sum(1 for f in findings if f.tier == FindingTier.CRITICAL)
    high_count = sum(1 for f in findings if f.tier == FindingTier.HIGH)

    parts = [
        f"ATS Score: {overall_score}/100 ({status.value})",
        f"Findings: {len(findings)} total ({critical_count} critical, {high_count} high)",
    ]

    # Highlight worst dimensions
    worst = sorted(subscores.values(), key=lambda s: s.score)[:3]
    if worst and worst[0].score < PASS_THRESHOLD:
        dim_names = ", ".join(f"{s.dimension} ({s.score})" for s in worst if s.score < PASS_THRESHOLD)
        parts.append(f"Areas needing attention: {dim_names}")

    return ". ".join(parts)
