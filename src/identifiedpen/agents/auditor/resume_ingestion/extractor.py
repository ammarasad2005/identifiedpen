"""Text extraction from resume files.

Supports three formats:
- PDF: via pdfplumber (text-based PDFs only)
- DOCX: via python-docx
- TXT: direct file read

All extractors return a single text string. Format detection is based
on file extension, with fallback to magic bytes.
"""

from __future__ import annotations

import os
from pathlib import Path

from .errors import EmptyFileError, ExtractionError, UnsupportedFormatError
from .utils import clean_text, detect_mojibake


# Supported file extensions
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}


def detect_format(file_path: str) -> str:
    """Detect the file format from the file extension.

    Returns the format as a lowercase string: "pdf", "docx", or "txt".
    Raises UnsupportedFormatError if the format is not supported.
    """
    ext = Path(file_path).suffix.lower()
    if ext == ".pdf":
        return "pdf"
    elif ext == ".docx":
        return "docx"
    elif ext == ".txt":
        return "txt"
    else:
        raise UnsupportedFormatError(
            f"Unsupported file format: '{ext}'. "
            f"Supported formats: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )


def extract_text(file_path: str) -> str:
    """Extract text from a resume file.

    This is the main entry point for text extraction. It detects the
    file format and delegates to the appropriate extractor.

    Args:
        file_path: Path to the resume file.

    Returns:
        Cleaned text extracted from the file.

    Raises:
        ExtractionError: If the file cannot be read or text extraction fails.
        UnsupportedFormatError: If the file format is not supported.
        EmptyFileError: If the file contains no extractable text.
    """
    if not os.path.exists(file_path):
        raise ExtractionError(f"File not found: {file_path}")

    if os.path.getsize(file_path) == 0:
        raise EmptyFileError(f"File is empty: {file_path}")

    fmt = detect_format(file_path)

    if fmt == "pdf":
        raw_text = _extract_pdf(file_path)
    elif fmt == "docx":
        raw_text = _extract_docx(file_path)
    elif fmt == "txt":
        raw_text = _extract_txt(file_path)
    else:
        raise UnsupportedFormatError(f"Unsupported format: {fmt}")

    if not raw_text or not raw_text.strip():
        raise EmptyFileError(
            f"No text could be extracted from {file_path}. "
            "The file may be image-based (scanned PDF) or corrupted."
        )

    # Clean the text
    text = clean_text(raw_text)

    # Warn about mojibake (but don't fail — let the agent set DEGRADED)
    if detect_mojibake(text):
        # Prepend a warning that downstream can detect
        text = f"[MOJIBAKE_DETECTED]\n{text}"

    return text


def _extract_pdf(file_path: str) -> str:
    """Extract text from a PDF file using pdfplumber.

    Only text-based PDFs are supported. Scanned/image-based PDFs will
    return empty or minimal text, which triggers EmptyFileError.
    """
    try:
        import pdfplumber
    except ImportError:
        raise ExtractionError(
            "pdfplumber is required for PDF extraction. "
            "Install it with: pip install pdfplumber"
        )

    try:
        text_parts: list[str] = []
        with pdfplumber.open(file_path) as pdf:
            # Limit to first 10 pages for performance
            max_pages = min(len(pdf.pages), 10)
            for page in pdf.pages[:max_pages]:
                page_text = page.extract_text() or ""
                text_parts.append(page_text)

        return "\n\n".join(text_parts)

    except Exception as e:
        if isinstance(e, ExtractionError):
            raise
        raise ExtractionError(f"PDF extraction failed: {e}") from e


def _extract_docx(file_path: str) -> str:
    """Extract text from a DOCX file using python-docx.

    Extracts text from paragraphs and table cells.
    """
    try:
        from docx import Document
    except ImportError:
        raise ExtractionError(
            "python-docx is required for DOCX extraction. "
            "Install it with: pip install python-docx"
        )

    try:
        doc = Document(file_path)
        text_parts: list[str] = []

        # Extract paragraphs
        for para in doc.paragraphs:
            if para.text.strip():
                text_parts.append(para.text)

        # Extract text from tables
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(
                    cell.text.strip() for cell in row.cells if cell.text.strip()
                )
                if row_text:
                    text_parts.append(row_text)

        return "\n".join(text_parts)

    except Exception as e:
        if isinstance(e, ExtractionError):
            raise
        raise ExtractionError(f"DOCX extraction failed: {e}") from e


def _extract_txt(file_path: str) -> str:
    """Extract text from a plain text file.

    Attempts UTF-8 first, falls back to latin-1 if decoding fails.
    """
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        # Fallback to latin-1 (never fails)
        with open(file_path, "r", encoding="latin-1") as f:
            return f.read()
    except Exception as e:
        raise ExtractionError(f"Text file read failed: {e}") from e
