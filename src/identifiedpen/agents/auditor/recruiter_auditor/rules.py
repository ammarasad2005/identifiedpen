"""Recruiter audit rules for evaluating resume from a recruiter's perspective.

Each rule evaluates a specific aspect of recruiter-friendliness:
- Are bullets achievement-oriented vs. duty-oriented?
- Are outcomes quantified with metrics and baselines?
- Does the career tell a coherent story?
- Does the candidate show growth and differentiation?
- Are there hiring risk signals?

Each rule function: (ResumeObject) -> Optional[AuditFinding]
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

from identifiedpen.schemas import (
    AuditFinding,
    Bullet,
    FindingCategory,
    FindingTier,
    FindingValidationStatus,
    ResumeLocation,
    ResumeObject,
    Role,
    Traceability,
)

# ---------------------------------------------------------------------------
# Rule Infrastructure
# ---------------------------------------------------------------------------

@dataclass
class Rule:
    rule_id: str
    name: str
    dimension: str
    severity: FindingTier
    category: FindingCategory
    weight: float
    description: str
    check: Callable[[ResumeObject], Optional[AuditFinding]]


def _make_finding(
    rule: Rule,
    resume: ResumeObject,
    evidence: str,
    explanation: str,
    recommendation: str,
    section: str = "full_resume",
    role_index: int | None = None,
    bullet_index: int | None = None,
    confidence: float = 0.85,
) -> AuditFinding:
    return AuditFinding(
        schema_version="1.0",
        finding_id=f"{rule.rule_id}_{resume.resume_id[:8]}",
        source_agent="Recruiter Auditor Agent",
        source_agent_id="V8-REC",
        run_id="run_rec",
        category=rule.category,
        severity=3,
        tier=rule.severity,
        evidence=evidence[:500],
        explanation=explanation,
        recommendation=recommendation,
        resume_location=ResumeLocation(section=section, role_index=role_index, bullet_index=bullet_index),
        confidence=confidence,
        traceability=Traceability(agent_version="recruiter_auditor_v1.0", produced_at="2026-06-20T14:30:25Z"),
        validation_status=FindingValidationStatus.VALIDATED,
    )


# ---------------------------------------------------------------------------
# Vocabularies
# ---------------------------------------------------------------------------

WEAK_VERBS = {
    "responsible", "worked", "helped", "involved", "participated",
    "assisted", "supported", "contributed", "attended", "familiar",
    "maintained", "managed", "oversaw", "handled", "processed",
    "responsible", "duties", "tasked", "assigned",
}

ACHIEVEMENT_VERBS = {
    "shipped", "led", "drove", "built", "designed", "architected",
    "migrated", "reduced", "increased", "launched", "owned", "rebuilt",
    "spearheaded", "pioneered", "established", "created", "developed",
    "implemented", "delivered", "scaled", "optimized", "automated",
    "cut", "boosted", "accelerated", "streamlined", "transformed",
}

VAGUE_QUANTIFIERS = {
    "significantly", "substantially", "greatly", "considerably",
    "markedly", "notably", "dramatically", "extensively", "various",
    "multiple", "numerous", "several", "some", "many",
}

GENERIC_PHRASES = {
    "team player", "hard worker", "results-oriented", "self-starter",
    "detail-oriented", "fast-paced", "dynamic environment", "go-getter",
    "think outside the box", "passionate about", "team-oriented",
    "cross-functional teams", "stakeholder management",
}

METRIC_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*"
    r"(?:%|percent|ms|milliseconds?|seconds?|minutes?|hours?|"
    r"x|k|m|b|million|billion|"
    r"users?|requests?|qps|rps|tps|"
    r"reduction|improvement|increase|decrease|"
    r"engineers?|developers?|people|team|"
    r"\$|revenue|cost|savings|arr|mrr)",
    re.IGNORECASE,
)

BASELINE_PATTERN = re.compile(
    r"(?:from|was|were)\s+(\d+).*?(?:to|by)\s+(\d+)",
    re.IGNORECASE,
)

JARGON_PATTERNS = [
    re.compile(r"\b(?:synergy|leverage|paradigm|bandwidth|circle back|"
               r"deep dive|action item|low-hanging fruit|move the needle|"
               r"value add|core competency|best of breed|rightsized|"
               r"operationalize|institutionalize)\b", re.IGNORECASE),
]

SENIOR_KEYWORDS = {"senior", "staff", "principal", "lead", "architect", "director", "vp", "head"}
JUNIOR_KEYWORDS = {"junior", "intern", "entry", "associate", "graduate", "trainee"}

LEADERSHIP_SIGNALS = {
    "led", "mentored", "hired", "managed", "drove", "spearheaded",
    "coached", "guided", "trained", "supervised", "built team",
    "grew team", "organized",
}

IMPACT_SIGNALS = {
    "revenue", "cost", "savings", "efficiency", "productivity",
    "retention", "conversion", "engagement", "satisfaction",
    "uptime", "latency", "throughput", "capacity",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_all_bullets(resume: ResumeObject) -> list[tuple[int, int, Bullet]]:
    """Get all bullets as (role_index, bullet_index, Bullet)."""
    result = []
    for role in resume.experience:
        for bullet in role.bullets:
            result.append((role.role_index, bullet.bullet_index, bullet))
    return result


def _get_first_word(text: str) -> str:
    """Get the first word of text, lowercased and stripped of punctuation."""
    if not text:
        return ""
    return text.split()[0].lower().rstrip(",.;:") if text.split() else ""


def _is_senior(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in SENIOR_KEYWORDS)


def _is_junior(title: str) -> bool:
    t = title.lower()
    return any(kw in t for kw in JUNIOR_KEYWORDS)


def _has_metric(text: str) -> bool:
    return bool(METRIC_PATTERN.search(text))


def _has_baseline(text: str) -> bool:
    return bool(BASELINE_PATTERN.search(text))


# ---------------------------------------------------------------------------
# Recruiter Readability Rules (dimension: "recruiter_readability", weight: 15%)
# ---------------------------------------------------------------------------

def check_summary_present(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Resume should have a summary or objective line."""
    if not resume.summary or len(resume.summary.strip()) < 20:
        return _make_finding(
            rule=Rule("rec_001", "Missing Summary", "recruiter_readability",
                       FindingTier.MEDIUM, FindingCategory.STRUCTURE, 0.5,
                       "Resume lacks a summary or objective line."),
            resume=resume,
            evidence="summary is missing or too short (< 20 chars)",
            explanation="Recruiters spend ~6 seconds on the initial scan. A summary line "
                        "anchors their understanding of who the candidate is and what value "
                        "they bring. Without it, the recruiter has to infer from bullets.",
            recommendation="Add a 1-2 line summary at the top: 'Backend engineer with 6 "
                           "years of experience scaling Go services for fintech.'",
            section="Summary",
        )
    return None


def check_summary_is_specific(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Summary should be specific, not generic."""
    if not resume.summary:
        return None
    summary_lower = resume.summary.lower()
    generic_found = [p for p in GENERIC_PHRASES if p in summary_lower]
    if generic_found:
        return _make_finding(
            rule=Rule("rec_002", "Generic Summary", "recruiter_readability",
                       FindingTier.MEDIUM, FindingCategory.STRUCTURE, 0.4,
                       "Summary contains generic phrases instead of specific value."),
            resume=resume,
            evidence=f"Generic phrases found: {', '.join(generic_found[:3])}",
            explanation="Generic phrases like 'team player' or 'results-oriented' add no "
                        "information. Recruiters skip over them. A strong summary is specific: "
                        "years of experience, primary stack, domain expertise.",
            recommendation="Replace generic phrases with specifics: '6 years building Go "
                           "microservices for payment systems at scale.'",
            section="Summary",
        )
    return None


def check_resume_too_long(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Resume should be concise (rough page estimate from text length)."""
    if not resume.raw_text:
        return None
    estimated_pages = len(resume.raw_text) / 3000
    if estimated_pages > 2.5:
        return _make_finding(
            rule=Rule("rec_003", "Resume Too Long", "recruiter_readability",
                       FindingTier.MEDIUM, FindingCategory.STRUCTURE, 0.4,
                       "Resume exceeds 2 pages (estimated)."),
            resume=resume,
            evidence=f"~{estimated_pages:.1f} pages (from {len(resume.raw_text)} chars)",
            explanation="Recruiters rarely read past page 2. Long resumes signal an "
                        "inability to prioritize. The 6-second scan becomes a 2-second "
                        "glance when there's too much text.",
            recommendation="Condense to 1-2 pages. Cut roles older than 10 years. "
                           "Reduce bullets per role to 3-5.",
        )
    return None


# ---------------------------------------------------------------------------
# Achievement Quality Rules (dimension: "achievement_quality", weight: 20%)
# ---------------------------------------------------------------------------

def check_duty_language_bullets(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag bullets that use duty-language (weak verbs)."""
    weak_bullets = []
    for ri, bi, bullet in _get_all_bullets(resume):
        first_word = _get_first_word(bullet.text)
        if first_word in WEAK_VERBS:
            weak_bullets.append((ri, bi, bullet.text[:80]))

    if weak_bullets:
        sample = "; ".join(b[2] for b in weak_bullets[:3])
        return _make_finding(
            rule=Rule("rec_010", "Duty Language Bullets", "achievement_quality",
                       FindingTier.HIGH, FindingCategory.BULLET, 0.8,
                       "Some bullets use duty-language (weak verbs) instead of achievement-language."),
            resume=resume,
            evidence=f"{len(weak_bullets)} bullet(s) with weak verbs: {sample}",
            explanation="Bullets starting with 'Responsible for', 'Worked on', or 'Helped with' "
                        "describe responsibilities, not achievements. They are interchangeable "
                        "across candidates and give recruiters no reason to advance this resume.",
            recommendation="Rewrite using strong verbs: 'Shipped', 'Led', 'Reduced', 'Built'. "
                           "Pattern: verb + what + scope + outcome.",
            section="Experience",
            role_index=weak_bullets[0][0],
            bullet_index=weak_bullets[0][1],
        )
    return None


def check_weak_action_verbs(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag bullets that don't start with a strong action verb."""
    no_verb_bullets = []
    for ri, bi, bullet in _get_all_bullets(resume):
        first_word = _get_first_word(bullet.text)
        if first_word not in ACHIEVEMENT_VERBS and first_word not in WEAK_VERBS and len(first_word) > 0:
            # Not a recognized verb at all — could be a noun or adjective start
            if not first_word.endswith("ing"):  # Allow gerunds
                no_verb_bullets.append((ri, bi, bullet.text[:80]))

    if len(no_verb_bullets) > 2:
        sample = "; ".join(b[2] for b in no_verb_bullets[:3])
        return _make_finding(
            rule=Rule("rec_011", "Weak Action Verbs", "achievement_quality",
                       FindingTier.MEDIUM, FindingCategory.BULLET, 0.5,
                       "Some bullets don't start with a strong action verb."),
            resume=resume,
            evidence=f"{len(no_verb_bullets)} bullet(s) without strong verbs: {sample}",
            explanation="Bullets should start with a strong action verb (shipped, led, reduced) "
                        "to communicate ownership and impact. Bullets starting with nouns or "
                        "weak words are less compelling.",
            recommendation="Start each bullet with a strong action verb from: shipped, led, "
                           "built, designed, migrated, reduced, launched, owned.",
            section="Experience",
        )
    return None


def check_achievements_vs_responsibilities(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag resumes where ALL bullets are responsibility-oriented."""
    if not resume.experience:
        return None

    total_bullets = 0
    achievement_bullets = 0
    for role in resume.experience:
        for bullet in role.bullets:
            total_bullets += 1
            first_word = _get_first_word(bullet.text)
            if first_word in ACHIEVEMENT_VERBS:
                achievement_bullets += 1

    if total_bullets > 0 and achievement_bullets / total_bullets < 0.3:
        return _make_finding(
            rule=Rule("rec_012", "Responsibility-Heavy Resume", "achievement_quality",
                       FindingTier.HIGH, FindingCategory.BULLET, 0.7,
                       "Fewer than 30% of bullets are achievement-oriented."),
            resume=resume,
            evidence=f"{achievement_bullets}/{total_bullets} bullets use achievement verbs ({achievement_bullets/total_bullets:.0%})",
            explanation="A resume where fewer than 30% of bullets are achievement-oriented "
                        "reads like a job description, not a record of impact. Recruiters "
                        "advance candidates who show what they achieved, not just what they were "
                        "responsible for.",
            recommendation="Rewrite duty-language bullets into achievement-language. For each "
                           "responsibility, ask: 'What was the outcome?' and lead with that.",
            section="Experience",
        )
    return None


# ---------------------------------------------------------------------------
# Impact & Quantification Rules (dimension: "impact_quantification", weight: 20%)
# ---------------------------------------------------------------------------

def check_missing_quantified_impact(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag roles where no bullets contain quantified metrics."""
    if not resume.experience:
        return None

    roles_without_metrics = 0
    for role in resume.experience:
        has_metric = any(_has_metric(b.text) for b in role.bullets)
        if not has_metric and role.bullets:
            roles_without_metrics += 1

    if roles_without_metrics > 0:
        return _make_finding(
            rule=Rule("rec_020", "Missing Quantified Impact", "impact_quantification",
                       FindingTier.HIGH, FindingCategory.METRIC, 0.8,
                       "Some roles have no quantified outcomes in bullets."),
            resume=resume,
            evidence=f"{roles_without_metrics}/{len(resume.experience)} role(s) with no metrics",
            explanation="Bullets without metrics are less compelling. Recruiters and hiring "
                        "managers cannot calibrate the scope of work without numbers. "
                        "'Reduced latency by 40%' is far stronger than 'reduced latency.'",
            recommendation="Add metrics to every role: QPS, users, revenue, team size, "
                           "latency, deploy frequency, error rate.",
            section="Experience",
        )
    return None


def check_vague_quantifiers(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag vague quantifiers instead of specific numbers."""
    vague_bullets = []
    for ri, bi, bullet in _get_all_bullets(resume):
        words = set(bullet.text.lower().split())
        if words & VAGUE_QUANTIFIERS:
            vague_bullets.append((ri, bi, bullet.text[:80]))

    if vague_bullets:
        sample = "; ".join(b[2] for b in vague_bullets[:3])
        return _make_finding(
            rule=Rule("rec_021", "Vague Quantifiers", "impact_quantification",
                       FindingTier.MEDIUM, FindingCategory.METRIC, 0.5,
                       "Some bullets use vague quantifiers instead of specific numbers."),
            resume=resume,
            evidence=f"{len(vague_bullets)} bullet(s) with vague quantifiers: {sample}",
            explanation="Vague quantifiers like 'significantly' or 'numerous' are less "
                        "convincing than specific numbers. They suggest the candidate either "
                        "doesn't know the actual number or the number isn't impressive.",
            recommendation="Replace vague quantifiers with specific numbers: 'reduced by 40%' "
                           "instead of 'significantly reduced'.",
            section="Experience",
        )
    return None


def check_metrics_without_baselines(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag metrics that lack baselines (e.g., '50% reduction' without 'from X')."""
    baselineless = []
    for ri, bi, bullet in _get_all_bullets(resume):
        if _has_metric(bullet.text) and not _has_baseline(bullet.text):
            # Check if the metric is a percentage without a baseline
            if re.search(r"\d+%", bullet.text) and not re.search(r"(?:from|was)\s+\d+", bullet.text, re.IGNORECASE):
                baselineless.append((ri, bi, bullet.text[:80]))

    if len(baselineless) > 2:
        sample = "; ".join(b[2] for b in baselineless[:3])
        return _make_finding(
            rule=Rule("rec_022", "Metrics Without Baselines", "impact_quantification",
                       FindingTier.MEDIUM, FindingCategory.METRIC, 0.4,
                       "Some percentage metrics lack baselines."),
            resume=resume,
            evidence=f"{len(baselineless)} bullet(s) with metrics but no baselines: {sample}",
            explanation="Metrics like '50% reduction' are less credible without a baseline. "
                        "'Reduced latency from 200ms to 100ms (50% reduction)' is stronger "
                        "and more verifiable than 'reduced latency by 50%.'",
            recommendation="Add baselines to percentage metrics: 'from X to Y' or 'from X, "
                           "a Z% reduction'.",
            section="Experience",
        )
    return None


# ---------------------------------------------------------------------------
# Career Narrative Rules (dimension: "career_narrative", weight: 15%)
# ---------------------------------------------------------------------------

def check_career_coherence(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Career should tell a coherent story (not random walk)."""
    if len(resume.experience) < 3:
        return None

    # Check if companies/industries are wildly different
    companies = [role.company.lower() for role in resume.experience]
    titles = [role.title.lower() for role in resume.experience]

    # Heuristic: if titles are completely unrelated, flag
    # (e.g., "Software Engineer" -> "Marketing Manager" -> "Chef")
    # This is hard to detect without an ontology; use a simple heuristic:
    # if none of the title words overlap across roles
    title_words = [set(t.split()) for t in titles]
    all_overlap = all(
        title_words[i] & title_words[i + 1]
        for i in range(len(title_words) - 1)
    )
    if not all_overlap and len(titles) >= 3:
        return _make_finding(
            rule=Rule("rec_030", "Incoherent Career Narrative", "career_narrative",
                       FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.5,
                       "Career titles don't share common words — possible random walk."),
            resume=resume,
            evidence=f"Titles: {', '.join(titles[:4])}",
            explanation="When titles across roles share no common words, the career path "
                        "may appear incoherent to a recruiter. A coherent narrative shows "
                        "building expertise over time, even across companies.",
            recommendation="If the career path is intentional (e.g., a pivot), use the summary "
                           "to explain the narrative. Frame transferable skills explicitly.",
            section="Experience",
        )
    return None


def check_summary_aligns_with_experience(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Summary should align with the most recent experience."""
    if not resume.summary or not resume.experience:
        return None

    summary_lower = resume.summary.lower()
    recent_role = resume.experience[0]
    title_lower = recent_role.title.lower()

    # Check if any word from the title appears in the summary
    title_words = set(title_lower.split()) - {"engineer", "developer", "manager", "the", "a", "an"}
    overlap = any(word in summary_lower for word in title_words)

    if not overlap and title_words:
        return _make_finding(
            rule=Rule("rec_031", "Summary Misaligned", "career_narrative",
                       FindingTier.LOW, FindingCategory.SIGNAL, 0.3,
                       "Summary doesn't reference the most recent role."),
            resume=resume,
            evidence=f"Summary: '{resume.summary[:60]}...' | Recent title: '{recent_role.title}'",
            explanation="The summary should align with the most recent role. A mismatch "
                        "confuses recruiters about what the candidate actually does.",
            recommendation=f"Update the summary to reflect your current role as "
                           f"'{recent_role.title}' and your work at {recent_role.company}.",
            section="Summary",
        )
    return None


# ---------------------------------------------------------------------------
# Progression Rules (dimension: "progression", weight: 10%)
# ---------------------------------------------------------------------------

def check_career_progression(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Career should show progression (titles should grow)."""
    if len(resume.experience) < 3:
        return None

    titles = [role.title for role in resume.experience]
    # Check if all titles are identical
    if len(set(titles)) == 1:
        return _make_finding(
            rule=Rule("rec_040", "No Career Progression", "progression",
                       FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.5,
                       "All roles have the same title — no visible progression."),
            resume=resume,
            evidence=f"All {len(titles)} roles titled: '{titles[0]}'",
            explanation="Having the same title across 3+ roles suggests lateral moves "
                        "without growth. Recruiters look for progression in scope, title, "
                        "or responsibility.",
            recommendation="If titles were genuinely the same, emphasize how scope increased "
                           "(team size, system complexity, business impact) in the bullets.",
            section="Experience",
        )
    return None


def check_title_regression(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag if most recent title is junior to previous titles."""
    if len(resume.experience) < 2:
        return None

    # Simple heuristic: if the most recent title is junior and the previous was senior
    recent = resume.experience[0]
    previous = resume.experience[1]

    if _is_senior(previous.title) and _is_junior(recent.title):
        return _make_finding(
            rule=Rule("rec_041", "Title Regression", "progression",
                       FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
                       "Most recent title is junior to previous role."),
            resume=resume,
            evidence=f"Previous: '{previous.title}' → Recent: '{recent.title}'",
            explanation="A title regression (senior → junior) may concern recruiters. "
                        "It can indicate a career change, company downsize, or performance "
                        "issue. If intentional, it should be framed positively.",
            recommendation="If the regression was intentional (e.g., career pivot, startup "
                           "transition), add context in the summary or a brief note.",
            section="Experience",
        )
    return None


# ---------------------------------------------------------------------------
# Differentiation Rules (dimension: "differentiation", weight: 10%)
# ---------------------------------------------------------------------------

def check_generic_achievements(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag bullets that use generic phrases."""
    generic_bullets = []
    for ri, bi, bullet in _get_all_bullets(resume):
        text_lower = bullet.text.lower()
        found = [p for p in GENERIC_PHRASES if p in text_lower]
        if found:
            generic_bullets.append((ri, bi, found[0], bullet.text[:60]))

    if generic_bullets:
        sample = "; ".join(f"'{b[3]}' ({b[2]})" for b in generic_bullets[:3])
        return _make_finding(
            rule=Rule("rec_050", "Generic Achievements", "differentiation",
                       FindingTier.MEDIUM, FindingCategory.BULLET, 0.4,
                       "Some bullets use generic phrases that don't differentiate."),
            resume=resume,
            evidence=f"{len(generic_bullets)} bullet(s) with generic phrases: {sample}",
            explanation="Generic phrases like 'team player' or 'cross-functional teams' "
                        "don't differentiate the candidate. Every candidate claims these. "
                        "Specific achievements differentiate.",
            recommendation="Replace generic phrases with specific accomplishments: "
                           "'Led a cross-functional team of 8 to ship a $2M ARR feature.'",
            section="Experience",
        )
    return None


def check_excessive_jargon(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag excessive corporate jargon."""
    jargon_hits = []
    for ri, bi, bullet in _get_all_bullets(resume):
        for pattern in JARGON_PATTERNS:
            matches = pattern.findall(bullet.text)
            if matches:
                jargon_hits.append((ri, bi, matches[0]))

    if len(jargon_hits) > 2:
        sample = ", ".join(f"'{h[2]}'" for h in jargon_hits[:3])
        return _make_finding(
            rule=Rule("rec_051", "Excessive Jargon", "differentiation",
                       FindingTier.LOW, FindingCategory.BULLET, 0.3,
                       "Some bullets use corporate jargon that obscures meaning."),
            resume=resume,
            evidence=f"Jargon found: {sample}",
            explanation="Corporate jargon (synergy, leverage, paradigm) obscures meaning. "
                        "Recruiters and hiring managers prefer clear, direct language.",
            recommendation="Replace jargon with plain language: 'collaborated' instead of "
                           "'synergized', 'used' instead of 'leveraged'.",
            section="Experience",
        )
    return None


def check_unique_value_proposition(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Resume should show something unique (not just generic engineering work)."""
    all_bullets = _get_all_bullets(resume)
    if len(all_bullets) < 3:
        return None

    # Check if any bullet contains an impact signal (revenue, cost, users, etc.)
    has_impact = False
    for _, _, bullet in all_bullets:
        text_lower = bullet.text.lower()
        if any(signal in text_lower for signal in IMPACT_SIGNALS):
            has_impact = True
            break

    if not has_impact:
        return _make_finding(
            rule=Rule("rec_052", "No Unique Value Proposition", "differentiation",
                       FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
                       "No bullets mention business impact (revenue, cost, users, etc.)."),
            resume=resume,
            evidence="No impact signals found in any bullet",
            explanation="Without business impact signals (revenue, cost savings, user growth), "
                        "the resume reads as a list of tasks. Recruiters look for candidates "
                        "who understand how their work connects to business outcomes.",
            recommendation="Add bullets that connect technical work to business outcomes: "
                           "'Feature generated $2M ARR', 'reduced infrastructure cost by 30%'.",
            section="Experience",
        )
    return None


# ---------------------------------------------------------------------------
# Hiring Potential Rules (dimension: "hiring_potential", weight: 10%)
# ---------------------------------------------------------------------------

def check_job_hopping(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag multiple short tenures (< 1 year)."""
    if len(resume.experience) < 3:
        return None

    short_tenures = 0
    for role in resume.experience:
        end_match = re.search(r"(\d{4})", role.end_date)
        start_match = re.search(r"(\d{4})", role.start_date)
        if end_match and start_match:
            years = int(end_match.group(1)) - int(start_match.group(1))
            if years < 1 and role.end_date.lower() != "present":
                short_tenures += 1

    if short_tenures >= 3:
        return _make_finding(
            rule=Rule("rec_060", "Job Hopping Pattern", "hiring_potential",
                       FindingTier.HIGH, FindingCategory.SIGNAL, 0.6,
                       "Multiple roles with less than 1-year tenure."),
            resume=resume,
            evidence=f"{short_tenures} roles with < 1 year tenure",
            explanation="Multiple short tenures signal flight risk to recruiters. "
                        "Hiring managers invest in onboarding and want candidates who "
                        "stay long enough to deliver impact.",
            recommendation="If short tenures were contract roles or company acquisitions, "
                           "note that. Otherwise, be prepared to explain in interviews.",
            section="Experience",
        )
    return None


def check_missing_leadership_for_senior(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Senior roles should show leadership signals."""
    for role in resume.experience:
        if not _is_senior(role.title):
            continue

        bullet_text = " ".join(b.text.lower() for b in role.bullets)
        has_leadership = any(sig in bullet_text for sig in LEADERSHIP_SIGNALS)

        if not has_leadership and role.bullets:
            return _make_finding(
                rule=Rule("rec_061", "No Leadership Signals", "hiring_potential",
                           FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
                           "Senior role with no leadership signals."),
                resume=resume,
                evidence=f"Role: {role.title} at {role.company}",
                explanation=f"Senior titles ({role.title}) typically involve leadership. "
                            f"Recruiters expect to see mentoring, team-building, or "
                            f"initiative-driving in the bullets.",
                recommendation="Add a bullet showing leadership: 'Mentored 3 junior engineers', "
                               "'Led code reviews for a team of 8', 'Drove the adoption of...'.",
                section="Experience",
                role_index=role.role_index,
            )
    return None


def check_short_bullets(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag bullets that are too short to convey meaningful information."""
    short_bullets = []
    for ri, bi, bullet in _get_all_bullets(resume):
        word_count = len(bullet.text.split())
        if word_count < 5:
            short_bullets.append((ri, bi, bullet.text[:60]))

    if len(short_bullets) > 3:
        sample = "; ".join(f"'{b[2]}'" for b in short_bullets[:3])
        return _make_finding(
            rule=Rule("rec_062", "Bullets Too Short", "hiring_potential",
                       FindingTier.LOW, FindingCategory.BULLET, 0.3,
                       "Many bullets are very short (< 5 words)."),
            resume=resume,
            evidence=f"{len(short_bullets)} bullets with < 5 words: {sample}",
            explanation="Very short bullets don't give recruiters enough information to "
                        "assess the candidate's work. 'Fixed bugs' or 'Wrote code' are "
                        "too vague to be meaningful.",
            recommendation="Expand bullets: include what was built, what technology was "
                           "used, what scale, and what outcome was achieved.",
            section="Experience",
        )
    return None


def check_too_many_bullets_per_role(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag roles with too many bullets (> 8)."""
    for role in resume.experience:
        if len(role.bullets) > 8:
            return _make_finding(
                rule=Rule("rec_063", "Too Many Bullets", "hiring_potential",
                           FindingTier.LOW, FindingCategory.STRUCTURE, 0.3,
                           "Some roles have more than 8 bullets."),
                resume=resume,
                evidence=f"Role '{role.title}' at {role.company}: {len(role.bullets)} bullets",
                explanation="Roles with more than 8 bullets overwhelm recruiters. The 6-second "
                            "scan can't process that much information. Recruiters prefer 3-5 "
                            "strong bullets per role.",
                recommendation="Cut to 3-5 strongest bullets per role. Move the rest to a "
                               "'Selected Projects' section if they're worth keeping.",
                section="Experience",
                role_index=role.role_index,
            )
    return None


# ---------------------------------------------------------------------------
# Rule Registry
# ---------------------------------------------------------------------------

ALL_RULES: list[Rule] = [
    # Recruiter Readability
    Rule("rec_001", "Summary Present", "recruiter_readability",
         FindingTier.MEDIUM, FindingCategory.STRUCTURE, 0.5,
         "Resume should have a summary.", check_summary_present),
    Rule("rec_002", "Summary Specific", "recruiter_readability",
         FindingTier.MEDIUM, FindingCategory.STRUCTURE, 0.4,
         "Summary should be specific.", check_summary_is_specific),
    Rule("rec_003", "Resume Length", "recruiter_readability",
         FindingTier.MEDIUM, FindingCategory.STRUCTURE, 0.4,
         "Resume should be 1-2 pages.", check_resume_too_long),

    # Achievement Quality
    Rule("rec_010", "Duty Language", "achievement_quality",
         FindingTier.HIGH, FindingCategory.BULLET, 0.8,
         "Flag duty-language bullets.", check_duty_language_bullets),
    Rule("rec_011", "Weak Verbs", "achievement_quality",
         FindingTier.MEDIUM, FindingCategory.BULLET, 0.5,
         "Flag weak action verbs.", check_weak_action_verbs),
    Rule("rec_012", "Responsibility-Heavy", "achievement_quality",
         FindingTier.HIGH, FindingCategory.BULLET, 0.7,
         "Flag responsibility-heavy resumes.", check_achievements_vs_responsibilities),

    # Impact & Quantification
    Rule("rec_020", "Missing Metrics", "impact_quantification",
         FindingTier.HIGH, FindingCategory.METRIC, 0.8,
         "Roles should have quantified impact.", check_missing_quantified_impact),
    Rule("rec_021", "Vague Quantifiers", "impact_quantification",
         FindingTier.MEDIUM, FindingCategory.METRIC, 0.5,
         "Flag vague quantifiers.", check_vague_quantifiers),
    Rule("rec_022", "Metrics Without Baselines", "impact_quantification",
         FindingTier.MEDIUM, FindingCategory.METRIC, 0.4,
         "Flag metrics without baselines.", check_metrics_without_baselines),

    # Career Narrative
    Rule("rec_030", "Career Coherence", "career_narrative",
         FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.5,
         "Career should be coherent.", check_career_coherence),
    Rule("rec_031", "Summary Alignment", "career_narrative",
         FindingTier.LOW, FindingCategory.SIGNAL, 0.3,
         "Summary should align with experience.", check_summary_aligns_with_experience),

    # Progression
    Rule("rec_040", "Career Progression", "progression",
         FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.5,
         "Career should show progression.", check_career_progression),
    Rule("rec_041", "Title Regression", "progression",
         FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
         "Flag title regression.", check_title_regression),

    # Differentiation
    Rule("rec_050", "Generic Achievements", "differentiation",
         FindingTier.MEDIUM, FindingCategory.BULLET, 0.4,
         "Flag generic phrases.", check_generic_achievements),
    Rule("rec_051", "Excessive Jargon", "differentiation",
         FindingTier.LOW, FindingCategory.BULLET, 0.3,
         "Flag excessive jargon.", check_excessive_jargon),
    Rule("rec_052", "Unique Value Prop", "differentiation",
         FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
         "Resume should show unique value.", check_unique_value_proposition),

    # Hiring Potential
    Rule("rec_060", "Job Hopping", "hiring_potential",
         FindingTier.HIGH, FindingCategory.SIGNAL, 0.6,
         "Flag job hopping pattern.", check_job_hopping),
    Rule("rec_061", "Leadership Signals", "hiring_potential",
         FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
         "Senior roles need leadership.", check_missing_leadership_for_senior),
    Rule("rec_062", "Short Bullets", "hiring_potential",
         FindingTier.LOW, FindingCategory.BULLET, 0.3,
         "Flag very short bullets.", check_short_bullets),
    Rule("rec_063", "Too Many Bullets", "hiring_potential",
         FindingTier.LOW, FindingCategory.STRUCTURE, 0.3,
         "Flag roles with too many bullets.", check_too_many_bullets_per_role),
]
