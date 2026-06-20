"""ATS audit rules.

Each rule is a function: (ResumeObject) -> Optional[AuditFinding].
If the rule passes (no issue found), returns None.
If the rule fails (issue found), returns an AuditFinding.

Rules are registered in ALL_RULES with metadata via the Rule dataclass.
The rule engine iterates ALL_RULES and collects findings.

Dependencies: schemas (ResumeObject, AuditFinding, ...)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

from identifiedpen.schemas import (
    AuditFinding,
    FindingCategory,
    FindingTier,
    FindingValidationStatus,
    ResumeLocation,
    ResumeObject,
    StructuralStatus,
    Traceability,
)

# ---------------------------------------------------------------------------
# Rule Infrastructure
# ---------------------------------------------------------------------------

@dataclass
class Rule:
    """Metadata for an ATS rule."""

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
    confidence: float = 0.9,
) -> AuditFinding:
    """Helper to create an AuditFinding from a rule."""
    return AuditFinding(
        schema_version="1.0",
        finding_id=f"{rule.rule_id}_{resume.resume_id[:8]}",
        source_agent="ATS Auditor Agent",
        source_agent_id="V8-ATS",
        run_id="run_ats",
        category=rule.category,
        severity=3,
        tier=rule.severity,
        evidence=evidence[:500],
        explanation=explanation,
        recommendation=recommendation,
        resume_location=ResumeLocation(
            section=section,
            role_index=role_index,
            bullet_index=bullet_index,
        ),
        confidence=confidence,
        traceability=Traceability(
            agent_version="ats_auditor_v1.0",
            produced_at="2026-06-20T14:30:25Z",
        ),
        validation_status=FindingValidationStatus.VALIDATED,
    )


# ---------------------------------------------------------------------------
# Weak verb detection (internal utility)
# ---------------------------------------------------------------------------

WEAK_VERBS = {
    "responsible", "worked", "helped", "involved", "participated",
    "assisted", "supported", "contributed", "attended", "familiar",
}

VAGUE_QUANTIFIERS = {
    "significantly", "substantially", "greatly", "considerably",
    "markedly", "notably", "dramatically", "extensively",
}

BULLET_RE = re.compile(r"^\s*(?:[-•●◦▪‣⁃○■◆»>]|\d+[.)])\s+")

# Patterns suggesting multi-column layout in extracted text
MULTICOLUMN_PATTERNS = [
    re.compile(r".{1,30}\s{3,}.{1,30}", re.MULTILINE),  # Wide gaps mid-line
]


# ---------------------------------------------------------------------------
# ATS Readability Rules (dimension: "ats_readability", weight: 20%)
# ---------------------------------------------------------------------------

def check_structural_status_ok(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Resume ingestion structural_status must be OK."""
    if resume.structural_status == StructuralStatus.FAILED:
        return _make_finding(
            rule=Rule("ats_001", "Structural Status", "ats_readability",
                       FindingTier.CRITICAL, FindingCategory.PARSEABILITY, 1.0,
                       "Resume ingestion failed; no usable content extracted."),
            resume=resume,
            evidence=f"structural_status = {resume.structural_status.value}",
            explanation="Resume ingestion completely failed. No text could be extracted. "
                        "The file may be image-based (scanned PDF), corrupted, or in an unsupported format.",
            recommendation="Re-submit the resume as a text-based PDF or DOCX file.",
            confidence=1.0,
        )
    return None


def check_structural_status_degraded(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Warn if structural_status is DEGRADED."""
    if resume.structural_status == StructuralStatus.DEGRADED:
        return _make_finding(
            rule=Rule("ats_002", "Degraded Ingestion", "ats_readability",
                       FindingTier.HIGH, FindingCategory.PARSEABILITY, 0.8,
                       "Resume ingestion partially failed; some sections may be missing."),
            resume=resume,
            evidence=f"structural_status = {resume.structural_status.value}",
            explanation="Resume ingestion partially failed. Some sections could not be "
                        "extracted or parsed correctly. ATS parsers may struggle with this resume.",
            recommendation="Check the resume format. Ensure single-column layout and standard section headings.",
        )
    return None


def check_multicolumn_layout(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Detect possible multi-column layout from text patterns."""
    if not resume.raw_text:
        return None
    # Check for lines with large gaps suggesting multi-column
    lines = resume.raw_text.split("\n")
    multicolumn_lines = 0
    for line in lines:
        if len(line) > 30 and re.search(r"\s{6,}", line):
            multicolumn_lines += 1
    if multicolumn_lines > 5:
        return _make_finding(
            rule=Rule("ats_003", "Multi-Column Layout", "ats_readability",
                       FindingTier.CRITICAL, FindingCategory.PARSEABILITY, 1.0,
                       "Resume appears to use a multi-column layout."),
            resume=resume,
            evidence=f"{multicolumn_lines} lines with large gaps detected in extracted text",
            explanation="Multi-column layouts cause ATS parsers to read content in the wrong "
                        "order, frequently orphaning bullets from their parent roles.",
            recommendation="Switch to a single-column layout for maximum ATS compatibility.",
        )
    return None


# ---------------------------------------------------------------------------
# Section Completeness Rules (dimension: "section_completeness", weight: 15%)
# ---------------------------------------------------------------------------

def check_experience_present(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Experience section must be present and non-empty."""
    if not resume.experience:
        return _make_finding(
            rule=Rule("ats_010", "Missing Experience", "section_completeness",
                       FindingTier.CRITICAL, FindingCategory.STRUCTURE, 1.0,
                       "Experience section is missing or empty."),
            resume=resume,
            evidence="experience list is empty",
            explanation="No Experience section was detected. This is the most critical "
                        "section for ATS screening and recruiter evaluation.",
            recommendation="Add an Experience section with at least one role, including "
                           "title, company, dates, and achievement-oriented bullets.",
            section="Experience",
        )
    return None


def check_education_present(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Education section should be present."""
    if not resume.education:
        return _make_finding(
            rule=Rule("ats_011", "Missing Education", "section_completeness",
                       FindingTier.HIGH, FindingCategory.STRUCTURE, 0.6,
                       "Education section is missing or empty."),
            resume=resume,
            evidence="education list is empty",
            explanation="No Education section was detected. Many ATS systems flag resumes "
                        "without education as incomplete.",
            recommendation="Add an Education section with at least institution, degree, and graduation date.",
            section="Education",
        )
    return None


def check_skills_present(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Skills section should be present for technical resumes."""
    if resume.skills is None:
        return _make_finding(
            rule=Rule("ats_012", "Missing Skills", "section_completeness",
                       FindingTier.HIGH, FindingCategory.STRUCTURE, 0.4,
                       "Skills section is missing."),
            resume=resume,
            evidence="skills is None",
            explanation="No Skills section was detected. ATS keyword matching often "
                        "scans the Skills section first.",
            recommendation="Add a Skills section with technologies grouped by category.",
            section="Skills",
        )
    return None


# ---------------------------------------------------------------------------
# Contact Quality Rules (dimension: "contact_quality", weight: 10%)
# ---------------------------------------------------------------------------

def check_email_valid(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Email must be present and valid."""
    email = resume.contact.email
    if not email or email == "unknown@email.com":
        return _make_finding(
            rule=Rule("ats_020", "Missing Email", "contact_quality",
                       FindingTier.CRITICAL, FindingCategory.CONTACT, 1.0,
                       "Email address is missing or invalid."),
            resume=resume,
            evidence=f"email = '{email}'",
            explanation="No valid email address was found. ATS systems and recruiters "
                        "cannot contact the candidate without an email.",
            recommendation="Add a professional email address in the resume header.",
            section="Contact",
        )
    if not re.match(r"^[\w.+-]+@[\w-]+\.[\w.-]+$", email):
        return _make_finding(
            rule=Rule("ats_020", "Invalid Email", "contact_quality",
                       FindingTier.HIGH, FindingCategory.CONTACT, 0.8,
                       "Email address format is invalid."),
            resume=resume,
            evidence=f"email = '{email}'",
            explanation="The email address does not match a valid email format.",
            recommendation="Use a standard email format: name@domain.com",
            section="Contact",
        )
    return None


def check_phone_present(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Phone number should be present."""
    if not resume.contact.phone:
        return _make_finding(
            rule=Rule("ats_021", "Missing Phone", "contact_quality",
                       FindingTier.MEDIUM, FindingCategory.CONTACT, 0.4,
                       "Phone number is missing."),
            resume=resume,
            evidence="phone = None",
            explanation="No phone number was found. Some recruiters prefer phone contact.",
            recommendation="Add a phone number in the resume header.",
            section="Contact",
        )
    return None


def check_linkedin_present(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: LinkedIn URL should be present."""
    if not resume.contact.linkedin_url:
        return _make_finding(
            rule=Rule("ats_022", "Missing LinkedIn", "contact_quality",
                       FindingTier.LOW, FindingCategory.CONTACT, 0.2,
                       "LinkedIn URL is missing."),
            resume=resume,
            evidence="linkedin_url = None",
            explanation="No LinkedIn URL was found. LinkedIn is increasingly expected by recruiters.",
            recommendation="Add a LinkedIn profile URL in the resume header.",
            section="Contact",
        )
    return None


def check_location_present(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Location should be present."""
    if not resume.contact.location:
        return _make_finding(
            rule=Rule("ats_023", "Missing Location", "contact_quality",
                       FindingTier.MEDIUM, FindingCategory.CONTACT, 0.3,
                       "Location is missing."),
            resume=resume,
            evidence="location = None",
            explanation="No location was found. ATS systems often filter by location.",
            recommendation="Add city and state/country in the resume header.",
            section="Contact",
        )
    return None


# ---------------------------------------------------------------------------
# Experience Quality Rules (dimension: "experience_quality", weight: 10%)
# ---------------------------------------------------------------------------

def check_duty_language(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag duty-language bullets (weak verbs)."""
    weak_bullets: list[tuple[int, int, str]] = []
    for role in resume.experience:
        for bullet in role.bullets:
            first_word = bullet.text.split()[0].lower().rstrip(",.;:") if bullet.text else ""
            if first_word in WEAK_VERBS:
                weak_bullets.append((role.role_index, bullet.bullet_index, bullet.text))

    if weak_bullets:
        evidence = "; ".join(b[2][:80] for b in weak_bullets[:3])
        return _make_finding(
            rule=Rule("ats_030", "Duty Language Bullets", "experience_quality",
                       FindingTier.HIGH, FindingCategory.BULLET, 0.7,
                       "Some bullets use duty-language (weak verbs) instead of achievement-language."),
            resume=resume,
            evidence=evidence,
            explanation=f"{len(weak_bullets)} bullet(s) start with weak verbs "
                        f"(responsible, worked, helped, etc.). Duty-language bullets describe "
                        f"responsibilities rather than outcomes.",
            recommendation="Rewrite bullets to start with strong verbs (shipped, led, reduced, "
                           "migrated) and include quantified outcomes.",
            section="Experience",
            role_index=weak_bullets[0][0],
            bullet_index=weak_bullets[0][1],
        )
    return None


def check_missing_metrics(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag roles where no bullets contain metrics."""
    metric_pattern = re.compile(r"\d+[%\s]*(?:%|ms|x|K|M|B|million|billion|users|requests|sec|reduction|increase|improvement)", re.IGNORECASE)
    roles_without_metrics = 0
    for role in resume.experience:
        has_metric = any(metric_pattern.search(b.text) for b in role.bullets)
        if not has_metric and role.bullets:
            roles_without_metrics += 1

    if roles_without_metrics > 0 and resume.experience:
        return _make_finding(
            rule=Rule("ats_031", "Missing Metrics", "experience_quality",
                       FindingTier.MEDIUM, FindingCategory.METRIC, 0.5,
                       "Some roles have no quantified outcomes in bullets."),
            resume=resume,
            evidence=f"{roles_without_metrics} role(s) with no metrics in bullets",
            explanation="Bullets without metrics are less impactful. Reviewers cannot "
                        "calibrate the scope of work without numbers.",
            recommendation="Add quantified outcomes to bullets (e.g., 'reduced latency by 40%', "
                           "'served 8M users', 'cut deploy time from 45 min to 8 min').",
            section="Experience",
        )
    return None


def check_vague_quantifiers(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag vague quantifiers (significantly, substantially)."""
    vague_bullets: list[str] = []
    for role in resume.experience:
        for bullet in role.bullets:
            words = bullet.text.lower().split()
            if any(vq in words for vq in VAGUE_QUANTIFIERS):
                vague_bullets.append(bullet.text[:80])

    if vague_bullets:
        return _make_finding(
            rule=Rule("ats_032", "Vague Quantifiers", "experience_quality",
                       FindingTier.MEDIUM, FindingCategory.METRIC, 0.3,
                       "Some bullets use vague quantifiers instead of specific numbers."),
            resume=resume,
            evidence="; ".join(vague_bullets[:3]),
            explanation=f"{len(vague_bullets)} bullet(s) use vague quantifiers "
                        f"(significantly, substantially, etc.) instead of specific metrics.",
            recommendation="Replace vague quantifiers with specific numbers "
                           "('reduced by 40%' instead of 'significantly reduced').",
            section="Experience",
        )
    return None


# ---------------------------------------------------------------------------
# Skills Quality Rules (dimension: "skills_quality", weight: 10%)
# ---------------------------------------------------------------------------

def check_skills_not_inflated(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag technology lists exceeding 25 items."""
    if not resume.skills:
        return None

    total = 0
    if resume.skills.flat:
        total = len(resume.skills.flat)
    elif resume.skills.grouped:
        total = sum(len(v) for v in resume.skills.grouped.values())

    if total > 25:
        return _make_finding(
            rule=Rule("ats_040", "Skills Inflation", "skills_quality",
                       FindingTier.MEDIUM, FindingCategory.SCOPE, 0.5,
                       "Skills list exceeds 25 items, signaling inflation."),
            resume=resume,
            evidence=f"{total} skills listed",
            explanation=f"The skills section lists {total} items. Listing more than 25 "
                        f"technologies signals inflation and reduces credibility.",
            recommendation="Reduce to 8-15 most relevant technologies, grouped by category.",
            section="Skills",
        )
    return None


def check_skills_grouped(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Skills should be grouped by category."""
    if resume.skills and resume.skills.flat and not resume.skills.grouped:
        return _make_finding(
            rule=Rule("ats_041", "Skills Not Grouped", "skills_quality",
                       FindingTier.LOW, FindingCategory.STRUCTURE, 0.3,
                       "Skills are in a flat list, not grouped by category."),
            resume=resume,
            evidence=f"flat list with {len(resume.skills.flat)} items",
            explanation="A flat skills list is harder for ATS to parse and for recruiters "
                        "to scan. Grouped skills (Languages, Frameworks, Infrastructure) "
                        "are more readable.",
            recommendation="Group skills by category: Languages, Frameworks, Infrastructure, Data, etc.",
            section="Skills",
        )
    return None


# ---------------------------------------------------------------------------
# Keyword Coverage Rules (dimension: "keyword_coverage", weight: 15%)
# ---------------------------------------------------------------------------

TECH_KEYWORD_PATTERN = re.compile(
    r"\b(?:"
    r"Python|Java|JavaScript|TypeScript|Go|Golang|Rust|C\+\+|Ruby|Swift|Kotlin|"
    r"React|Vue|Angular|Node\.js|Django|Flask|FastAPI|Spring|Express|"
    r"PostgreSQL|MySQL|MongoDB|Redis|Kafka|Elasticsearch|DynamoDB|"
    r"Docker|Kubernetes|AWS|GCP|Azure|Terraform|Ansible|"
    r"GraphQL|REST|gRPC|OAuth|JWT|"
    r"Git|Jenkins|CircleCI|GitHub Actions|"
    r"Machine Learning|TensorFlow|PyTorch|NLP|Computer Vision|"
    r"Microservices|CI/CD|TDD|Agile|Scrum"
    r")\b",
    re.IGNORECASE,
)


def check_keywords_in_bullets(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Experience bullets should contain technical keywords."""
    total_bullets = 0
    bullets_with_keywords = 0
    for role in resume.experience:
        for bullet in role.bullets:
            total_bullets += 1
            if TECH_KEYWORD_PATTERN.search(bullet.text):
                bullets_with_keywords += 1

    if total_bullets == 0:
        return None

    ratio = bullets_with_keywords / total_bullets
    if ratio < 0.3:
        return _make_finding(
            rule=Rule("ats_050", "Low Keyword Density in Bullets", "keyword_coverage",
                       FindingTier.HIGH, FindingCategory.KEYWORD, 0.8,
                       "Fewer than 30% of bullets contain technical keywords."),
            resume=resume,
            evidence=f"{bullets_with_keywords}/{total_bullets} bullets contain technical keywords ({ratio:.0%})",
            explanation="Technical keywords in bullet bodies signal expertise more strongly "
                        "than listing them in a skills section. ATS matchers weight keyword-in-context "
                        "higher than keyword-in-list.",
            recommendation="Incorporate specific technologies into bullet descriptions "
                           "(e.g., 'Built a Go microservice using PostgreSQL and Kafka').",
            section="Experience",
        )
    return None


def check_keyword_diversity(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Resume should mention a diverse set of technologies."""
    all_text = resume.raw_text or ""
    keywords_found = set(kw.lower() for kw in TECH_KEYWORD_PATTERN.findall(all_text))

    if len(keywords_found) < 5:
        return _make_finding(
            rule=Rule("ats_051", "Low Keyword Diversity", "keyword_coverage",
                       FindingTier.MEDIUM, FindingCategory.KEYWORD, 0.6,
                       "Resume mentions fewer than 5 distinct technical keywords."),
            resume=resume,
            evidence=f"{len(keywords_found)} distinct technical keywords found: {', '.join(sorted(keywords_found)[:5])}",
            explanation="Low keyword diversity reduces ATS match scores across multiple "
                        "job requisitions. A strong technical resume typically mentions 8+ "
                        "distinct technologies.",
            recommendation="Mention specific technologies in context throughout the resume, "
                           "not just in the skills section.",
        )
    return None


# ---------------------------------------------------------------------------
# Formatting Risk Rules (dimension: "formatting_risks", weight: 10%)
# ---------------------------------------------------------------------------

def check_resume_length(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Resume should be 1-2 pages (rough estimate from text length)."""
    if not resume.raw_text:
        return None
    # Rough estimate: ~3000 chars per page
    estimated_pages = len(resume.raw_text) / 3000
    if estimated_pages > 3:
        return _make_finding(
            rule=Rule("ats_060", "Resume Too Long", "formatting_risks",
                       FindingTier.MEDIUM, FindingCategory.STRUCTURE, 0.4,
                       "Resume exceeds 3 pages (estimated)."),
            resume=resume,
            evidence=f"~{estimated_pages:.1f} pages (from {len(resume.raw_text)} chars)",
            explanation="Resumes longer than 2 pages are often truncated by ATS systems "
                        "and skipped by recruiters.",
            recommendation="Condense to 1-2 pages. Focus on the most recent and relevant experience.",
        )
    return None


def check_section_headings_standard(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Section headings should be standard names."""
    if not resume.section_map:
        return None
    standard_sections = {"Experience", "Education", "Skills", "Projects",
                         "Certifications", "Summary"}
    non_standard = set(resume.section_map.keys()) - standard_sections
    if non_standard:
        return _make_finding(
            rule=Rule("ats_061", "Non-Standard Section Headings", "formatting_risks",
                       FindingTier.LOW, FindingCategory.STRUCTURE, 0.3,
                       "Some section headings are non-standard."),
            resume=resume,
            evidence=f"Non-standard sections: {', '.join(non_standard)}",
            explanation="Non-standard section headings (e.g., 'My Journey') may not be "
                        "recognized by ATS parsers, causing content to be dropped.",
            recommendation="Use standard headings: Experience, Education, Skills, Projects, Certifications.",
        )
    return None


def check_bullet_consistency(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Bullets should use consistent formatting."""
    bullet_chars = set()
    for role in resume.experience:
        for bullet in role.bullets:
            # Check the raw text at the bullet's location for formatting
            pass  # We can't check raw formatting from ResumeObject; skip for now
    return None  # No-op in V1 — requires raw text analysis


# ---------------------------------------------------------------------------
# Education Quality Rules (dimension: "education_quality", weight: 5%)
# ---------------------------------------------------------------------------

def check_education_complete(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Education entries should have institution, degree, and date."""
    incomplete = []
    for i, edu in enumerate(resume.education):
        missing = []
        if not edu.institution or edu.institution == "Degree":
            missing.append("institution")
        if not edu.degree:
            missing.append("degree")
        if not edu.end_date:
            missing.append("graduation date")
        if missing:
            incomplete.append((i, missing))

    if incomplete:
        idx, missing = incomplete[0]
        return _make_finding(
            rule=Rule("ats_070", "Incomplete Education Entry", "education_quality",
                       FindingTier.LOW, FindingCategory.STRUCTURE, 0.3,
                       "Some education entries are missing required fields."),
            resume=resume,
            evidence=f"Education entry {idx} missing: {', '.join(missing)}",
            explanation="Incomplete education entries may be flagged by ATS systems. "
                        "Each entry should have institution, degree, and graduation date.",
            recommendation=f"Add the missing fields ({', '.join(missing)}) to education entry {idx}.",
            section="Education",
        )
    return None


# ---------------------------------------------------------------------------
# Parseability Rules (dimension: "parseability", weight: 5%)
# ---------------------------------------------------------------------------

def check_mojibake(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Check for encoding issues (mojibake) in raw text."""
    if not resume.raw_text:
        return None
    mojibake_indicators = ["\ufffd", "Ã¤", "Ã¶", "Ã¼", "Ã©", "â€™", "â€œ"]
    found = [m for m in mojibake_indicators if m in resume.raw_text]
    if found:
        return _make_finding(
            rule=Rule("ats_080", "Encoding Issues (Mojibake)", "parseability",
                       FindingTier.HIGH, FindingCategory.PARSEABILITY, 0.8,
                       "Text encoding issues detected in extracted text."),
            resume=resume,
            evidence=f"Mojibake patterns found: {', '.join(found[:3])}",
            explanation="Encoding issues (mojibake) in the resume text suggest the file "
                        "has unusual encoding. ATS parsers may produce garbled content.",
            recommendation="Re-save the resume as a UTF-8 encoded PDF or DOCX file.",
        )
    return None


def check_section_map_populated(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Section map should be populated (sections were detected)."""
    if not resume.section_map:
        return _make_finding(
            rule=Rule("ats_081", "No Sections Detected", "parseability",
                       FindingTier.HIGH, FindingCategory.STRUCTURE, 0.7,
                       "No section headings were detected in the resume."),
            resume=resume,
            evidence="section_map is empty",
            explanation="No standard section headings were found. ATS parsers rely on "
                        "section headings to segment resume content. Without them, all "
                        "content may be lumped together.",
            recommendation="Add standard section headings: Experience, Education, Skills.",
        )
    return None


# ---------------------------------------------------------------------------
# Rule Registry
# ---------------------------------------------------------------------------

ALL_RULES: list[Rule] = [
    # ATS Readability
    Rule("ats_001", "Structural Status OK", "ats_readability",
         FindingTier.CRITICAL, FindingCategory.PARSEABILITY, 1.0,
         "Resume ingestion must succeed.", check_structural_status_ok),
    Rule("ats_002", "Degraded Ingestion", "ats_readability",
         FindingTier.HIGH, FindingCategory.PARSEABILITY, 0.8,
         "Warn on degraded ingestion.", check_structural_status_degraded),
    Rule("ats_003", "Multi-Column Layout", "ats_readability",
         FindingTier.CRITICAL, FindingCategory.PARSEABILITY, 1.0,
         "Detect multi-column layouts.", check_multicolumn_layout),

    # Section Completeness
    Rule("ats_010", "Experience Present", "section_completeness",
         FindingTier.CRITICAL, FindingCategory.STRUCTURE, 1.0,
         "Experience section required.", check_experience_present),
    Rule("ats_011", "Education Present", "section_completeness",
         FindingTier.HIGH, FindingCategory.STRUCTURE, 0.6,
         "Education section recommended.", check_education_present),
    Rule("ats_012", "Skills Present", "section_completeness",
         FindingTier.HIGH, FindingCategory.STRUCTURE, 0.4,
         "Skills section recommended.", check_skills_present),

    # Contact Quality
    Rule("ats_020", "Email Valid", "contact_quality",
         FindingTier.CRITICAL, FindingCategory.CONTACT, 1.0,
         "Valid email required.", check_email_valid),
    Rule("ats_021", "Phone Present", "contact_quality",
         FindingTier.MEDIUM, FindingCategory.CONTACT, 0.4,
         "Phone recommended.", check_phone_present),
    Rule("ats_022", "LinkedIn Present", "contact_quality",
         FindingTier.LOW, FindingCategory.CONTACT, 0.2,
         "LinkedIn recommended.", check_linkedin_present),
    Rule("ats_023", "Location Present", "contact_quality",
         FindingTier.MEDIUM, FindingCategory.CONTACT, 0.3,
         "Location recommended.", check_location_present),

    # Experience Quality
    Rule("ats_030", "Duty Language", "experience_quality",
         FindingTier.HIGH, FindingCategory.BULLET, 0.7,
         "Flag duty-language bullets.", check_duty_language),
    Rule("ats_031", "Missing Metrics", "experience_quality",
         FindingTier.MEDIUM, FindingCategory.METRIC, 0.5,
         "Flag missing metrics.", check_missing_metrics),
    Rule("ats_032", "Vague Quantifiers", "experience_quality",
         FindingTier.MEDIUM, FindingCategory.METRIC, 0.3,
         "Flag vague quantifiers.", check_vague_quantifiers),

    # Skills Quality
    Rule("ats_040", "Skills Not Inflated", "skills_quality",
         FindingTier.MEDIUM, FindingCategory.SCOPE, 0.5,
         "Flag skills inflation.", check_skills_not_inflated),
    Rule("ats_041", "Skills Grouped", "skills_quality",
         FindingTier.LOW, FindingCategory.STRUCTURE, 0.3,
         "Recommend grouped skills.", check_skills_grouped),

    # Keyword Coverage
    Rule("ats_050", "Keywords in Bullets", "keyword_coverage",
         FindingTier.HIGH, FindingCategory.KEYWORD, 0.8,
         "Bullets should contain technical keywords.", check_keywords_in_bullets),
    Rule("ats_051", "Keyword Diversity", "keyword_coverage",
         FindingTier.MEDIUM, FindingCategory.KEYWORD, 0.6,
         "Resume should mention diverse technologies.", check_keyword_diversity),

    # Formatting Risks
    Rule("ats_060", "Resume Length", "formatting_risks",
         FindingTier.MEDIUM, FindingCategory.STRUCTURE, 0.4,
         "Resume should be 1-2 pages.", check_resume_length),
    Rule("ats_061", "Standard Headings", "formatting_risks",
         FindingTier.LOW, FindingCategory.STRUCTURE, 0.3,
         "Section headings should be standard.", check_section_headings_standard),

    # Education Quality
    Rule("ats_070", "Education Complete", "education_quality",
         FindingTier.LOW, FindingCategory.STRUCTURE, 0.3,
         "Education entries should be complete.", check_education_complete),

    # Parseability
    Rule("ats_080", "No Mojibake", "parseability",
         FindingTier.HIGH, FindingCategory.PARSEABILITY, 0.8,
         "No encoding issues.", check_mojibake),
    Rule("ats_081", "Section Map Populated", "parseability",
         FindingTier.HIGH, FindingCategory.STRUCTURE, 0.7,
         "Sections should be detected.", check_section_map_populated),
]
