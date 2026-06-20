"""Audit Synthesizer Agent — the canonical decision engine.

Consumes all four audit reports and produces a single CompositeAuditReport.
This is the ONLY audit report that downstream optimization agents consume.

The Synthesizer does NOT audit the resume. It merges, resolves, deduplicates,
applies trust adjustments, ranks, and generates the optimization queue.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone

from identifiedpen.schemas import (
    AgentError, AgentErrorType, AgentResult, AuditFinding,
    ResumeObject, ResultType, Traceability,
)

# Import auditor reports for type hints (these are component-local models)
from identifiedpen.agents.auditor.ats_auditor.models import ATSAuditReport
from identifiedpen.agents.auditor.technical_auditor.models import TechnicalAuditReport
from identifiedpen.agents.auditor.recruiter_auditor.models import RecruiterAuditReport
from identifiedpen.agents.auditor.red_team_auditor.models import (
    RedTeamAuditReport, RedTeamInput,
)

from .models import (
    CompositeAuditReport,
    CompositeFinding,
    ConfidenceMetrics,
    ContradictionSummary,
    DuplicateGroupSummary,
    FindingStatus,
    TrustMetrics,
)
from .consensus_engine import ConsensusEngine
from .conflict_resolution import ConflictResolutionEngine
from .ranking_engine import RankingEngine
from .trust_engine import TrustEngine

logger = logging.getLogger(__name__)


class AuditSynthesizerAgent:
    """Agent that synthesizes all audit reports into a single canonical report.

    Usage:
        agent = AuditSynthesizerAgent()
        composite = agent.synthesize(ats_report, tech_report, rec_report, red_team_report, resume)
        print(composite.overall_resume_score)
        print(len(composite.optimization_queue))
    """

    def __init__(self, run_id: str = "run_synth"):
        self.run_id = run_id
        self.consensus_engine = ConsensusEngine()
        self.conflict_engine = ConflictResolutionEngine()
        self.trust_engine = TrustEngine()
        self.ranking_engine = RankingEngine()

    def synthesize(
        self,
        ats_report: ATSAuditReport,
        tech_report: TechnicalAuditReport,
        rec_report: RecruiterAuditReport,
        red_team_report: RedTeamAuditReport,
        resume: ResumeObject,
    ) -> CompositeAuditReport:
        """Synthesize all four audit reports into a CompositeAuditReport.

        Args:
            ats_report: ATS audit report.
            tech_report: Technical audit report.
            rec_report: Recruiter audit report.
            red_team_report: Red Team audit report.
            resume: The original resume (for context).

        Returns:
            CompositeAuditReport — the canonical audit report.
        """
        report_id = self._generate_report_id(resume)
        timestamp = datetime.now(timezone.utc).isoformat()

        # Collect all auditor findings
        all_auditor_findings: list[AuditFinding] = (
            list(ats_report.findings)
            + list(tech_report.findings)
            + list(rec_report.findings)
        )

        # Extract Red Team data
        red_team_findings = red_team_report.findings
        duplicate_groups = red_team_report.duplicate_groups
        contradiction_pairs = red_team_report.contradiction_pairs

        # Identify hallucinated findings (Red Team findings with rt_001 prefix)
        hallucinated_ids: set[str] = set()
        for rt_finding in red_team_findings:
            if rt_finding.finding_id.startswith("rt_001"):
                # Extract the target finding ID from the evidence
                # Format: "Finding '{target_id}' evidence not found..."
                evidence = rt_finding.evidence
                if "Finding '" in evidence and "' evidence" in evidence:
                    start = evidence.index("Finding '") + len("Finding '")
                    end = evidence.index("' evidence", start)
                    target_id = evidence[start:end]
                    hallucinated_ids.add(target_id)

        # Run conflict resolution
        conflict_result = self.conflict_engine.resolve(
            contradiction_pairs, all_auditor_findings,
        )

        # Run consensus analysis
        consensus_result = self.consensus_engine.analyze(
            all_findings=all_auditor_findings,
            red_team_findings=red_team_findings,
            duplicate_groups=duplicate_groups,
            contradiction_pairs=contradiction_pairs,
            hallucinated_finding_ids=hallucinated_ids,
        )

        # Apply conflict resolution notes to composite findings
        for composite in consensus_result.composite_findings:
            if composite.conflict_resolved and not composite.conflict_resolution_note:
                composite.conflict_resolution_note = "Conflict resolved by strict hierarchy."

        # Run trust analysis
        hallucination_count = len(hallucinated_ids)
        trust_result = self.trust_engine.compute(
            ats_confidence=ats_report.confidence,
            tech_confidence=tech_report.confidence,
            rec_confidence=rec_report.confidence,
            red_team_confidence=red_team_report.confidence,
            red_team_overall_score=red_team_report.overall_score,
            total_auditor_findings=len(all_auditor_findings),
            duplicate_count=len(duplicate_groups),
            contradiction_count=len(contradiction_pairs),
            hallucination_count=hallucination_count,
        )

        # Run ranking and queue generation
        ranking_result = self.ranking_engine.rank_and_generate_queue(
            consensus_result.composite_findings,
        )

        # Categorize findings by status
        all_composite = ranking_result.ranked_findings
        priority_findings = [
            f for f in all_composite
            if f.status in (FindingStatus.ACCEPTED, FindingStatus.ACCEPTED_WITH_WARNING)
            and f.canonical_finding.tier.value in ("Critical", "High")
        ]
        consensus_findings = [
            f for f in all_composite
            if f.consensus_level.value in ("dual_auditor", "triple_auditor", "red_team_verified")
        ]
        disputed_findings = [f for f in all_composite if f.status == FindingStatus.DISPUTED]
        rejected_findings = [f for f in all_composite if f.status == FindingStatus.REJECTED]
        deferred_findings = [f for f in all_composite if f.status == FindingStatus.DEFERRED]

        # Compute overall resume score (adjusted by Red Team integrity)
        raw_score = (ats_report.overall_score + tech_report.overall_score + rec_report.overall_score) / 3
        integrity_factor = red_team_report.overall_score / 100.0
        adjusted_score = round(raw_score * (0.7 + 0.3 * integrity_factor))

        # Generate executive summary
        summary = self._generate_summary(
            adjusted_score, all_composite, ranking_result.optimization_queue,
            trust_result, len(duplicate_groups), len(contradiction_pairs),
        )

        # Build duplicate group summaries
        dup_summaries = [
            DuplicateGroupSummary(
                group_id=dg.group_id,
                finding_ids=dg.finding_ids,
                source_auditors=dg.source_auditors,
                category=dg.category,
                resolution=dg.resolution,
            )
            for dg in duplicate_groups
        ]

        # Build contradiction summaries
        con_summaries = [
            ContradictionSummary(
                contradiction_id=cp.contradiction_id,
                finding_a_id=cp.finding_a_id,
                finding_b_id=cp.finding_b_id,
                auditor_a=cp.auditor_a,
                auditor_b=cp.auditor_b,
                contradiction_type=cp.contradiction_type,
                description=cp.description,
                resolution=conflict_result.resolution_notes.get(cp.contradiction_id, "Unresolved."),
            )
            for cp in contradiction_pairs
        ]

        return CompositeAuditReport(
            schema_version="1.0",
            report_id=report_id,
            resume_id=resume.resume_id,
            run_id=self.run_id,
            synthesized_at=timestamp,
            executive_summary=summary,
            overall_resume_score=adjusted_score,
            priority_findings=priority_findings,
            consensus_findings=consensus_findings,
            disputed_findings=disputed_findings,
            rejected_findings=rejected_findings,
            deferred_findings=deferred_findings,
            all_findings=all_composite,
            duplicate_groups=dup_summaries,
            contradictions=con_summaries,
            confidence_metrics=trust_result.confidence_metrics,
            trust_metrics=trust_result.trust_metrics,
            optimization_queue=ranking_result.optimization_queue,
            total_auditor_findings=len(all_auditor_findings),
            total_composite_findings=len(all_composite),
            total_accepted=consensus_result.total_accepted + consensus_result.total_accepted_with_warning,
            total_disputed=consensus_result.total_disputed,
            total_rejected=consensus_result.total_rejected,
            total_deferred=consensus_result.total_deferred,
        )

    def run(
        self,
        ats_report: ATSAuditReport,
        tech_report: TechnicalAuditReport,
        rec_report: RecruiterAuditReport,
        red_team_report: RedTeamAuditReport,
        resume: ResumeObject,
    ) -> AgentResult:
        """System-contract interface for orchestration."""
        try:
            composite = self.synthesize(ats_report, tech_report, rec_report, red_team_report, resume)
            return AgentResult(
                schema_version="1.0",
                agent_id="V8-SYNTH",
                run_id=self.run_id,
                result_type=ResultType.SYNTHESIS,
                synthesis_output_ref=composite.report_id,
                confidence=composite.confidence_metrics.composite_confidence,
                traceability=Traceability(
                    agent_version="synthesizer_v1.0",
                    produced_at=composite.synthesized_at,
                ),
            )
        except Exception as e:
            logger.error("Synthesis failed: %s", e)
            return AgentResult(
                schema_version="1.0",
                agent_id="V8-SYNTH",
                run_id=self.run_id,
                result_type=ResultType.SYNTHESIS,
                confidence=0.0,
                traceability=Traceability(
                    agent_version="synthesizer_v1.0",
                    produced_at=datetime.now(timezone.utc).isoformat(),
                ),
                error=AgentError(
                    error_type=AgentErrorType.INTERNAL,
                    message=f"Synthesis failed: {e}",
                    recoverable=False,
                ),
            )

    def _generate_summary(
        self,
        score: int,
        findings: list[CompositeFinding],
        queue: list,
        trust_result,
        dup_count: int,
        con_count: int,
    ) -> str:
        """Generate the executive summary."""
        critical = sum(1 for f in findings if f.canonical_finding.tier.value == "Critical")
        high = sum(1 for f in findings if f.canonical_finding.tier.value == "High")
        accepted = sum(1 for f in findings if f.status == FindingStatus.ACCEPTED)
        disputed = sum(1 for f in findings if f.status == FindingStatus.DISPUTED)
        rejected = sum(1 for f in findings if f.status == FindingStatus.REJECTED)

        parts = [
            f"Composite Resume Score: {score}/100",
            f"Findings: {len(findings)} total ({critical} critical, {high} high)",
            f"Accepted: {accepted}, Disputed: {disputed}, Rejected: {rejected}",
            f"Optimization Queue: {len(queue)} tasks",
            f"Trust: {trust_result.trust_metrics.overall_trust:.2f}",
        ]

        if dup_count > 0:
            parts.append(f"Cross-auditor agreements: {dup_count}")
        if con_count > 0:
            parts.append(f"Contradictions resolved: {con_count}")

        return ". ".join(parts)

    def _generate_report_id(self, resume: ResumeObject) -> str:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        h = hashlib.md5(f"{resume.resume_id}_{ts}".encode()).hexdigest()[:6]
        return f"comp_{ts}_{h}"
