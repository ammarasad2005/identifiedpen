"""ATS Auditor Agent.

Evaluates a parsed ResumeObject against modern ATS screening standards
and produces an ATSAuditReport with an overall score, dimension subscores,
confidence, and structured findings.

Usage:
    from identifiedpen.agents.auditor.ats_auditor import ATSAuditorAgent

    agent = ATSAuditorAgent()
    report = agent.audit(resume)
    print(report.overall_score)  # 0-100
"""

from .agent import ATSAuditorAgent
from .models import ATSAuditReport, ATSSubScore

__all__ = ["ATSAuditorAgent", "ATSAuditReport", "ATSSubScore"]
