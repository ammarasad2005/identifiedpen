"""Integration tests for schema interoperability.

These tests verify that schemas work together correctly when composed
into larger structures — the way they'll be used in the actual system.

Key scenarios tested:
- Findings flow from AuditFinding → AuditReport aggregation
- Recommendations flow from OptimizationRecommendation → OptimizedResume diff
- AgentResult wraps findings/recommendations correctly
- Full pipeline: RunContext → AgentResult → AuditReport → OptimizedResume
- Cross-references between objects (source_finding_id, recommendation_id, etc.)

Run: pytest tests/integration/test_schema_interoperability.py -v
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from identifiedpen.schemas import (
    AuditFinding,
    AuditReport,
    AgentResult,
    AgentError,
    AgentErrorType,
    ResultType,
    RunContext,
    PipelinePhase,
    ConfidenceSummary,
    RunMetadata,
    ConflictEntry,
    ConflictResolution,
    DiffEntry,
    FindingCategory,
    FindingTier,
    FindingValidationStatus,
    ChangeType,
    Lever,
    VerificationStatus,
    VerificationSummary,
    UnactionedFinding,
    UnactionedReason,
    StructuralStatus,
    OptimizationRecommendation,
    OptimizedResume,
    ResumeObject,
    Traceability,
)


@pytest.fixture
def traceability():
    return Traceability(
        agent_version="v1.0.0",
        produced_at="2026-06-20T14:30:25Z",
    )


@pytest.fixture
def three_findings(traceability):
    """Three findings of different tiers for conflict resolution testing."""
    from identifiedpen.schemas import ResumeLocation

    loc = ResumeLocation(section="Experience", role_index=0, bullet_index=0)
    return [
        AuditFinding(
            finding_id=f"find_{i:03d}",
            source_agent="Test Agent",
            source_agent_id="V3-A.1",
            run_id="run_001",
            category=FindingCategory.BULLET,
            severity=3,
            tier=tier,
            evidence=f"Evidence for finding {i}",
            explanation=f"Explanation {i}",
            recommendation=f"Recommendation {i}",
            resume_location=loc,
            confidence=0.9,
            traceability=traceability,
        )
        for i, tier in enumerate(
            [FindingTier.CRITICAL, FindingTier.HIGH, FindingTier.LOW], start=1
        )
    ]


@pytest.fixture
def three_recommendations(traceability, three_findings):
    from identifiedpen.schemas import ResumeLocation, ChangeRecord

    loc = ResumeLocation(section="Experience", role_index=0, bullet_index=0)
    return [
        OptimizationRecommendation(
            recommendation_id=f"rec_{i:03d}",
            source_agent="Bullet Rewriting Agent",
            run_id="run_001",
            target=loc,
            lever=Lever.REWORDING,
            change=ChangeRecord(
                original_content=f"old bullet {i}",
                new_content=f"new bullet {i}",
                change_type=ChangeType.REWRITTEN,
            ),
            rationale=f"Rewrite rationale {i}",
            source_finding_id=finding.finding_id,
            verification_status=status,
            verified_at="2026-06-20T14:30:44Z" if status != VerificationStatus.PENDING else None,
            verifier_notes="Flagged for review" if status == VerificationStatus.FLAGGED else None,
            produced_at="2026-06-20T14:30:42Z",
            traceability=traceability,
        )
        for i, (finding, status) in enumerate(
            zip(
                three_findings,
                [VerificationStatus.APPROVED, VerificationStatus.FLAGGED, VerificationStatus.REJECTED],
                strict=True,
            ),
            start=1,
        )
    ]


# ---------------------------------------------------------------------------
# Test: Findings → AuditReport Aggregation
# ---------------------------------------------------------------------------

class TestFindingsToReportAggregation:
    def test_aggregate_findings_into_report(self, three_findings):
        """Multiple findings aggregate correctly into AuditReport."""
        report = AuditReport(
            report_id="rpt_001",
            run_metadata=RunMetadata(
                run_id="run_001",
                candidate_id="res_001",
            ),
            structural_status=StructuralStatus.OK,
            confidence_summary=ConfidenceSummary(high=3, medium=0, low=0),
            audit_findings=three_findings,
            audit_started_at="2026-06-20T14:30:22Z",
            audit_completed_at="2026-06-20T14:30:35Z",
            report_generated_at="2026-06-20T14:30:36Z",
        )
        assert len(report.audit_findings) == 3
        assert report.audit_findings[0].tier == FindingTier.CRITICAL
        assert report.audit_findings[1].tier == FindingTier.HIGH
        assert report.audit_findings[2].tier == FindingTier.LOW

    def test_conflict_entries_in_report(self, three_findings):
        """Conflicts between findings are recorded in the report."""
        conflict = ConflictEntry(
            conflict_id="conf_001",
            findings=[three_findings[0].finding_id, three_findings[1].finding_id],
            description="Two findings disagree on bullet classification.",
            resolution=ConflictResolution.TIER_HIERARCHY,
        )
        report = AuditReport(
            report_id="rpt_001",
            run_metadata=RunMetadata(run_id="run_001", candidate_id="res_001"),
            structural_status=StructuralStatus.OK,
            confidence_summary=ConfidenceSummary(high=3, medium=0, low=0),
            audit_findings=three_findings,
            unresolved_conflicts=[conflict],
            audit_started_at="2026-06-20T14:30:22Z",
            audit_completed_at="2026-06-20T14:30:35Z",
            report_generated_at="2026-06-20T14:30:36Z",
        )
        assert len(report.unresolved_conflicts) == 1
        assert report.unresolved_conflicts[0].resolution == ConflictResolution.TIER_HIERARCHY


# ---------------------------------------------------------------------------
# Test: Recommendations → OptimizedResume Diff
# ---------------------------------------------------------------------------

class TestRecommendationsToDiff:
    def test_recommendations_become_diff_entries(self, three_recommendations,
                                                  three_findings):
        """Approved recommendations become DiffEntries in OptimizedResume."""
        from identifiedpen.schemas import ResumeLocation, ContactBlock, Range

        # Only the approved recommendation should produce a diff entry
        approved_recs = [r for r in three_recommendations
                         if r.verification_status == VerificationStatus.APPROVED]

        loc = ResumeLocation(section="Experience", role_index=0, bullet_index=0)
        diff_entries = [
            DiffEntry(
                change_id=f"chg_{i:03d}",
                recommendation_id=rec.recommendation_id,
                location=loc,
                change_type=rec.change.change_type,
                original_content=rec.change.original_content,
                new_content=rec.change.new_content,
                lever_applied=rec.lever,
                source_finding_id=rec.source_finding_id,
                verification_status=rec.verification_status,
            )
            for i, rec in enumerate(approved_recs, start=1)
        ]

        assert len(diff_entries) == 1
        assert diff_entries[0].verification_status == VerificationStatus.APPROVED

    def test_verification_summary_matches_recommendations(self, three_recommendations):
        """VerificationSummary counts match the recommendation statuses."""
        approved = sum(1 for r in three_recommendations
                       if r.verification_status == VerificationStatus.APPROVED)
        flagged = sum(1 for r in three_recommendations
                      if r.verification_status == VerificationStatus.FLAGGED)
        rejected = sum(1 for r in three_recommendations
                       if r.verification_status == VerificationStatus.REJECTED)

        summary = VerificationSummary(
            total_recommendations=len(three_recommendations),
            approved=approved,
            flagged=flagged,
            rejected=rejected,
        )
        assert summary.approved == 1
        assert summary.flagged == 1
        assert summary.rejected == 1

    def test_unactioned_findings_in_optimized_resume(self, three_findings):
        """Findings not acted on appear in unactioned_findings."""
        unactioned = [
            UnactionedFinding(
                finding_id=three_findings[2].finding_id,
                reason=UnactionedReason.INFORMATIONAL,
                notes="Low-tier finding; no Optimizer action.",
            )
        ]
        assert len(unactioned) == 1
        assert unactioned[0].reason == UnactionedReason.INFORMATIONAL


# ---------------------------------------------------------------------------
# Test: AgentResult Wrapping
# ---------------------------------------------------------------------------

class TestAgentResultWrapping:
    def test_audit_agent_wraps_findings(self, three_findings, traceability):
        """An audit agent's output is correctly wrapped in AgentResult."""
        result = AgentResult(
            agent_id="V3-A.4",
            run_id="run_001",
            result_type=ResultType.FINDINGS,
            findings=three_findings,
            confidence=0.9,
            traceability=traceability,
        )
        assert result.findings is not None
        assert len(result.findings) == 3
        assert result.error is None

    def test_optimizer_agent_wraps_recommendations(self, three_recommendations,
                                                    traceability):
        """An optimizer agent's output is correctly wrapped in AgentResult."""
        result = AgentResult(
            agent_id="V3-B.1",
            run_id="run_001",
            result_type=ResultType.RECOMMENDATIONS,
            recommendations=three_recommendations,
            confidence=0.85,
            traceability=traceability,
        )
        assert result.recommendations is not None
        assert len(result.recommendations) == 3

    def test_synthesis_agent_wraps_ref(self, traceability):
        """A synthesis agent's output is a reference, not a list."""
        result = AgentResult(
            agent_id="V3-A.5",
            run_id="run_001",
            result_type=ResultType.SYNTHESIS,
            synthesis_output_ref="rpt_001",
            confidence=1.0,
            traceability=traceability,
        )
        assert result.synthesis_output_ref == "rpt_001"

    def test_error_result_has_no_output(self, traceability):
        """An errored agent produces no findings/recommendations."""
        result = AgentResult(
            agent_id="V3-A.4",
            run_id="run_001",
            result_type=ResultType.FINDINGS,
            confidence=0.0,
            traceability=traceability,
            error=AgentError(
                error_type=AgentErrorType.LLM_FAILURE,
                message="LLM API returned 500.",
                recoverable=True,
            ),
        )
        assert result.error is not None
        assert result.findings is None


# ---------------------------------------------------------------------------
# Test: Full Pipeline Flow
# ---------------------------------------------------------------------------

class TestFullPipelineFlow:
    def test_run_context_to_agent_result_to_report(
        self, three_findings, traceability
    ):
        """Simulate the full data flow: RunContext → AgentResult → AuditReport."""
        # 1. Create RunContext
        ctx = RunContext(
            run_id="run_001",
            candidate_id="res_001",
            target_jd_id="jd_001",
            resume_ref="res_001",
            phase=PipelinePhase.AUDIT,
            invoked_at="2026-06-20T14:30:22Z",
        )

        # 2. Agent produces AgentResult with findings
        agent_result = AgentResult(
            agent_id="V3-A.4",
            run_id=ctx.run_id,
            result_type=ResultType.FINDINGS,
            findings=three_findings,
            confidence=0.9,
            traceability=traceability,
        )

        # 3. Findings are aggregated into AuditReport
        report = AuditReport(
            report_id="rpt_001",
            run_metadata=RunMetadata(
                run_id=ctx.run_id,
                candidate_id=ctx.candidate_id,
                target_jd_id=ctx.target_jd_id,
            ),
            structural_status=StructuralStatus.OK,
            confidence_summary=ConfidenceSummary(high=3, medium=0, low=0),
            audit_findings=agent_result.findings,
            audit_started_at=ctx.invoked_at,
            audit_completed_at="2026-06-20T14:30:35Z",
            report_generated_at="2026-06-20T14:30:36Z",
        )

        # Verify the flow preserved data
        assert report.run_metadata.run_id == ctx.run_id
        assert report.audit_findings == agent_result.findings
        assert len(report.audit_findings) == 3

    def test_full_pipeline_with_optimization(
        self, three_findings, three_recommendations, traceability
    ):
        """Simulate full pipeline: audit findings → recommendations → optimized resume."""
        from identifiedpen.schemas import (
            ResumeLocation, ContactBlock, Range
        )

        # 1. Create a minimal resume for the optimized content
        resume = ResumeObject(
            resume_id="res_001",
            source_file_ref="path",
            parsed_at="2026-06-20T14:30:22Z",
            structural_status=StructuralStatus.OK,
            contact=ContactBlock(name="Test", email="test@test.com"),
        )

        # 2. Build verification summary from recommendations
        approved = sum(1 for r in three_recommendations
                       if r.verification_status == VerificationStatus.APPROVED)
        flagged = sum(1 for r in three_recommendations
                      if r.verification_status == VerificationStatus.FLAGGED)
        rejected = sum(1 for r in three_recommendations
                       if r.verification_status == VerificationStatus.REJECTED)

        summary = VerificationSummary(
            total_recommendations=len(three_recommendations),
            approved=approved,
            flagged=flagged,
            rejected=rejected,
        )

        # 3. Build diff from approved recommendations only
        loc = ResumeLocation(section="Experience", role_index=0, bullet_index=0)
        diff = [
            DiffEntry(
                change_id=f"chg_{i:03d}",
                recommendation_id=rec.recommendation_id,
                location=loc,
                change_type=rec.change.change_type,
                original_content=rec.change.original_content,
                new_content=rec.change.new_content,
                lever_applied=rec.lever,
                source_finding_id=rec.source_finding_id,
                verification_status=rec.verification_status,
            )
            for i, rec in enumerate(
                [r for r in three_recommendations
                 if r.verification_status == VerificationStatus.APPROVED],
                start=1,
            )
        ]

        # 4. Build optimized resume
        optimized = OptimizedResume(
            optimized_resume_id="opt_001",
            source_resume_id=resume.resume_id,
            run_id="run_001",
            optimized_at="2026-06-20T14:30:50Z",
            content=resume,
            diff_against_original=diff,
            applied_levers_summary={"rewording": len(diff)},
            unactioned_findings=[],
            verification_summary=summary,
        )

        # 5. Build final audit report
        report = AuditReport(
            report_id="rpt_001",
            run_metadata=RunMetadata(
                run_id="run_001",
                candidate_id="res_001",
            ),
            structural_status=StructuralStatus.OK,
            confidence_summary=ConfidenceSummary(high=3, medium=0, low=0),
            audit_findings=three_findings,
            optimization_recommendations=three_recommendations,
            optimized_resume_ref=optimized.optimized_resume_id,
            audit_started_at="2026-06-20T14:30:22Z",
            audit_completed_at="2026-06-20T14:30:35Z",
            optimization_started_at="2026-06-20T14:30:36Z",
            optimization_completed_at="2026-06-20T14:30:50Z",
            report_generated_at="2026-06-20T14:30:51Z",
        )

        # Verify the full pipeline
        assert len(report.audit_findings) == 3
        assert len(report.optimization_recommendations) == 3
        assert report.optimized_resume_ref == optimized.optimized_resume_id
        assert optimized.verification_summary.approved == 1
        assert optimized.verification_summary.flagged == 1
        assert optimized.verification_summary.rejected == 1
        assert len(optimized.diff_against_original) == 1  # Only approved

    def test_full_pipeline_json_serialization(self, three_findings,
                                               three_recommendations, traceability):
        """The full pipeline data can be serialized to JSON and back."""
        report = AuditReport(
            report_id="rpt_001",
            run_metadata=RunMetadata(
                run_id="run_001",
                candidate_id="res_001",
            ),
            structural_status=StructuralStatus.OK,
            confidence_summary=ConfidenceSummary(high=3, medium=0, low=0),
            audit_findings=three_findings,
            optimization_recommendations=three_recommendations,
            audit_started_at="2026-06-20T14:30:22Z",
            audit_completed_at="2026-06-20T14:30:35Z",
            report_generated_at="2026-06-20T14:30:36Z",
        )

        json_str = report.model_dump_json()
        restored = AuditReport.model_validate_json(json_str)

        assert restored == report
        assert len(restored.audit_findings) == 3
        assert len(restored.optimization_recommendations) == 3
