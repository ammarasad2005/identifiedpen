"""Technical audit rules for evaluating resume credibility.

Each rule evaluates a specific aspect of technical credibility:
- Are listed skills demonstrated in experience bullets?
- Are claimed technologies supported by context?
- Is project complexity realistic?
- Does career progression make sense?
- Does title match evidence quality?
- Are achievement claims technically plausible?

Each rule function: (ResumeObject) -> Optional[AuditFinding]
Returns None if the check passes, returns a finding if it fails.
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
    StructuralStatus,
    Traceability,
)

# ---------------------------------------------------------------------------
# Rule Infrastructure
# ---------------------------------------------------------------------------

@dataclass
class Rule:
    """Metadata for a technical audit rule."""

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
    """Helper to create an AuditFinding from a rule."""
    return AuditFinding(
        schema_version="1.0",
        finding_id=f"{rule.rule_id}_{resume.resume_id[:8]}",
        source_agent="Technical Auditor Agent",
        source_agent_id="V8-TECH",
        run_id="run_tech",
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
            agent_version="tech_auditor_v1.0",
            produced_at="2026-06-20T14:30:25Z",
        ),
        validation_status=FindingValidationStatus.VALIDATED,
    )


# ---------------------------------------------------------------------------
# Technology detection patterns
# ---------------------------------------------------------------------------

# Technologies grouped by category for cross-validation
TECH_CATEGORIES = {
    "languages": {
        "python", "java", "javascript", "typescript", "go", "golang", "rust",
        "c++", "c#", "ruby", "swift", "kotlin", "scala", "php", "perl",
    },
    "frameworks": {
        "react", "vue", "angular", "node.js", "nodejs", "django", "flask",
        "fastapi", "spring", "spring boot", "express", "rails", "next.js",
        "nextjs", "svelte", "graphql", "gin", "echo",
    },
    "databases": {
        "postgresql", "postgres", "mysql", "mongodb", "mongo", "redis",
        "elasticsearch", "dynamodb", "cassandra", "sqlite", "oracle",
        "mariadb", "cockroachdb", "snowflake",
    },
    "infrastructure": {
        "docker", "kubernetes", "k8s", "aws", "gcp", "azure", "terraform",
        "ansible", "helm", "ec2", "s3", "lambda", "cloudfront", "cloudflare",
        "nginx", "apache", "istio", "consul", "vault",
    },
    "messaging": {
        "kafka", "rabbitmq", "sqs", "sns", "pubsub", "nats", "pulsar",
        "eventbridge", "redpanda",
    },
    "monitoring": {
        "prometheus", "grafana", "datadog", "new relic", "splunk",
        "elk", "jaeger", "opentelemetry", "honeycomb",
    },
    "ml_ai": {
        "tensorflow", "pytorch", "scikit-learn", "sklearn", "pandas",
        "numpy", "spark", "hadoop", "airflow", "mlflow", "hugging face",
        "openai", "langchain", "llama",
    },
}

# All technologies flattened for detection
ALL_TECHS: set[str] = set()
for techs in TECH_CATEGORIES.values():
    ALL_TECHS.update(techs)

# Build a regex pattern to detect technology mentions in text
TECH_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(t) for t in sorted(ALL_TECHS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

# Senior title keywords
SENIOR_TITLES = {"senior", "staff", "principal", "lead", "architect", "director", "vp", "head"}
JUNIOR_TITLES = {"junior", "intern", "entry", "associate", "graduate"}

# Metric patterns
METRIC_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*"
    r"(?:%|percent|ms|milliseconds?|seconds?|minutes?|hours?|"
    r"x|k|m|b|million|billion|"
    r"users?|requests?|qps|rps|tps|"
    r"reduction|improvement|increase|decrease|"
    r"engineers?|developers?|people|team)",
    re.IGNORECASE,
)

# Achievement verbs (strong verbs)
ACHIEVEMENT_VERBS = {
    "shipped", "led", "drove", "built", "designed", "architected",
    "migrated", "reduced", "increased", "launched", "owned", "rebuilt",
    "spearheaded", "pioneered", "established", "created", "developed",
    "implemented", "delivered", "scaled", "optimized", "automated",
}

# Weak/duty verbs
WEAK_VERBS = {
    "responsible", "worked", "helped", "involved", "participated",
    "assisted", "supported", "contributed", "attended", "familiar",
    "maintained", "managed", "oversaw", "handled", "processed",
}

# Technologies that require significant infrastructure (advanced claim)
ADVANCED_INFRA_TECHS = {"kubernetes", "k8s", "istio", "consul", "vault", "terraform", "helm"}
ADVANCED_DB_TECHS = {"cockroachdb", "cassandra", "snowflake", "dynamodb"}
ADVANCED_MESSAGING_TECHS = {"kafka", "pulsar", "redpanda"}


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _extract_techs_from_text(text: str) -> set[str]:
    """Extract technology names from text, normalized to lowercase."""
    if not text:
        return set()
    return set(m.lower() for m in TECH_PATTERN.findall(text))


def _get_bullet_texts(resume: ResumeObject) -> list[str]:
    """Get all bullet texts from all roles."""
    texts = []
    for role in resume.experience:
        for bullet in role.bullets:
            texts.append(bullet.text)
    return texts


def _get_skills_set(resume: ResumeObject) -> set[str]:
    """Get all skills as a lowercase set."""
    skills: set[str] = set()
    if not resume.skills:
        return skills
    if resume.skills.flat:
        skills.update(s.lower() for s in resume.skills.flat)
    if resume.skills.grouped:
        for techs in resume.skills.grouped.values():
            skills.update(s.lower() for s in techs)
    return skills


def _is_senior_title(title: str) -> bool:
    """Check if a title indicates a senior-level position."""
    title_lower = title.lower()
    return any(kw in title_lower for kw in SENIOR_TITLES)


def _is_junior_title(title: str) -> bool:
    """Check if a title indicates a junior-level position."""
    title_lower = title.lower()
    return any(kw in title_lower for kw in JUNIOR_TITLES)


def _count_metrics_in_bullets(role: Role) -> int:
    """Count how many bullets in a role contain metrics."""
    return sum(1 for b in role.bullets if METRIC_PATTERN.search(b.text))


def _has_achievement_verbs(role: Role) -> bool:
    """Check if any bullet uses achievement verbs."""
    for bullet in role.bullets:
        first_word = bullet.text.split()[0].lower().rstrip(",.;:") if bullet.text else ""
        if first_word in ACHIEVEMENT_VERBS:
            return True
    return False


def _has_weak_verbs_only(role: Role) -> bool:
    """Check if all bullets start with weak verbs."""
    if not role.bullets:
        return False
    for bullet in role.bullets:
        first_word = bullet.text.split()[0].lower().rstrip(",.;:") if bullet.text else ""
        if first_word not in WEAK_VERBS:
            return False
    return True


# ---------------------------------------------------------------------------
# Evidence Coverage Rules (dimension: "evidence_coverage", weight: 20%)
# ---------------------------------------------------------------------------

def check_skills_demonstrated_in_bullets(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Skills listed in the Skills section should appear in experience bullets."""
    skills = _get_skills_set(resume)
    if not skills:
        return None

    bullet_texts = _get_bullet_texts(resume)
    if not bullet_texts:
        return None

    all_bullet_text = " ".join(bullet_texts)
    techs_in_bullets = _extract_techs_from_text(all_bullet_text)

    # Also check for skills mentioned directly (not just tech pattern matches)
    for skill in skills:
        if skill.lower() in all_bullet_text.lower():
            techs_in_bullets.add(skill.lower())

    undemonstrated = skills - techs_in_bullets
    if undemonstrated and len(undemonstrated) / len(skills) > 0.3:
        sample = list(undemonstrated)[:5]
        return _make_finding(
            rule=Rule("tech_001", "Undemonstrated Skills", "evidence_coverage",
                       FindingTier.HIGH, FindingCategory.SCOPE, 0.7,
                       "Skills listed but not demonstrated in experience bullets."),
            resume=resume,
            evidence=f"{len(undemonstrated)}/{len(skills)} skills not found in bullets: {', '.join(sample)}",
            explanation=f"{len(undemonstrated)} of {len(skills)} listed skills ({len(undemonstrated)/len(skills):.0%}) "
                        f"are never mentioned in experience bullets. Skills without evidence "
                        f"in context signal potential inflation.",
            recommendation="For each listed skill, ensure it appears in at least one bullet "
                           "where the candidate actually used it.",
            section="Skills",
        )
    return None


def check_technologies_in_bullets_have_context(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Technologies mentioned in bullets should have context (not just name-dropped)."""
    contextless: list[str] = []
    for role in resume.experience:
        for bullet in role.bullets:
            techs = _extract_techs_from_text(bullet.text)
            for tech in techs:
                # Check if the bullet is just "Used X" or "Know X" with no real context
                words = bullet.text.lower().split()
                if len(words) <= 4 and tech in words:
                    contextless.append(f"Role {role.role_index}, bullet {bullet.bullet_index}: '{bullet.text[:60]}'")

    if len(contextless) > 2:
        return _make_finding(
            rule=Rule("tech_002", "Contextless Tech Mentions", "evidence_coverage",
                       FindingTier.MEDIUM, FindingCategory.SCOPE, 0.5,
                       "Technologies mentioned in bullets without sufficient context."),
            resume=resume,
            evidence=f"{len(contextless)} contextless mentions: {'; '.join(contextless[:3])}",
            explanation="Some technology mentions in bullets are too brief to demonstrate "
                        "actual experience. Bullets like 'Used Python' or 'Know Kubernetes' "
                        "don't show how the technology was applied.",
            recommendation="Add context: what was built, what problem was solved, what "
                           "scale was achieved using each technology.",
            section="Experience",
        )
    return None


# ---------------------------------------------------------------------------
# Skill Validation Rules (dimension: "skill_validation", weight: 20%)
# ---------------------------------------------------------------------------

def check_advanced_tech_without_evidence(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Advanced technologies (K8s, Kafka, etc.) should have supporting evidence."""
    advanced_techs = ADVANCED_INFRA_TECHS | ADVANCED_DB_TECHS | ADVANCED_MESSAGING_TECHS
    skills = _get_skills_set(resume)
    bullet_texts = _get_bullet_texts(resume)
    all_text = " ".join(bullet_texts)

    unsupported: list[str] = []
    for tech in advanced_techs:
        if tech in skills:
            # Check if the tech appears in any bullet with real context
            if tech not in all_text.lower():
                unsupported.append(tech)

    if unsupported:
        return _make_finding(
            rule=Rule("tech_010", "Advanced Tech Without Evidence", "skill_validation",
                       FindingTier.HIGH, FindingCategory.SCOPE, 0.8,
                       "Advanced technologies listed but never referenced in experience."),
            resume=resume,
            evidence=f"Advanced techs in skills but not in bullets: {', '.join(unsupported)}",
            explanation=f"Technologies like {', '.join(unsupported)} require significant "
                        f"infrastructure and expertise. Listing them without any reference in "
                        f"experience bullets is a credibility red flag for technical reviewers.",
            recommendation="Either remove these from the skills section or add bullets "
                           "describing specific work done with each technology.",
            section="Skills",
        )
    return None


def check_tech_stack_coherence(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Technology combinations should be coherent (commonly used together)."""
    skills = _get_skills_set(resume)
    if len(skills) < 3:
        return None

    # Check for unusual combinations
    has_go = "go" in skills or "golang" in skills
    has_java = "java" in skills
    has_python = "python" in skills
    has_dotnet = "c#" in skills or ".net" in skills
    has_rails = "rails" in skills or "ruby" in skills

    primary_langs = sum([has_go, has_java, has_python, has_dotnet, has_rails])
    if primary_langs >= 4:
        return _make_finding(
            rule=Rule("tech_011", "Too Many Primary Languages", "skill_validation",
                       FindingTier.MEDIUM, FindingCategory.SCOPE, 0.4,
                       "Resume claims expertise in too many primary languages."),
            resume=resume,
            evidence=f"Primary languages claimed: {', '.join(s for s, v in [('Go', has_go), ('Java', has_java), ('Python', has_python), ('C#/.NET', has_dotnet), ('Ruby/Rails', has_rails)] if v)}",
            explanation="Claiming expertise in 4+ primary backend languages is unusual "
                        "and may signal lack of depth in any single language.",
            recommendation="Focus on 1-2 primary languages where you have the deepest "
                           "experience. List others as 'familiar' if needed.",
            section="Skills",
        )
    return None


def check_skill_count_reasonable(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Total skill count should be reasonable (not inflated)."""
    skills = _get_skills_set(resume)
    if len(skills) > 30:
        return _make_finding(
            rule=Rule("tech_012", "Skill Count Inflation", "skill_validation",
                       FindingTier.MEDIUM, FindingCategory.SCOPE, 0.5,
                       "Skills list exceeds 30 items."),
            resume=resume,
            evidence=f"{len(skills)} skills listed",
            explanation=f"Listing {len(skills)} technologies signals inflation. A credible "
                        f"resume typically lists 8-15 technologies the candidate can defend "
                        f"in an interview.",
            recommendation="Reduce to 8-15 most relevant technologies. Remove anything "
                           "you cannot discuss in depth.",
            section="Skills",
        )
    return None


# ---------------------------------------------------------------------------
# Project Credibility Rules (dimension: "project_credibility", weight: 15%)
# ---------------------------------------------------------------------------

def check_project_complexity_vs_skills(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Projects should demonstrate complexity matching claimed skills."""
    if not resume.projects:
        return None

    skills = _get_skills_set(resume)
    for project in resume.projects:
        project_techs = set()
        if project.technologies:
            project_techs = set(t.lower() for t in project.technologies)

        # Check if project description is very short (low complexity signal)
        if len(project.description) < 50 and project_techs:
            return _make_finding(
                rule=Rule("tech_020", "Shallow Project Description", "project_credibility",
                           FindingTier.LOW, FindingCategory.SCOPE, 0.3,
                           "Project descriptions are too brief to assess complexity."),
                resume=resume,
                evidence=f"Project '{project.name}': description is {len(project.description)} chars",
                explanation="Project descriptions under 50 characters are too brief to "
                            "assess technical complexity. Reviewers cannot evaluate whether "
                            "the project demonstrates the claimed skills.",
                recommendation="Expand project descriptions to include: what was built, "
                               "what problem it solved, what scale it operated at, and "
                               "what technical decisions were made.",
                section="Projects",
            )
    return None


def check_projects_have_technologies(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Projects should list technologies used."""
    if not resume.projects:
        return None

    missing_tech = [p.name for p in resume.projects if not p.technologies]
    if missing_tech:
        return _make_finding(
            rule=Rule("tech_021", "Projects Missing Technologies", "project_credibility",
                       FindingTier.LOW, FindingCategory.SCOPE, 0.3,
                       "Projects don't list technologies used."),
            resume=resume,
            evidence=f"Projects without technologies: {', '.join(missing_tech[:3])}",
            explanation="Projects without listed technologies are harder to evaluate "
                        "for technical credibility. Reviewers can't assess whether the "
                        "project demonstrates relevant skills.",
            recommendation="Add a 'Technologies' line to each project listing.",
            section="Projects",
        )
    return None


# ---------------------------------------------------------------------------
# Experience Consistency Rules (dimension: "experience_consistency", weight: 15%)
# ---------------------------------------------------------------------------

def check_career_progression(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Career should show progression (not lateral-only moves)."""
    if len(resume.experience) < 2:
        return None

    # Check if titles are all the same level
    titles = [role.title.lower() for role in resume.experience]
    all_same = len(set(titles)) == 1

    if all_same and len(titles) >= 3:
        return _make_finding(
            rule=Rule("tech_030", "No Career Progression", "experience_consistency",
                       FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.5,
                       "All roles have the same title — no visible progression."),
            resume=resume,
            evidence=f"All {len(titles)} roles titled: {titles[0]}",
            explanation="Having the same title across 3+ roles suggests lateral moves "
                        "without growth. Reviewers look for progression in scope, title, "
                        "or responsibility.",
            recommendation="If titles were genuinely the same, emphasize how scope increased "
                           "(team size, system complexity, business impact).",
            section="Experience",
        )
    return None


def check_experience_gaps(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag significant gaps between roles (if dates are parseable)."""
    if len(resume.experience) < 2:
        return None

    # Try to detect gaps from date strings
    # This is a heuristic — exact date parsing is complex
    for i in range(len(resume.experience) - 1):
        current = resume.experience[i]
        next_role = resume.experience[i + 1]

        # If current role ends with a year and next starts with a much later year
        end_match = re.search(r"(\d{4})", current.end_date)
        start_match = re.search(r"(\d{4})", next_role.start_date)

        if end_match and start_match:
            end_year = int(end_match.group(1))
            start_year = int(start_match.group(1))
            gap = end_year - start_year  # Positive = overlap, negative = gap

            if gap < -2:  # More than 2-year gap
                return _make_finding(
                    rule=Rule("tech_031", "Career Gap", "experience_consistency",
                               FindingTier.LOW, FindingCategory.SIGNAL, 0.3,
                               "Significant gap detected between roles."),
                    resume=resume,
                    evidence=f"Gap between {current.company} (ended {current.end_date}) "
                             f"and {next_role.company} (started {next_role.start_date})",
                    explanation=f"A gap of approximately {abs(gap)} years was detected. "
                                f"Career gaps are not disqualifying but should be explained "
                                f"if asked in an interview.",
                    recommendation="Be prepared to explain the gap. If it was for "
                                   "education, travel, or personal reasons, that's fine.",
                    section="Experience",
                    role_index=i,
                )
    return None


def check_short_tenures(resume: ResumeObject) -> Optional[AuditFinding]:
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
            rule=Rule("tech_032", "Multiple Short Tenures", "experience_consistency",
                       FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
                       "Multiple roles with less than 1-year tenure."),
            resume=resume,
            evidence=f"{short_tenures} roles with < 1 year tenure",
            explanation="Multiple short tenures (< 1 year) may signal job-hopping, which "
                        "is a concern for hiring managers. It can indicate flight risk or "
                        "inability to commit to long-term projects.",
            recommendation="If the short tenures were contract roles, internships, or "
                           "company acquisitions, note that in the resume.",
            section="Experience",
        )
    return None


# ---------------------------------------------------------------------------
# Seniority Alignment Rules (dimension: "seniority_alignment", weight: 20%)
# ---------------------------------------------------------------------------

def check_senior_title_with_junior_evidence(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Senior titles should have senior-level evidence (metrics, leadership, scope)."""
    for role in resume.experience:
        if not _is_senior_title(role.title):
            continue

        issues: list[str] = []

        # Check for metrics
        if _count_metrics_in_bullets(role) == 0:
            issues.append("no quantified outcomes")

        # Check for achievement verbs
        if not _has_achievement_verbs(role):
            issues.append("no achievement verbs")

        # Check for weak verbs only
        if _has_weak_verbs_only(role):
            issues.append("only duty-language bullets")

        # Check for leadership signals
        bullet_text = " ".join(b.text.lower() for b in role.bullets)
        leadership_signals = any(
            kw in bullet_text
            for kw in ["led", "mentored", "hired", "managed", "drove", "spearheaded",
                       "owned", "architected", "designed"]
        )
        if not leadership_signals:
            issues.append("no leadership signals")

        if len(issues) >= 2:
            return _make_finding(
                rule=Rule("tech_040", "Senior Title, Junior Evidence", "seniority_alignment",
                           FindingTier.HIGH, FindingCategory.SCOPE, 0.8,
                           "Senior title without senior-level evidence in bullets."),
                resume=resume,
                evidence=f"Role: {role.title} at {role.company}. Issues: {', '.join(issues)}",
                explanation=f"The title '{role.title}' implies senior-level work, but the "
                            f"bullets show: {', '.join(issues)}. Senior roles should "
                            f"demonstrate ownership, leadership, and quantified impact.",
                recommendation="Add bullets that show: scope (team size, system scale), "
                               "leadership (mentoring, driving initiatives), and impact "
                               "(quantified outcomes).",
                section="Experience",
                role_index=role.role_index,
            )
    return None


def check_junior_title_with_senior_claims(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Junior titles with senior-level claims may indicate inflation."""
    for role in resume.experience:
        if not _is_junior_title(role.title):
            continue

        bullet_text = " ".join(b.text.lower() for b in role.bullets)
        senior_signals = sum(
            1 for kw in ["architected", "led the team", "drove the migration",
                         "owned the infrastructure", "designed the system",
                         "spearheaded", "established"]
            if kw in bullet_text
        )

        if senior_signals >= 2:
            return _make_finding(
                rule=Rule("tech_041", "Junior Title, Senior Claims", "seniority_alignment",
                           FindingTier.MEDIUM, FindingCategory.SCOPE, 0.5,
                           "Junior title with senior-level claims in bullets."),
                resume=resume,
                evidence=f"Title: {role.title}, but bullets contain {senior_signals} senior-level signals",
                explanation=f"The title '{role.title}' is junior-level, but the bullets "
                            f"describe senior-level work (architecting, leading, owning). "
                            f"This mismatch may indicate title inflation or misrepresentation.",
                recommendation="Ensure bullet claims are consistent with the actual role. "
                               "If you did senior-level work, clarify why the title was junior.",
                section="Experience",
                role_index=role.role_index,
            )
    return None


def check_leadership_evidence_for_senior(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Senior roles should show some evidence of leadership/mentorship."""
    for role in resume.experience:
        if not _is_senior_title(role.title):
            continue

        bullet_text = " ".join(b.text.lower() for b in role.bullets)
        leadership_keywords = [
            "mentored", "mentored", "hired", "managed", "led", "drove",
            "spearheaded", "coached", "reviewed", "guided", "trained",
        ]
        has_leadership = any(kw in bullet_text for kw in leadership_keywords)

        if not has_leadership and role.bullets:
            return _make_finding(
                rule=Rule("tech_042", "No Leadership Evidence", "seniority_alignment",
                           FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
                           "Senior role with no evidence of leadership or mentorship."),
                resume=resume,
                evidence=f"Role: {role.title} at {role.company}",
                explanation=f"Senior titles ({role.title}) typically involve leadership: "
                            f"mentoring, code review, hiring, or driving initiatives. "
                            f"No leadership signals found in bullets.",
                recommendation="Add a bullet showing leadership: mentoring junior engineers, "
                               "leading code reviews, driving technical decisions, or hiring.",
                section="Experience",
                role_index=role.role_index,
            )
    return None


def check_system_design_evidence_for_senior(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Senior roles should show system design or architectural work."""
    for role in resume.experience:
        if not _is_senior_title(role.title):
            continue

        bullet_text = " ".join(b.text.lower() for b in role.bullets)
        design_keywords = [
            "designed", "architected", "designed", "migrated",
            "refactored", "rebuilt", "split", "decomposed",
            "introduced", "established",
        ]
        has_design = any(kw in bullet_text for kw in design_keywords)

        if not has_design and role.bullets:
            return _make_finding(
                rule=Rule("tech_043", "No System Design Evidence", "seniority_alignment",
                           FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
                           "Senior role with no system design or architecture evidence."),
                resume=resume,
                evidence=f"Role: {role.title} at {role.company}",
                explanation=f"Senior titles typically involve system-level thinking: "
                            f"designing architectures, migrating systems, refactoring. "
                            f"No such evidence found in bullets.",
                recommendation="Add a bullet showing system-level work: designed an "
                               "architecture, migrated a system, introduced a pattern.",
                section="Experience",
                role_index=role.role_index,
            )
    return None


# ---------------------------------------------------------------------------
# Technical Plausibility Rules (dimension: "technical_plausibility", weight: 10%)
# ---------------------------------------------------------------------------

def check_implausible_metrics(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag metrics that seem implausibly large."""
    implausible: list[str] = []
    for role in resume.experience:
        for bullet in role.bullets:
            # Look for very large numbers without context
            matches = re.findall(r"(\d+(?:\.\d+)?)\s*(million|billion|M|B)\s+", bullet.text, re.IGNORECASE)
            for num, unit in matches:
                try:
                    val = float(num)
                    if unit.lower() in ("billion", "b"):
                        val *= 1e9
                    elif unit.lower() in ("million", "m"):
                        val *= 1e6
                    # Flag if > 1 billion without clear context
                    if val > 1e9 and "revenue" not in bullet.text.lower() and "transaction" not in bullet.text.lower():
                        implausible.append(f"Role {role.role_index}: {bullet.text[:60]}")
                except ValueError:
                    pass

    if implausible:
        return _make_finding(
            rule=Rule("tech_050", "Implausible Metrics", "technical_plausibility",
                       FindingTier.MEDIUM, FindingCategory.METRIC, 0.5,
                       "Some metrics appear implausibly large without supporting context."),
            resume=resume,
            evidence=f"{len(implausible)} potentially implausible metric(s): {'; '.join(implausible[:2])}",
            explanation="Very large metrics (billions) without context like revenue or "
                        "transactions may be questioned by technical reviewers. Ensure "
                        "the claim is defensible and the scope is clear.",
            recommendation="Add context to large metrics: 'processed 2B events/day across "
                           "100 services' rather than just '2B'.",
            section="Experience",
        )
    return None


def check_overscaled_claims(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag claims of massive scale without supporting infrastructure details."""
    scale_keywords = ["millions of users", "billions of", "100M+", "1B+", "500M+"]
    infra_keywords = ["kubernetes", "k8s", "auto-scaling", "sharding", "load balancing",
                      "distributed", "cluster", "region", "availability zone"]

    for role in resume.experience:
        bullet_text = " ".join(b.text.lower() for b in role.bullets)
        has_scale = any(kw in bullet_text for kw in scale_keywords)
        has_infra = any(kw in bullet_text for kw in infra_keywords)

        if has_scale and not has_infra:
            return _make_finding(
                rule=Rule("tech_051", "Scale Without Infrastructure", "technical_plausibility",
                           FindingTier.HIGH, FindingCategory.SCOPE, 0.7,
                           "Massive scale claimed without supporting infrastructure details."),
                resume=resume,
                evidence=f"Role: {role.title} at {role.company}. Scale claim without infra details.",
                explanation="Claiming massive scale (millions/billions) without mentioning "
                            "infrastructure (Kubernetes, sharding, load balancing, etc.) "
                            "is technically implausible. At that scale, infrastructure "
                            "details are essential.",
                recommendation="Add infrastructure context: what systems handled the scale? "
                               "Kubernetes clusters? Sharded databases? CDN? Multi-region?",
                section="Experience",
                role_index=role.role_index,
            )
    return None


def check_contradictory_tech_claims(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Flag contradictory technology claims (e.g., 'rewrote in Go' but Go not in skills)."""
    skills = _get_skills_set(resume)
    bullet_texts = _get_bullet_texts(resume)
    all_text = " ".join(bullet_texts).lower()

    # Check if bullets mention technologies not in skills
    techs_in_bullets = _extract_techs_from_text(all_text)
    techs_not_in_skills = techs_in_bullets - skills

    # Filter to significant technologies (not just passing mentions)
    significant_unlisted = []
    for tech in techs_not_in_skills:
        # Check if the tech is mentioned with an action verb
        if re.search(rf"\b(built|wrote|deployed|migrated|designed)\b.*\b{re.escape(tech)}\b", all_text, re.IGNORECASE):
            significant_unlisted.append(tech)

    if len(significant_unlisted) >= 3:
        return _make_finding(
            rule=Rule("tech_052", "Unlisted Technologies in Bullets", "technical_plausibility",
                       FindingTier.LOW, FindingCategory.SCOPE, 0.3,
                       "Technologies used in bullets but not listed in skills."),
            resume=resume,
            evidence=f"Used in bullets but not in skills: {', '.join(significant_unlisted[:5])}",
            explanation="Technologies mentioned with action verbs in bullets but not "
                        "listed in the skills section. This is not a major issue but "
                        "makes the resume internally inconsistent.",
            recommendation="Add these technologies to the skills section for consistency.",
            section="Skills",
        )
    return None


def check_missing_technical_depth(resume: ResumeObject) -> Optional[AuditFinding]:
    """Rule: Experience bullets should show some technical depth."""
    if not resume.experience:
        return None

    shallow_bullets = 0
    total_bullets = 0
    for role in resume.experience:
        for bullet in role.bullets:
            total_bullets += 1
            words = bullet.text.split()
            # Very short bullets (< 5 words) lack depth
            if len(words) < 5:
                shallow_bullets += 1

    if total_bullets > 0 and shallow_bullets / total_bullets > 0.5:
        return _make_finding(
            rule=Rule("tech_053", "Missing Technical Depth", "technical_plausibility",
                       FindingTier.MEDIUM, FindingCategory.SCOPE, 0.4,
                       "More than half of bullets are very short (< 5 words)."),
            resume=resume,
            evidence=f"{shallow_bullets}/{total_bullets} bullets are very short",
            explanation="Very short bullets lack technical depth. Reviewers can't assess "
                        "the complexity of the work, the technologies used, or the impact "
                        "achieved from a 3-word bullet.",
            recommendation="Expand bullets to include: what was built, what technology "
                           "was used, what problem was solved, and what the outcome was.",
            section="Experience",
        )
    return None


# ---------------------------------------------------------------------------
# Rule Registry
# ---------------------------------------------------------------------------

ALL_RULES: list[Rule] = [
    # Evidence Coverage
    Rule("tech_001", "Skills Demonstrated", "evidence_coverage",
         FindingTier.HIGH, FindingCategory.SCOPE, 0.7,
         "Skills should be demonstrated in bullets.", check_skills_demonstrated_in_bullets),
    Rule("tech_002", "Contextless Tech", "evidence_coverage",
         FindingTier.MEDIUM, FindingCategory.SCOPE, 0.5,
         "Tech mentions should have context.", check_technologies_in_bullets_have_context),

    # Skill Validation
    Rule("tech_010", "Advanced Tech Evidence", "skill_validation",
         FindingTier.HIGH, FindingCategory.SCOPE, 0.8,
         "Advanced tech needs supporting evidence.", check_advanced_tech_without_evidence),
    Rule("tech_011", "Tech Stack Coherence", "skill_validation",
         FindingTier.MEDIUM, FindingCategory.SCOPE, 0.4,
         "Tech stack should be coherent.", check_tech_stack_coherence),
    Rule("tech_012", "Skill Count", "skill_validation",
         FindingTier.MEDIUM, FindingCategory.SCOPE, 0.5,
         "Skill count should be reasonable.", check_skill_count_reasonable),

    # Project Credibility
    Rule("tech_020", "Project Complexity", "project_credibility",
         FindingTier.LOW, FindingCategory.SCOPE, 0.3,
         "Projects should show complexity.", check_project_complexity_vs_skills),
    Rule("tech_021", "Project Technologies", "project_credibility",
         FindingTier.LOW, FindingCategory.SCOPE, 0.3,
         "Projects should list technologies.", check_projects_have_technologies),

    # Experience Consistency
    Rule("tech_030", "Career Progression", "experience_consistency",
         FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.5,
         "Career should show progression.", check_career_progression),
    Rule("tech_031", "Career Gaps", "experience_consistency",
         FindingTier.LOW, FindingCategory.SIGNAL, 0.3,
         "Flag significant career gaps.", check_experience_gaps),
    Rule("tech_032", "Short Tenures", "experience_consistency",
         FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
         "Flag multiple short tenures.", check_short_tenures),

    # Seniority Alignment
    Rule("tech_040", "Senior Title Evidence", "seniority_alignment",
         FindingTier.HIGH, FindingCategory.SCOPE, 0.8,
         "Senior titles need senior evidence.", check_senior_title_with_junior_evidence),
    Rule("tech_041", "Junior Title Senior Claims", "seniority_alignment",
         FindingTier.MEDIUM, FindingCategory.SCOPE, 0.5,
         "Junior titles shouldn't have senior claims.", check_junior_title_with_senior_claims),
    Rule("tech_042", "Leadership Evidence", "seniority_alignment",
         FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
         "Senior roles need leadership evidence.", check_leadership_evidence_for_senior),
    Rule("tech_043", "System Design Evidence", "seniority_alignment",
         FindingTier.MEDIUM, FindingCategory.SIGNAL, 0.4,
         "Senior roles need design evidence.", check_system_design_evidence_for_senior),

    # Technical Plausibility
    Rule("tech_050", "Implausible Metrics", "technical_plausibility",
         FindingTier.MEDIUM, FindingCategory.METRIC, 0.5,
         "Metrics should be plausible.", check_implausible_metrics),
    Rule("tech_051", "Scale Without Infra", "technical_plausibility",
         FindingTier.HIGH, FindingCategory.SCOPE, 0.7,
         "Scale claims need infrastructure details.", check_overscaled_claims),
    Rule("tech_052", "Unlisted Tech", "technical_plausibility",
         FindingTier.LOW, FindingCategory.SCOPE, 0.3,
         "Bullets and skills should be consistent.", check_contradictory_tech_claims),
    Rule("tech_053", "Technical Depth", "technical_plausibility",
         FindingTier.MEDIUM, FindingCategory.SCOPE, 0.4,
         "Bullets should have technical depth.", check_missing_technical_depth),
]
