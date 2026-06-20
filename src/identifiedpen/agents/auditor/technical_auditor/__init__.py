"""Technical Auditor Agent.

Evaluates the technical credibility of a candidate's resume — whether
technologies listed are supported by evidence, whether experience claims
are believable, whether seniority is justified, and whether project scope
is realistic.

Usage:
    from identifiedpen.agents.auditor.technical_auditor import TechnicalAuditorAgent

    agent = TechnicalAuditorAgent()
    report = agent.audit(resume)
    print(report.overall_score)
"""

from .agent import TechnicalAuditorAgent
from .models import TechnicalAuditReport, TechnicalSubScore

__all__ = ["TechnicalAuditorAgent", "TechnicalAuditReport", "TechnicalSubScore"]
