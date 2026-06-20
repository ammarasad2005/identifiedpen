"""Content parsers for resume sections.

Each parser takes raw text from a section and returns structured data
that the agent assembles into a ResumeObject. Parsers are independent
of each other and of the section detector — they just take text and
return parsed structures.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from identifiedpen.schemas import (
    Bullet,
    ContactBlock,
    EducationEntry,
    ProjectEntry,
    CertEntry,
    Role,
    SkillsSection,
)

from .utils import (
    extract_date_range,
    is_bullet_line,
    normalize_date,
    strip_bullet_prefix,
)


# ---------------------------------------------------------------------------
# Contact Parser
# ---------------------------------------------------------------------------

# Regex patterns for contact information
EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_PATTERN = re.compile(
    r"(?:\+?1[-.\s]?)?\(?(\d{3})\)?[-.\s]?(\d{3})[-.\s]?(\d{4})"
)
LINKEDIN_PATTERN = re.compile(
    r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w-]+",
    re.IGNORECASE,
)
GITHUB_PATTERN = re.compile(
    r"(?:https?://)?(?:www\.)?github\.com/[\w-]+",
    re.IGNORECASE,
)
WEBSITE_PATTERN = re.compile(
    r"https?://(?:www\.)?[\w\.-]+\.\w{2,}(?:/[\w\.-]*)?",
    re.IGNORECASE,
)
# Location: "City, ST" or "City, Country" or "City, State"
LOCATION_PATTERN = re.compile(
    r"([A-Z][a-zA-Z\s]+),\s*([A-Z]{2}|[A-Z][a-z]+)"
)


def parse_contact(header_text: str) -> ContactBlock:
    """Parse contact information from the resume header text.

    The header is the text before the first section heading.
    Extracts: name, email, phone, location, LinkedIn, GitHub, website.

    If email is not found, defaults to "unknown@email.com" to satisfy
    the ResumeObject contract (email is required).
    """
    lines = [line.strip() for line in header_text.split("\n") if line.strip()]

    # Name is typically the first non-empty line
    name = lines[0] if lines else "Unknown"

    # Clean up name (remove trailing titles, etc.)
    name = re.sub(r"\s+", " ", name).strip()

    # Join all header text for regex searches
    full_text = header_text

    # Email
    email_match = EMAIL_PATTERN.search(full_text)
    email = email_match.group() if email_match else "unknown@email.com"

    # Phone
    phone_match = PHONE_PATTERN.search(full_text)
    phone = phone_match.group() if phone_match else None

    # LinkedIn
    linkedin_match = LINKEDIN_PATTERN.search(full_text)
    linkedin_url = linkedin_match.group() if linkedin_match else None

    # GitHub
    github_match = GITHUB_PATTERN.search(full_text)
    github_url = github_match.group() if github_match else None

    # Website (exclude LinkedIn and GitHub which were already captured)
    website_url = None
    for match in WEBSITE_PATTERN.finditer(full_text):
        url = match.group()
        if "linkedin.com" not in url.lower() and "github.com" not in url.lower():
            website_url = url
            break

    # Location (search line by line for City, ST pattern)
    location = None
    for line in lines:
        loc_match = LOCATION_PATTERN.search(line)
        if loc_match:
            location = loc_match.group()
            break

    return ContactBlock(
        name=name,
        email=email,
        phone=phone,
        location=location,
        linkedin_url=linkedin_url,
        github_url=github_url,
        website_url=website_url,
    )


# ---------------------------------------------------------------------------
# Experience Parser
# ---------------------------------------------------------------------------

@dataclass
class ParsedRole:
    """Intermediate representation of a parsed role before assembly."""

    title: str = ""
    company: str = ""
    start_date: str = ""
    end_date: str = ""
    location: Optional[str] = None
    bullet_texts: list[str] = field(default_factory=list)
    raw_text: str = ""


# Date range pattern within a line
DATE_RANGE_PATTERN = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}"
    r"|\d{1,2}[/.]\d{4}"
    r"|\d{4})"
    r"\s*(?:[-–—]|to|until)\s*"
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}"
    r"|\d{1,2}[/.]\d{4}"
    r"|\d{4}"
    r"|present|current|now)",
    re.IGNORECASE,
)

# Also match single dates (no range)
SINGLE_DATE_PATTERN = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}"
    r"|\d{1,2}[/.]\d{4}"
    r"|\d{4})",
    re.IGNORECASE,
)


def parse_experience(experience_text: str) -> list[ParsedRole]:
    """Parse the Experience section text into a list of roles.

    Algorithm:
    1. Split text into lines
    2. Identify "role header" lines (lines containing date patterns)
    3. Group lines between headers into role blocks
    4. Within each block, separate header info from bullets
    5. Parse title, company, dates from the header line

    If no date patterns are found, attempt to parse the entire section
    as a single role with all non-bullet lines as header and bullet lines
    as bullets.
    """
    if not experience_text or not experience_text.strip():
        return []

    lines = experience_text.split("\n")
    lines = [line.rstrip() for line in lines]

    # Find lines that look like role headers (contain date patterns)
    header_line_indices: list[int] = []

    for i, line in enumerate(lines):
        if not line.strip():
            continue
        if DATE_RANGE_PATTERN.search(line) or (
            SINGLE_DATE_PATTERN.search(line) and not is_bullet_line(line)
        ):
            # Check if this line also has text (not just a date)
            non_date_text = DATE_RANGE_PATTERN.sub("", line)
            non_date_text = SINGLE_DATE_PATTERN.sub("", non_date_text)
            non_date_text = re.sub(r"[-–—|]", "", non_date_text).strip()
            if non_date_text:
                header_line_indices.append(i)

    # If no header lines found, try to parse as single role
    if not header_line_indices:
        return _parse_single_role(lines)

    # Group lines into role blocks
    roles: list[ParsedRole] = []

    for block_idx, start_idx in enumerate(header_line_indices):
        # End of this block is the start of the next, or end of lines
        if block_idx + 1 < len(header_line_indices):
            end_idx = header_line_indices[block_idx + 1]
        else:
            end_idx = len(lines)

        # The header line may be the line at start_idx, or start_idx-1
        # (if the title is on a separate line from the dates)
        header_lines: list[str] = []
        bullet_lines: list[str] = []

        # Check if the line before start_idx is a title line (not a bullet, not empty)
        if start_idx > 0:
            prev_line = lines[start_idx - 1].strip()
            if prev_line and not is_bullet_line(lines[start_idx - 1]):
                # Check if it's within the current block (not part of previous role's bullets)
                if block_idx == 0 or start_idx - 1 >= header_line_indices[block_idx - 1]:
                    header_lines.append(lines[start_idx - 1])

        # Add the date line itself as a header line
        header_lines.append(lines[start_idx])

        # Process remaining lines in the block
        for j in range(start_idx + 1, end_idx):
            line = lines[j]
            if not line.strip():
                continue
            if is_bullet_line(line):
                bullet_lines.append(strip_bullet_prefix(line))
            elif not header_lines or _looks_like_header_continuation(line, header_lines):
                # Non-bullet, non-empty line right after header → could be title/company
                if len(header_lines) < 3:  # Max 3 header lines
                    header_lines.append(line)
                else:
                    bullet_lines.append(line.strip())
            else:
                bullet_lines.append(line.strip())

        # Parse the header lines into title, company, dates
        role = _parse_role_header(header_lines)
        role.bullet_texts = bullet_lines
        role.raw_text = "\n".join(lines[start_idx:end_idx])

        if role.title or role.company:
            roles.append(role)

    return roles


def _looks_like_header_continuation(line: str, existing_headers: list[str]) -> bool:
    """Check if a non-bullet line looks like it's part of the role header
    (title, company) rather than a bullet without a bullet prefix.
    """
    line = line.strip()
    # If the line is short and doesn't end with a period, it's likely a header
    if len(line) < 80 and not line.endswith("."):
        return True
    # If it contains a pipe or comma separation (Title | Company | Location)
    if "|" in line or line.count(",") >= 2:
        return True
    return False


def _parse_role_header(header_lines: list[str]) -> ParsedRole:
    """Parse header lines into a ParsedRole with title, company, dates.

    Header lines may contain:
    - "Senior Software Engineer | Stripe | San Francisco, CA | Mar 2022 - Present"
    - Or split across multiple lines:
      "Senior Software Engineer"
      "Stripe | San Francisco, CA | Mar 2022 - Present"
    """
    role = ParsedRole()
    combined = " | ".join(h.strip() for h in header_lines if h.strip())

    # Extract date range
    date_match = DATE_RANGE_PATTERN.search(combined)
    if date_match:
        role.start_date = normalize_date(date_match.group(1))
        role.end_date = normalize_date(date_match.group(2))
    else:
        single_match = SINGLE_DATE_PATTERN.search(combined)
        if single_match:
            role.start_date = normalize_date(single_match.group(1))
            role.end_date = "present"

    # Remove dates from the combined text to get title/company
    text_without_dates = DATE_RANGE_PATTERN.sub("", combined)
    text_without_dates = SINGLE_DATE_PATTERN.sub("", text_without_dates)
    text_without_dates = re.sub(r"\s*[-–—|]\s*", " | ", text_without_dates)
    text_without_dates = re.sub(r"\s+", " ", text_without_dates).strip(" |")

    # Split by pipe to get title, company, location
    parts = [p.strip() for p in text_without_dates.split("|") if p.strip()]

    if len(parts) >= 1:
        role.title = parts[0]
    if len(parts) >= 2:
        role.company = parts[1]
    if len(parts) >= 3:
        role.location = parts[2]

    return role


def _parse_single_role(lines: list[str]) -> list[ParsedRole]:
    """Parse lines as a single role when no date patterns are found.

    Treats the first non-bullet line as the title, and all bullet lines
    as bullets.
    """
    role = ParsedRole()
    bullets: list[str] = []

    for line in lines:
        if not line.strip():
            continue
        if is_bullet_line(line):
            bullets.append(strip_bullet_prefix(line))
        elif not role.title:
            role.title = line.strip()
        elif not role.company:
            role.company = line.strip()

    role.bullet_texts = bullets
    role.raw_text = "\n".join(lines)

    if role.title or bullets:
        return [role]
    return []


def parsed_roles_to_roles(parsed: list[ParsedRole]) -> list[Role]:
    """Convert intermediate ParsedRole objects to contract Role objects."""
    roles: list[Role] = []
    for i, pr in enumerate(parsed):
        bullets = [
            Bullet(bullet_index=j, text=bt)
            for j, bt in enumerate(pr.bullet_texts)
        ]
        roles.append(
            Role(
                role_index=i,
                title=pr.title or "Unknown Title",
                company=pr.company or "Unknown Company",
                start_date=pr.start_date or "Unknown",
                end_date=pr.end_date or "Unknown",
                location=pr.location,
                bullets=bullets,
            )
        )
    return roles


# ---------------------------------------------------------------------------
# Education Parser
# ---------------------------------------------------------------------------

def parse_education(education_text: str) -> list[EducationEntry]:
    """Parse the Education section text into a list of education entries.

    Education entries typically have:
    - Institution name
    - Degree (e.g., "B.S. in Computer Science")
    - Graduation date (e.g., "2022" or "May 2022")

    Entries are separated by blank lines or by lines containing degree keywords.
    """
    if not education_text or not education_text.strip():
        return []

    entries: list[EducationEntry] = []
    lines = education_text.split("\n")
    current_lines: list[str] = []

    for line in lines:
        if not line.strip():
            if current_lines:
                entry = _parse_education_entry(current_lines)
                if entry:
                    entries.append(entry)
                current_lines = []
        else:
            current_lines.append(line.strip())

    # Don't forget the last entry
    if current_lines:
        entry = _parse_education_entry(current_lines)
        if entry:
            entries.append(entry)

    return entries


def _parse_education_entry(lines: list[str]) -> EducationEntry | None:
    """Parse a single education entry from its lines."""
    if not lines:
        return None

    combined = " ".join(lines)

    # Try to find degree
    degree_patterns = [
        r"(Ph\.?D\.?)",
        r"(M\.?S\.?|M\.?A\.?|M\.?B\.?A\.?|Master(?:'s)?)",
        r"(B\.?S\.?|B\.?A\.?|B\.?Eng\.?|Bachelor(?:'s)?)",
        r"(Associate(?:'s)?)",
    ]

    degree = None
    field = None
    for pattern in degree_patterns:
        match = re.search(pattern, combined, re.IGNORECASE)
        if match:
            degree = match.group(1)
            # Try to find field of study after degree
            after_degree = combined[match.end():].strip()
            field_match = re.match(r"^(?:in|of)?\s+([A-Z][a-zA-Z\s]+?)(?:,|\d|$)", after_degree)
            if field_match:
                field = field_match.group(1).strip()
            break

    # Try to find graduation date
    date_match = SINGLE_DATE_PATTERN.search(combined)
    end_date = normalize_date(date_match.group(1)) if date_match else None

    # Institution is typically the first line (or the line without degree/date)
    institution = lines[0]

    # If the first line contains degree info, try to find institution elsewhere
    if any(re.search(p, institution, re.IGNORECASE) for p in degree_patterns):
        for line in lines[1:]:
            if not re.search(r"\d{4}", line) and not any(
                re.search(p, line, re.IGNORECASE) for p in degree_patterns
            ):
                institution = line
                break

    # Clean up institution
    institution = re.sub(r"\s*\|.*$", "", institution).strip()
    if not institution:
        return None

    return EducationEntry(
        institution=institution,
        degree=degree or "Degree",
        field=field,
        end_date=end_date,
    )


# ---------------------------------------------------------------------------
# Skills Parser
# ---------------------------------------------------------------------------

# Pattern for grouped skills: "Category: item1, item2, item3"
GROUPED_SKILLS_PATTERN = re.compile(
    r"^([A-Za-z][A-Za-z\s/]+?):\s*(.+)$"
)


def parse_skills(skills_text: str) -> SkillsSection | None:
    """Parse the Skills section text into a SkillsSection.

    Detects whether skills are grouped (by category headers) or flat
    (comma-separated or bullet list).

    Grouped example:
        Languages: Go, Python, TypeScript
        Infrastructure: Kubernetes, AWS, Terraform

    Flat example:
        Go, Python, TypeScript, Kubernetes, AWS, Terraform
    """
    if not skills_text or not skills_text.strip():
        return None

    lines = [line.strip() for line in skills_text.split("\n") if line.strip()]

    # Check if any lines match the grouped pattern
    grouped: dict[str, list[str]] = {}
    flat_items: list[str] = []

    for line in lines:
        # Skip bullet prefixes
        clean_line = strip_bullet_prefix(line) if is_bullet_line(line) else line

        match = GROUPED_SKILLS_PATTERN.match(clean_line)
        if match:
            category = match.group(1).strip()
            items_str = match.group(2).strip()
            items = [s.strip() for s in re.split(r"[,;|]", items_str) if s.strip()]
            grouped[category] = items
        else:
            # Flat item(s)
            items = [s.strip() for s in re.split(r"[,;|]", clean_line) if s.strip()]
            flat_items.extend(items)

    if grouped:
        return SkillsSection(grouped=grouped, flat=None)
    elif flat_items:
        return SkillsSection(grouped=None, flat=flat_items)
    else:
        return None


# ---------------------------------------------------------------------------
# Projects Parser
# ---------------------------------------------------------------------------

def parse_projects(projects_text: str) -> list[ProjectEntry] | None:
    """Parse the Projects section into a list of project entries.

    Projects are typically separated by blank lines or by lines that
    look like project names (short, non-bullet lines).
    """
    if not projects_text or not projects_text.strip():
        return None

    entries: list[ProjectEntry] = []
    lines = projects_text.split("\n")
    current_lines: list[str] = []

    for line in lines:
        if not line.strip():
            if current_lines:
                entry = _parse_project_entry(current_lines)
                if entry:
                    entries.append(entry)
                current_lines = []
        else:
            current_lines.append(line.strip())

    if current_lines:
        entry = _parse_project_entry(current_lines)
        if entry:
            entries.append(entry)

    return entries if entries else None


def _parse_project_entry(lines: list[str]) -> ProjectEntry | None:
    """Parse a single project entry."""
    if not lines:
        return None

    name = lines[0]
    description_parts: list[str] = []
    url = None
    technologies: list[str] = []

    for line in lines[1:]:
        # Check for URL
        url_match = WEBSITE_PATTERN.search(line) or GITHUB_PATTERN.search(line)
        if url_match and not url:
            url = url_match.group()

        # Check for technologies
        if "tech" in line.lower() or "stack" in line.lower():
            tech_part = line.split(":", 1)[-1] if ":" in line else line
            technologies = [t.strip() for t in re.split(r"[,;|]", tech_part) if t.strip()]
        else:
            clean = strip_bullet_prefix(line) if is_bullet_line(line) else line
            if clean:
                description_parts.append(clean)

    return ProjectEntry(
        name=name,
        description=" ".join(description_parts) if description_parts else "",
        url=url,
        technologies=technologies if technologies else None,
    )


# ---------------------------------------------------------------------------
# Certifications Parser
# ---------------------------------------------------------------------------

def parse_certifications(certs_text: str) -> list[CertEntry] | None:
    """Parse the Certifications section into a list of cert entries."""
    if not certs_text or not certs_text.strip():
        return None

    entries: list[CertEntry] = []
    lines = [line.strip() for line in certs_text.split("\n") if line.strip()]

    for line in lines:
        clean = strip_bullet_prefix(line) if is_bullet_line(line) else line

        # Try to find a date
        date_match = SINGLE_DATE_PATTERN.search(clean)
        cert_date = normalize_date(date_match.group(1)) if date_match else None

        # Remove date from text
        text_without_date = SINGLE_DATE_PATTERN.sub("", clean).strip(" |,-")

        # Try to split name and issuer (often "Name - Issuer" or "Name | Issuer")
        parts = re.split(r"\s*[-–—|]\s*", text_without_date, maxsplit=1)

        name = parts[0].strip() if parts else text_without_date
        issuer = parts[1].strip() if len(parts) > 1 else None

        if name:
            entries.append(CertEntry(name=name, issuer=issuer, date=cert_date))

    return entries if entries else None
