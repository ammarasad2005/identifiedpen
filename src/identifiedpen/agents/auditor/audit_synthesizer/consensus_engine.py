"""Consensus Engine — determines finding status based on cross-auditor agreement.

Rules:
- 3 auditors agree → ACCEPTED, TRIPLE_AUDITOR consensus
- 2 auditors agree → ACCEPTED, DUAL_AUDITOR consensus
- 1 auditor only → ACCEPTED_WITH_WARNING, SINGLE_AUDITOR consensus
- Red Team verified → boost consensus to RED_TEAM_VERIFIED
- Red Team challenged (hallucinated) → REJECTED, RED_TEAM_CHALLENGED
- Red Team found contradiction on this finding → DISPUTED
- Finding is informational (no action possible) → DEFERRED
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from identifiedpen.schemas import AuditFinding, FindingCategory
from identifiedpen.agents.auditor.red_team_auditor.models import (
    ContradictionPair, DuplicateGroup,
)

from .models import CompositeFinding, ConsensusLevel, FindingStatus
from .utils import are_same_issue, get_auditor_name

logger = logging.getLogger(__name__)


@dataclass
class ConsensusResult:
    """Result of consensus analysis."""

    composite_findings: list[CompositeFinding] = field(default_factory=list)
    total_accepted: int = 0
    total_accepted_with_warning: int = 0
    total_disputed: int = 0
    total_rejected: int = 0
    total_deferred: int = 0


class ConsensusEngine:
    """Determines consensus level and status for each composite finding."""

    def analyze(
        self,
        all_findings: list[AuditFinding],
        red_team_findings: list[AuditFinding],
        duplicate_groups: list[DuplicateGroup],
        contradiction_pairs: list[ContradictionPair],
        hallucinated_finding_ids: set[str],
    ) -> ConsensusResult:
        """Analyze consensus for all findings.

        Args:
            all_findings: All findings from ATS, Technical, Recruiter auditors.
            red_team_findings: Findings from Red Team (about audit quality).
            duplicate_groups: Duplicate groups detected by Red Team.
            contradiction_pairs: Contradictions detected by Red Team.
            hallucinated_finding_ids: Set of finding IDs flagged as hallucinated.

        Returns:
            ConsensusResult with composite findings and status counts.
        """
        result = ConsensusResult()

        # Group findings by issue (same category + same location or similar evidence)
        groups = self._group_findings_by_issue(all_findings)

        # Build a map from finding_id to its duplicate group
        dup_group_map: dict[str, DuplicateGroup] = {}
        for dg in duplicate_groups:
            for fid in dg.finding_ids:
                dup_group_map[fid] = dg

        # Build a set of finding IDs involved in contradictions
        contradiction_ids: set[str] = set()
        for cp in contradiction_pairs:
            contradiction_ids.add(cp.finding_a_id)
            contradiction_ids.add(cp.finding_b_id)

        # Process each group
        composite_id_counter = 0
        for group in groups:
            composite_id_counter += 1
            composite = self._create_composite(
                group,
                composite_id_counter,
                dup_group_map,
                contradiction_ids,
                hallucinated_finding_ids,
            )
            result.composite_findings.append(composite)

            # Count by status
            if composite.status == FindingStatus.ACCEPTED:
                result.total_accepted += 1
            elif composite.status == FindingStatus.ACCEPTED_WITH_WARNING:
                result.total_accepted_with_warning += 1
            elif composite.status == FindingStatus.DISPUTED:
                result.total_disputed += 1
            elif composite.status == FindingStatus.REJECTED:
                result.total_rejected += 1
            elif composite.status == FindingStatus.DEFERRED:
                result.total_deferred += 1

        logger.info(
            "Consensus engine: %d composite findings (%d accepted, %d warning, %d disputed, %d rejected, %d deferred)",
            len(result.composite_findings),
            result.total_accepted,
            result.total_accepted_with_warning,
            result.total_disputed,
            result.total_rejected,
            result.total_deferred,
        )

        return result

    def _group_findings_by_issue(
        self, all_findings: list[AuditFinding]
    ) -> list[list[AuditFinding]]:
        """Group findings that address the same issue."""
        groups: list[list[AuditFinding]] = []
        used: set[int] = set()

        for i, finding_a in enumerate(all_findings):
            if i in used:
                continue
            group = [finding_a]
            used.add(i)

            for j in range(i + 1, len(all_findings)):
                if j in used:
                    continue
                finding_b = all_findings[j]
                if are_same_issue(finding_a, finding_b):
                    group.append(finding_b)
                    used.add(j)

            groups.append(group)

        return groups

    def _create_composite(
        self,
        group: list[AuditFinding],
        counter: int,
        dup_group_map: dict[str, DuplicateGroup],
        contradiction_ids: set[str],
        hallucinated_ids: set[str],
    ) -> CompositeFinding:
        """Create a CompositeFinding from a group of related findings."""
        # Canonical finding: highest tier, then highest severity, then highest confidence
        canonical = max(group, key=lambda f: (
            _tier_num(f.tier.value),
            f.severity,
            f.confidence,
        ))

        # Determine source auditors
        source_auditors = list(set(get_auditor_name(f) for f in group))
        auditor_count = len(source_auditors)

        # Check if any finding in the group is hallucinated
        any_hallucinated = any(f.finding_id in hallucinated_ids for f in group)

        # Check if any finding is involved in a contradiction
        any_contradicted = any(f.finding_id in contradiction_ids for f in group)

        # Determine consensus level and status
        if any_hallucinated:
            status = FindingStatus.REJECTED
            consensus = ConsensusLevel.RED_TEAM_CHALLENGED
        elif any_contradicted:
            status = FindingStatus.DISPUTED
            consensus = ConsensusLevel.RED_TEAM_CHALLENGED
        elif auditor_count >= 3:
            status = FindingStatus.ACCEPTED
            consensus = ConsensusLevel.TRIPLE_AUDITOR
        elif auditor_count == 2:
            status = FindingStatus.ACCEPTED
            consensus = ConsensusLevel.DUAL_AUDITOR
        else:
            # Single auditor — check if it's informational
            if self._is_informational(canonical):
                status = FindingStatus.DEFERRED
                consensus = ConsensusLevel.SINGLE_AUDITOR
            else:
                status = FindingStatus.ACCEPTED_WITH_WARNING
                consensus = ConsensusLevel.SINGLE_AUDITOR

        # If in a duplicate group, boost consensus
        if canonical.finding_id in dup_group_map:
            if consensus == ConsensusLevel.SINGLE_AUDITOR:
                consensus = ConsensusLevel.DUAL_AUDITOR
                if status == FindingStatus.ACCEPTED_WITH_WARNING:
                    status = FindingStatus.ACCEPTED

        # Trust score: base on confidence, adjusted by consensus
        base_confidence = max(f.confidence for f in group)
        consensus_boost = {
            ConsensusLevel.TRIPLE_AUDITOR: 0.1,
            ConsensusLevel.DUAL_AUDITOR: 0.05,
            ConsensusLevel.RED_TEAM_VERIFIED: 0.05,
            ConsensusLevel.SINGLE_AUDITOR: 0.0,
            ConsensusLevel.RED_TEAM_CHALLENGED: -0.3,
        }
        trust_score = max(0.0, min(1.0, base_confidence + consensus_boost.get(consensus, 0.0)))

        return CompositeFinding(
            composite_id=f"comp_{counter:04d}",
            canonical_finding=canonical,
            source_findings=group,
            source_auditors=source_auditors,
            status=status,
            consensus_level=consensus,
            trust_score=trust_score,
            priority_rank=0,  # Set by ranking engine
            conflict_resolved=any_contradicted,
            conflict_resolution_note=self._resolution_note(any_contradicted, any_hallucinated),
        )

    def _is_informational(self, finding: AuditFinding) -> bool:
        """Check if a finding is informational (no Optimizer action possible)."""
        informational_categories = {FindingCategory.SIGNAL}
        if finding.category in informational_categories:
            return True
        # Check for informational keywords in recommendation
        info_keywords = ["no action", "informational", "be prepared", "note that"]
        rec_lower = finding.recommendation.lower()
        return any(kw in rec_lower for kw in info_keywords)

    def _resolution_note(self, contradicted: bool, hallucinated: bool) -> str | None:
        if hallucinated:
            return "Finding rejected: evidence not found in resume (hallucination detected by Red Team)."
        if contradicted:
            return "Finding disputed: auditors disagree. Candidate review recommended."
        return None


def _tier_num(tier: str) -> int:
    return {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}.get(tier, 0)
