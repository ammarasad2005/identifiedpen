"""Audit Synthesizer Agent.

The canonical decision engine. Consumes all four audit reports and
produces a single CompositeAuditReport used by all downstream agents.

Usage:
    from identifiedpen.agents.auditor.audit_synthesizer import AuditSynthesizerAgent

    agent = AuditSynthesizerAgent()
    composite = agent.synthesize(ats_report, tech_report, rec_report, red_team_report)
"""

from .agent import AuditSynthesizerAgent
from .models import (
    CompositeAuditReport,
    CompositeFinding,
    FindingStatus,
    ConsensusLevel,
    OptimizationTask,
)

__all__ = [
    "AuditSynthesizerAgent",
    "CompositeAuditReport",
    "CompositeFinding",
    "FindingStatus",
    "ConsensusLevel",
    "OptimizationTask",
]
