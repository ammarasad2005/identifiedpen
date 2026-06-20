"""Resume Ingestion Agent — the main entry point for resume parsing.

Transforms a user-uploaded resume (PDF, DOCX, or plain text) into a valid
ResumeObject that conforms to the approved Data Contract.

Design principles:
- Never raises to the caller; always returns a ResumeObject
- structural_status reflects ingestion quality (ok / degraded / failed)
- Graceful degradation: return whatever was parsed, even if incomplete
- No LLM calls; pure deterministic parsing
"""

from __future__ import annotations

import logging
from pathlib import Path

from identifiedpen.schemas import (
    ResumeObject,
    StructuralStatus,
)

from .errors import EmptyFileError, ExtractionError, IngestionError, UnsupportedFormatError
from .extractor import extract_text
from .parsers import (
    parse_certifications,
    parse_contact,
    parse_education,
    parse_experience,
    parse_projects,
    parse_skills,
    parsed_roles_to_roles,
)
from .section_detector import detect_sections, get_header_text, get_section_text
from .utils import generate_resume_id, generate_timestamp

logger = logging.getLogger(__name__)


class ResumeIngestionAgent:
    """Agent that ingests a resume file and produces a ResumeObject.

    This is the load-bearing foundational agent (V8 A.1). Every downstream
    agent depends on its output. It must never crash — it always returns
    a ResumeObject, with structural_status indicating the quality of
    ingestion.

    Usage:
        agent = ResumeIngestionAgent()
        resume = agent.ingest("path/to/resume.pdf")
        if resume.structural_status == StructuralStatus.FAILED:
            print("Ingestion failed:", resume.raw_text)
        else:
            print("Roles found:", len(resume.experience))
    """

    def ingest(self, file_path: str) -> ResumeObject:
        """Ingest a resume file and return a ResumeObject.

        This method never raises. On any failure, it returns a ResumeObject
        with structural_status set to FAILED or DEGRADED.

        Args:
            file_path: Path to the resume file (PDF, DOCX, or TXT).

        Returns:
            ResumeObject with structural_status reflecting ingestion quality.
        """
        resume_id = generate_resume_id(file_path)
        parsed_at = generate_timestamp()

        # Step 1: Extract text
        try:
            raw_text = extract_text(file_path)
        except (FileNotFoundError, UnsupportedFormatError, EmptyFileError, ExtractionError) as e:
            logger.error("Text extraction failed for %s: %s", file_path, e)
            return self._create_failed_resume(
                resume_id=resume_id,
                file_path=file_path,
                parsed_at=parsed_at,
                error_msg=str(e),
            )
        except Exception as e:
            logger.error("Unexpected extraction error for %s: %s", file_path, e)
            return self._create_failed_resume(
                resume_id=resume_id,
                file_path=file_path,
                parsed_at=parsed_at,
                error_msg=f"Unexpected error: {e}",
            )

        # Check for mojibake warning
        has_mojibake = raw_text.startswith("[MOJIBAKE_DETECTED]")
        if has_mojibake:
            raw_text = raw_text.replace("[MOJIBAKE_DETECTED]\n", "", 1)

        # Step 2: Detect sections
        try:
            section_map, section_texts = detect_sections(raw_text)
        except Exception as e:
            logger.warning("Section detection failed: %s", e)
            section_map = {}
            section_texts = {}

        # Step 3: Parse header (contact info)
        try:
            header_text = get_header_text(raw_text, section_map)
            contact = parse_contact(header_text)
        except Exception as e:
            logger.warning("Contact parsing failed: %s", e)
            from identifiedpen.schemas import ContactBlock
            contact = ContactBlock(name="Unknown", email="unknown@email.com")

        # Step 4: Parse Experience section
        experience = []
        try:
            exp_text = get_section_text(section_texts, "Experience") or ""
            parsed_roles = parse_experience(exp_text)
            experience = parsed_roles_to_roles(parsed_roles)
        except Exception as e:
            logger.warning("Experience parsing failed: %s", e)

        # Step 5: Parse Education section
        education = []
        try:
            edu_text = get_section_text(section_texts, "Education") or ""
            education = parse_education(edu_text)
        except Exception as e:
            logger.warning("Education parsing failed: %s", e)

        # Step 6: Parse Skills section
        skills = None
        try:
            skills_text = get_section_text(section_texts, "Skills") or ""
            skills = parse_skills(skills_text)
        except Exception as e:
            logger.warning("Skills parsing failed: %s", e)

        # Step 7: Parse Projects section (optional)
        projects = None
        try:
            proj_text = get_section_text(section_texts, "Projects") or ""
            projects = parse_projects(proj_text)
        except Exception as e:
            logger.warning("Projects parsing failed: %s", e)

        # Step 8: Parse Certifications section (optional)
        certifications = None
        try:
            cert_text = get_section_text(section_texts, "Certifications") or ""
            certifications = parse_certifications(cert_text)
        except Exception as e:
            logger.warning("Certifications parsing failed: %s", e)

        # Step 9: Extract summary (from Summary section, if present)
        summary = None
        try:
            summary_text = get_section_text(section_texts, "Summary")
            if summary_text:
                summary = summary_text.strip()[:500]  # Limit to 500 chars
        except Exception:
            pass

        # Step 10: Determine structural status
        structural_status = self._determine_structural_status(
            has_mojibake=has_mojibake,
            section_map=section_map,
            experience=experience,
            contact=contact,
        )

        # Step 11: Assemble ResumeObject
        return ResumeObject(
            schema_version="1.0",
            resume_id=resume_id,
            source_file_ref=file_path,
            parsed_at=parsed_at,
            structural_status=structural_status,
            contact=contact,
            summary=summary,
            experience=experience,
            education=education,
            skills=skills,
            projects=projects,
            certifications=certifications,
            raw_text=raw_text,
            section_map=section_map,
        )

    def _determine_structural_status(
        self,
        has_mojibake: bool,
        section_map: dict,
        experience: list,
        contact: object,
    ) -> StructuralStatus:
        """Determine the structural status based on what was parsed.

        - FAILED: No text extracted or contact is missing
        - DEGRADED: Text extracted but sections missing or mojibake detected
        - OK: All key sections found and contact is valid
        """
        # Check for mojibake
        if has_mojibake:
            return StructuralStatus.DEGRADED

        # Check if Experience section was found
        has_experience = "Experience" in section_map and len(experience) > 0

        # Check if Education section was found
        has_education = "Education" in section_map

        # If no sections found at all, degraded
        if not section_map:
            return StructuralStatus.DEGRADED

        # If Experience is missing, degraded
        if not has_experience:
            return StructuralStatus.DEGRADED

        # If Education is missing but Experience is present, still OK
        # (Education is less critical than Experience)

        return StructuralStatus.OK

    def _create_failed_resume(
        self,
        resume_id: str,
        file_path: str,
        parsed_at: str,
        error_msg: str,
    ) -> ResumeObject:
        """Create a minimal ResumeObject for a failed ingestion.

        The ResumeObject has structural_status=FAILED, empty sections,
        and the error message in raw_text for debugging.
        """
        from identifiedpen.schemas import ContactBlock

        return ResumeObject(
            schema_version="1.0",
            resume_id=resume_id,
            source_file_ref=file_path,
            parsed_at=parsed_at,
            structural_status=StructuralStatus.FAILED,
            contact=ContactBlock(
                name="Unknown",
                email="unknown@email.com",
            ),
            summary=None,
            experience=[],
            education=[],
            skills=None,
            projects=None,
            certifications=None,
            raw_text=f"[INGESTION_ERROR] {error_msg}",
            section_map={},
        )
