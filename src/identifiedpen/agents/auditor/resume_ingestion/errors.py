"""Custom exceptions for the resume ingestion pipeline.

These exceptions are caught internally by ResumeIngestionAgent and converted
to structural_status values (DEGRADED or FAILED). They never propagate
to the caller — the agent always returns a ResumeObject.
"""

from __future__ import annotations


class IngestionError(Exception):
    """Base exception for all ingestion errors."""


class ExtractionError(IngestionError):
    """Raised when text extraction from the file fails.

    Causes: file not found, unsupported format, corrupted file,
    image-based PDF with no extractable text.
    Results in: structural_status = FAILED
    """


class ParseError(IngestionError):
    """Raised when text was extracted but parsing fails.

    Causes: section detection failure, malformed content.
    Results in: structural_status = DEGRADED (text is available
    but structured data may be incomplete)
    """


class UnsupportedFormatError(ExtractionError):
    """Raised when the file format is not supported.

    Supported formats: .pdf, .docx, .txt
    """


class EmptyFileError(ExtractionError):
    """Raised when the file contains no extractable content."""
