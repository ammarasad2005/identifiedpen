"""Red Team Auditor Agent.

The final validation layer. Does NOT audit the resume directly.
Audits the findings produced by ATS, Technical, and Recruiter Auditors.
Detects contradictions, duplicates, unsupported claims, hallucinations,
confidence mismatches, and scoring inconsistencies.

Usage:
    from identifiedpen.agents.auditor.red_team_auditor import RedTeamAuditorAgent

    agent = RedTeamAuditorAgent()
    report = agent.audit(ats_report, tech_report, rec_report, resume)
    print(report.overall_score)  # Audit quality score (higher = better)
"""

from .agent import RedTeamAuditorAgent
from .models import RedTeamAuditReport, RedTeamSubScore, RedTeamInput

__all__ = [
    "RedTeamAuditorAgent",
    "RedTeamAuditReport",
    "RedTeamSubScore",
    "RedTeamInput",
]
