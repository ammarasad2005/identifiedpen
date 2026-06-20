"""Utility functions for the Audit Synthesizer."""

from __future__ import annotations

from identifiedpen.schemas import AuditFinding


def get_auditor_name(finding: AuditFinding) -> str:
    """Extract auditor name from source_agent."""
    return finding.source_agent.replace(" Auditor Agent", "").replace(" Agent", "")


def findings_same_category(a: AuditFinding, b: AuditFinding) -> bool:
    return a.category == b.category


def findings_same_location(a: AuditFinding, b: AuditFinding) -> bool:
    loc_a = a.resume_location
    loc_b = b.resume_location
    if loc_a.section != loc_b.section:
        return False
    if loc_a.role_index is not None and loc_b.role_index is not None:
        if loc_a.role_index != loc_b.role_index:
            return False
    if loc_a.bullet_index is not None and loc_b.bullet_index is not None:
        if loc_a.bullet_index != loc_b.bullet_index:
            return False
    return True


def evidence_similarity(a: AuditFinding, b: AuditFinding) -> float:
    """Word-overlap similarity between two findings' evidence."""
    words_a = set(a.evidence.lower().split())
    words_b = set(b.evidence.lower().split())
    if not words_a or not words_b:
        return 0.0
    return len(words_a & words_b) / len(words_a | words_b)


def are_same_issue(a: AuditFinding, b: AuditFinding, threshold: float = 0.3) -> bool:
    """Determine if two findings address the same issue."""
    if not findings_same_category(a, b):
        return False
    if findings_same_location(a, b):
        return True
    if evidence_similarity(a, b) >= threshold:
        return True
    return False


TIER_ORDER = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}


def tier_value(tier: str) -> int:
    return TIER_ORDER.get(tier, 0)


def severity_mismatch(a: AuditFinding, b: AuditFinding) -> bool:
    """Check if two findings have a 2+ tier difference."""
    return abs(tier_value(a.tier.value) - tier_value(b.tier.value)) >= 2


CONFLICT_PAIRS = [
    ("add", "remove"), ("add", "delete"), ("include", "remove"),
    ("increase", "reduce"), ("expand", "condense"), ("expand", "cut"),
    ("add more", "reduce"),
]


def recommendation_conflict(a: AuditFinding, b: AuditFinding) -> bool:
    """Check if two findings' recommendations conflict."""
    rec_a = a.recommendation.lower()
    rec_b = b.recommendation.lower()
    for word_a, word_b in CONFLICT_PAIRS:
        if (word_a in rec_a and word_b in rec_b) or (word_b in rec_a and word_a in rec_b):
            return True
    return False
