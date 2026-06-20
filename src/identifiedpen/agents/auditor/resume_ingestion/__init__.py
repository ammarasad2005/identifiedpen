"""Resume Ingestion & Parser component.

Transforms a user-uploaded resume (PDF, DOCX, or plain text) into a valid
ResumeObject that conforms to the approved Data Contract.

Usage:
    from identifiedpen.agents.auditor.resume_ingestion import ResumeIngestionAgent

    agent = ResumeIngestionAgent()
    resume = agent.ingest("path/to/resume.pdf")
    print(resume.structural_status)  # "ok" | "degraded" | "failed"
"""

from .agent import ResumeIngestionAgent

__all__ = ["ResumeIngestionAgent"]
