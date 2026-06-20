"""Recruiter Auditor Agent.

Evaluates a resume from the perspective of a professional recruiter
conducting a first-pass screening. Determines whether the resume
communicates value clearly, whether accomplishments are compelling,
and whether the candidate appears interview-worthy.

Usage:
    from identifiedpen.agents.auditor.recruiter_auditor import RecruiterAuditorAgent

    agent = RecruiterAuditorAgent()
    report = agent.audit(resume)
    print(report.overall_score)
"""

from .agent import RecruiterAuditorAgent
from .models import RecruiterAuditReport, RecruiterSubScore

__all__ = ["RecruiterAuditorAgent", "RecruiterAuditReport", "RecruiterSubScore"]
