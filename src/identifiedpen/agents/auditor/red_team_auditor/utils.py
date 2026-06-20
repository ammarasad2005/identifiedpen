"""Utility functions for the Red Team Auditor.

These functions help with cross-auditor analysis: finding comparison,
evidence verification, similarity detection, etc.
"""

from __future__ import annotations

import re
from typing import Optional

from identifiedpen.schemas import AuditFinding, ResumeObject


def get_auditor_name(finding: AuditFinding) -> str:
    """Extract the auditor name from a finding's source_agent field."""
    return finding.source_agent.replace(" Auditor Agent", "").replace(" Agent", "")


def findings_same_category(a: AuditFinding, b: AuditFinding) -> bool:
    """Check if two findings have the same category."""
    return a.category == b.category


def findings_same_location(a: AuditFinding, b: AuditFinding) -> bool:
    """Check if two findings target the same resume location."""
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


def findings_similar_evidence(a: AuditFinding, b: AuditFinding, threshold: float = 0.5) -> bool:
    """Check if two findings have similar evidence text.

    Uses a simple word-overlap similarity metric.
    """
    words_a = set(a.evidence.lower().split())
    words_b = set(b.evidence.lower().split())
    if not words_a or not words_b:
        return False
    overlap = len(words_a & words_b)
    union = len(words_a | words_b)
    similarity = overlap / union if union > 0 else 0
    return similarity >= threshold


def evidence_in_resume(finding: AuditFinding, resume: ResumeObject) -> bool:
    """Check if a finding's evidence appears in the resume's raw text.

    This is the core hallucination detection check. If a finding claims
    evidence that doesn't exist in the resume, it may be hallucinated.
    """
    if not finding.evidence or not resume.raw_text:
        return True  # Can't verify; don't flag

    # Skip generic evidence (not a specific quote)
    generic_evidence = {
        "experience list is empty",
        "education list is empty",
        "skills is none",
        "section_map is empty",
        "phone = none",
        "linkedin_url = none",
        "location = none",
        "email = ",
    }
    evidence_lower = finding.evidence.lower().strip()
    if any(evidence_lower.startswith(g) for g in generic_evidence):
        return True  # These are structural observations, not quotes

    # Check if key phrases from evidence appear in resume
    # Extract significant words (length > 3, not common words)
    common_words = {
        "the", "this", "that", "with", "from", "have", "been",
        "were", "they", "their", "there", "what", "which", "does",
        "does", "will", "would", "could", "should", "some", "more",
        "than", "into", "also", "only", "very", "just", "like",
    }
    evidence_words = [
        w for w in re.findall(r"\b\w{4,}\b", finding.evidence.lower())
        if w not in common_words
    ]

    if not evidence_words:
        return True

    resume_lower = resume.raw_text.lower()
    matches = sum(1 for w in evidence_words if w in resume_lower)
    match_ratio = matches / len(evidence_words) if evidence_words else 0

    # If less than 30% of evidence words appear in the resume, it may be hallucinated
    return match_ratio >= 0.3


def get_confidence_tier(confidence: float) -> str:
    """Categorize a confidence score into a tier."""
    if confidence >= 0.8:
        return "high"
    elif confidence >= 0.5:
        return "medium"
    else:
        return "low"


def severity_mismatch(a: AuditFinding, b: AuditFinding) -> bool:
    """Check if two findings about the same issue have mismatched severities."""
    tier_order = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}
    tier_a = tier_order.get(a.tier.value, 0)
    tier_b = tier_order.get(b.tier.value, 0)
    return abs(tier_a - tier_b) >= 2  # 2+ tier difference is a mismatch


def recommendation_conflict(a: AuditFinding, b: AuditFinding) -> bool:
    """Check if two findings' recommendations conflict.

    Uses keyword analysis to detect opposing recommendations.
    """
    conflict_pairs = [
        ("add", "remove"),
        ("add", "delete"),
        ("include", "remove"),
        ("increase", "reduce"),
        ("expand", "condense"),
        ("expand", "cut"),
        ("add more", "reduce"),
    ]

    rec_a = a.recommendation.lower()
    rec_b = b.recommendation.lower()

    for word_a, word_b in conflict_pairs:
        if word_a in rec_a and word_b in rec_b:
            return True
        if word_b in rec_a and word_a in rec_b:
            return True

    return False


def has_traceability(finding: AuditFinding) -> bool:
    """Check if a finding has proper traceability metadata."""
    t = finding.traceability
    if not t.agent_version or not t.produced_at:
        return False
    return True


def confidence_calibrated(finding: AuditFinding) -> bool:
    """Check if a finding's confidence is calibrated to its tier.

    Critical findings should have high confidence. Low findings
    can have lower confidence. If a Critical finding has low
    confidence, it's poorly calibrated.
    """
    tier = finding.tier.value
    conf = finding.confidence

    if tier == "Critical" and conf < 0.7:
        return False
    if tier == "High" and conf < 0.5:
        return False
    return True
