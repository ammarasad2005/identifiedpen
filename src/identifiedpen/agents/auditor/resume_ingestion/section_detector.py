"""Section detection for resume text.

Identifies section headings (Experience, Education, Skills, etc.) and
segments the text into named sections with character ranges for the
ResumeObject.section_map.

The detector uses a pattern-scoring system:
1. Known heading patterns (case-insensitive regex)
2. ALL CAPS short lines (< 40 chars) as candidate headings
3. Lines ending with ":" matching known section names

When no headings are found, returns an empty section_map (the agent
sets structural_status = DEGRADED).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from identifiedpen.schemas import Range


# ---------------------------------------------------------------------------
# Section heading patterns
# ---------------------------------------------------------------------------

# Each section has multiple known heading variations.
# Patterns are case-insensitive and match the heading on its own line.
SECTION_PATTERNS: dict[str, list[re.Pattern]] = {
    "Experience": [
        re.compile(r"^\s*(?:work\s+)?experience\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*professional\s+experience\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*employment\s+(?:history|experience)?\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*work\s+history\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*career\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "Education": [
        re.compile(r"^\s*education\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*academic\s+background\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*educational\s+background\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "Skills": [
        re.compile(r"^\s*(?:technical\s+)?skills\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*technical\s+skills\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*core\s+competencies\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*technologies\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*key\s+skills\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "Projects": [
        re.compile(r"^\s*projects\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*personal\s+projects\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*notable\s+projects\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*selected\s+projects\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "Certifications": [
        re.compile(r"^\s*certifications?\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*licenses?\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*certifications?\s+and\s+licenses?\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
    ],
    "Summary": [
        re.compile(r"^\s*summary\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*objective\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*profile\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*about\s+(?:me)?\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
        re.compile(r"^\s*professional\s+summary\s*:?\s*$", re.IGNORECASE | re.MULTILINE),
    ],
}

# ALL CAPS heading pattern: short line, mostly uppercase letters
CAPS_HEADING_PATTERN = re.compile(r"^[A-Z][A-Z\s&/]{2,39}$")


@dataclass
class DetectedSection:
    """A detected section with its name, text, and character range."""

    name: str
    text: str
    char_range: Range


def detect_sections(text: str) -> tuple[dict[str, Range], dict[str, str]]:
    """Detect sections in the resume text.

    Returns:
        A tuple of (section_map, section_texts) where:
        - section_map: dict mapping section name to Range (char offsets in text)
        - section_texts: dict mapping section name to the section's text content

    If no sections are found, both dicts are empty.
    """
    if not text:
        return {}, {}

    # Find all heading matches
    # Each match: (start_pos, end_pos, section_name)
    heading_matches: list[tuple[int, int, str]] = []

    for section_name, patterns in SECTION_PATTERNS.items():
        for pattern in patterns:
            for match in pattern.finditer(text):
                heading_matches.append((match.start(), match.end(), section_name))

    # Also detect ALL CAPS headings that match known section names
    for match in CAPS_HEADING_PATTERN.finditer(text):
        heading_text = match.group().strip().rstrip(":").strip().lower()

        # Map common ALL CAPS headings to section names
        caps_mapping = {
            "experience": "Experience",
            "work experience": "Experience",
            "education": "Education",
            "skills": "Skills",
            "technical skills": "Skills",
            "projects": "Projects",
            "certifications": "Certifications",
            "summary": "Summary",
            "objective": "Summary",
        }

        section_name = caps_mapping.get(heading_text)
        if section_name:
            heading_matches.append((match.start(), match.end(), section_name))

    if not heading_matches:
        return {}, {}

    # Sort by position
    heading_matches.sort(key=lambda x: x[0])

    # Deduplicate: if multiple matches for the same section at nearly the same
    # position, keep the first one
    seen_sections: set[str] = set()
    deduped_matches: list[tuple[int, int, str]] = []

    for start, end, name in heading_matches:
        if name not in seen_sections:
            deduped_matches.append((start, end, name))
            seen_sections.add(name)

    # Sort again after dedup
    deduped_matches.sort(key=lambda x: x[0])

    # Build section_map and section_texts
    section_map: dict[str, Range] = {}
    section_texts: dict[str, str] = {}

    for i, (start, end, name) in enumerate(deduped_matches):
        # Section text starts after the heading line
        content_start = end

        # Section text ends at the next heading start, or end of text
        if i + 1 < len(deduped_matches):
            content_end = deduped_matches[i + 1][0]
        else:
            content_end = len(text)

        # Extract section text
        section_text = text[content_start:content_end].strip()

        # Store in maps
        section_map[name] = Range(start=start, end=content_end)
        section_texts[name] = section_text

    return section_map, section_texts


def get_header_text(text: str, section_map: dict[str, Range]) -> str:
    """Extract the header text (before the first section heading).

    The header typically contains contact information (name, email, phone,
    LinkedIn, GitHub, location).
    """
    if not section_map:
        # No sections found — entire text is "header" (or we try to split)
        # Return first 500 chars as header
        return text[:500]

    # Find the earliest section start
    earliest_start = min(r.start for r in section_map.values())
    return text[:earliest_start].strip()


def get_section_text(
    section_texts: dict[str, str], *section_names: str
) -> str | None:
    """Get text from the first matching section.

    Tries multiple section names in order and returns the first match.
    Returns None if none of the sections are found.
    """
    for name in section_names:
        if name in section_texts:
            return section_texts[name]
    return None
