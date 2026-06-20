"""Utility functions for the resume ingestion pipeline.

These functions are pure (no side effects, no I/O) and are shared
across the extractor, section detector, and parsers.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime, timezone


# ---------------------------------------------------------------------------
# ID Generation
# ---------------------------------------------------------------------------

def generate_resume_id(file_path: str) -> str:
    """Generate a unique resume ID from the file path and current timestamp.

    Format: res_YYYYMMDD_HHMMSS_xxxxxx (timestamp + 6-char hash)
    """
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    file_hash = hashlib.md5(file_path.encode()).hexdigest()[:6]
    return f"res_{timestamp}_{file_hash}"


def generate_timestamp() -> str:
    """Generate an ISO 8601 UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Text Cleaning
# ---------------------------------------------------------------------------

def clean_text(text: str) -> str:
    """Clean extracted text for consistent parsing.

    - Normalizes Unicode (NFKC)
    - Replaces smart quotes with straight quotes
    - Normalizes whitespace (tabs → spaces, multiple spaces → single)
    - Strips trailing whitespace per line
    - Removes zero-width characters
    - Normalizes line endings to \n
    """
    if not text:
        return ""

    # Normalize Unicode
    text = unicodedata.normalize("NFKC", text)

    # Replace smart quotes
    text = text.replace("\u2018", "'").replace("\u2019", "'")
    text = text.replace("\u201c", '"').replace("\u201d", '"')

    # Remove zero-width characters
    text = text.replace("\u200b", "").replace("\u200c", "")
    text = text.replace("\u200d", "").replace("\ufeff", "")

    # Normalize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # Replace tabs with spaces
    text = text.replace("\t", "    ")

    # Strip trailing whitespace per line
    lines = [line.rstrip() for line in text.split("\n")]
    text = "\n".join(lines)

    # Collapse multiple blank lines into max 2
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def detect_mojibake(text: str) -> bool:
    """Check if text contains replacement characters or common mojibake patterns.

    Returns True if mojibake is detected, indicating encoding issues.
    """
    if not text:
        return False

    # Check for Unicode replacement character
    if "\ufffd" in text:
        return True

    # Check for common mojibake patterns (UTF-8 decoded as latin-1)
    mojibake_patterns = [
        "Ã¤", "Ã¶", "Ã¼", "ÃŸ",  # German umlauts
        "Ã©", "Ã¨", "Ãª",        # French accents
        "Ã±",                    # Spanish ñ
        "â€™", "â€œ", "â€\x9d", # Smart quotes
    ]
    return any(pattern in text for pattern in mojibake_patterns)


# ---------------------------------------------------------------------------
# Bullet Detection
# ---------------------------------------------------------------------------

BULLET_CHARS = {"-", "•", "●", "◦", "▪", "‣", "⁃", "○", "■", "◆", "»", ">"}

BULLET_PATTERN = re.compile(
    r"^\s*(?:[-•●◦▪‣⁃○■◆»>]|[a-zA-Z0-9]+[.)])\s+"
)


def is_bullet_line(line: str) -> bool:
    """Check if a line is a bullet point.

    A bullet line starts with a bullet character (-, •, *, etc.)
    or a numbered/lettered prefix (1., a), etc.) followed by content.
    """
    if not line or not line.strip():
        return False
    return bool(BULLET_PATTERN.match(line))


def strip_bullet_prefix(line: str) -> str:
    """Remove the bullet prefix from a line, returning just the content."""
    return BULLET_PATTERN.sub("", line).strip()


# ---------------------------------------------------------------------------
# Date Normalization
# ---------------------------------------------------------------------------

MONTH_MAP = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04",
    "may": "05", "jun": "06", "jul": "07", "aug": "08",
    "sep": "09", "oct": "10", "nov": "11", "dec": "12",
    "january": "01", "february": "02", "march": "03", "april": "04",
    "june": "06", "july": "07", "august": "08",
    "september": "09", "october": "10", "november": "11", "december": "12",
}

# Date patterns: "Jan 2022", "January 2022", "01/2022", "2022-01", "2022"
DATE_PATTERN = re.compile(
    r"(?:(\d{1,2})[/.])?\s*"
    r"(?:(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
    r"[a-z]*\.?)?\s*"
    r"(\d{4})",
    re.IGNORECASE,
)

# Present/current patterns
PRESENT_PATTERN = re.compile(r"\b(present|current|now|today)\b", re.IGNORECASE)


def normalize_date(date_str: str) -> str:
    """Normalize a date string to YYYY-MM format.

    Handles:
    - "Jan 2022" → "2022-01"
    - "January 2022" → "2022-01"
    - "01/2022" → "2022-01"
    - "2022-01" → "2022-01"
    - "2022" → "2022"
    - "Present" → "present"
    - "Current" → "present"

    Returns empty string if the input cannot be parsed.
    """
    if not date_str or not date_str.strip():
        return ""

    date_str = date_str.strip()

    # Check for present/current
    if PRESENT_PATTERN.search(date_str):
        return "present"

    # Try to match the date pattern
    match = DATE_PATTERN.search(date_str)
    if not match:
        return ""

    month_num, month_name, year = match.groups()

    if month_name:
        month = MONTH_MAP.get(month_name.lower(), "")
    elif month_num:
        month = month_num.zfill(2)
    else:
        month = ""

    if not year:
        return ""

    if month:
        return f"{year}-{month}"
    return year


def extract_date_range(text: str) -> tuple[str, str] | None:
    """Extract a date range from text (e.g., "Jan 2022 - Present").

    Returns (start_date, end_date) normalized to YYYY-MM, or None if no
    date range is found.
    """
    if not text:
        return None

    # Split on common range separators
    parts = re.split(r"\s*(?:[-–—]|to|until)\s*", text, maxsplit=1)

    if len(parts) == 2:
        start = normalize_date(parts[0])
        end = normalize_date(parts[1])
        if start or end:
            return (start, end)

    # Try single date
    single = normalize_date(text)
    if single:
        return (single, "")

    return None
