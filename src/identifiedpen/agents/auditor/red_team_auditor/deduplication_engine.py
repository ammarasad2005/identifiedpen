"""Deduplication Engine — detects and groups duplicate findings across auditors.

When two or more auditors flag the same issue with the same category
and similar evidence, those findings are duplicates. The deduplication
engine groups them and produces a Red Team finding noting the duplication.

Duplicate findings are NOT errors — they show cross-auditor agreement.
But they should be deduplicated in the final report to avoid redundancy.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from identifiedpen.schemas import (
    AuditFinding, FindingCategory, FindingTier,
    FindingValidationStatus, ResumeLocation, Traceability,
)

from .models import DuplicateGroup, RedTeamInput
from .utils import findings_same_category, findings_same_location, findings_similar_evidence

logger = logging.getLogger(__name__)


@dataclass
class DeduplicationResult:
    """Result of deduplication analysis."""

    duplicate_groups: list[DuplicateGroup] = field(default_factory=list)
    findings: list[AuditFinding] = field(default_factory=list)
    total_duplicates: int = 0
    total_groups: int = 0


class DeduplicationEngine:
    """Detects duplicate findings across auditors.

    Two findings are duplicates if:
    1. They come from different auditors
    2. They have the same category
    3. They target the same resume location (or have similar evidence)
    """

    def deduplicate(self, red_team_input: RedTeamInput) -> DeduplicationResult:
        """Find all duplicate groups across the three auditors."""
        result = DeduplicationResult()

        all_findings = red_team_input.all_findings
        used: set[int] = set()  # Indices already assigned to a group

        for i, finding_a in enumerate(all_findings):
            if i in used:
                continue

            group = [finding_a]
            used.add(i)

            for j in range(i + 1, len(all_findings)):
                if j in used:
                    continue
                finding_b = all_findings[j]

                if self._are_duplicates(finding_a, finding_b):
                    group.append(finding_b)
                    used.add(j)

            if len(group) > 1:
                dup_group = self._create_group(group)
                result.duplicate_groups.append(dup_group)
                result.total_duplicates += len(group)
                result.total_groups += 1

                # Create a Red Team finding noting the duplication
                result.findings.append(self._make_duplication_finding(dup_group))

        logger.info(
            "Deduplication engine: %d duplicate groups found, %d total duplicates",
            result.total_groups, result.total_duplicates,
        )

        return result

    def _are_duplicates(self, a: AuditFinding, b: AuditFinding) -> bool:
        """Check if two findings are duplicates."""
        # Must come from different auditors
        if a.source_agent == b.source_agent:
            return False

        # Must have same category
        if not findings_same_category(a, b):
            return False

        # Must target the same location OR have similar evidence
        if findings_same_location(a, b):
            return True
        if findings_similar_evidence(a, b, threshold=0.4):
            return True

        return False

    def _create_group(self, findings: list[AuditFinding]) -> DuplicateGroup:
        """Create a DuplicateGroup from a list of duplicate findings."""
        from .utils import get_auditor_name

        group_id = f"dup_{findings[0].finding_id[:8]}_{findings[1].finding_id[:8]}"
        return DuplicateGroup(
            group_id=group_id,
            finding_ids=[f.finding_id for f in findings],
            source_auditors=[get_auditor_name(f) for f in findings],
            category=findings[0].category.value,
            resolution="Findings merged; cross-auditor agreement confirmed.",
        )

    def _make_duplication_finding(self, group: DuplicateGroup) -> AuditFinding:
        """Create a Red Team finding noting a duplication."""
        return AuditFinding(
            schema_version="1.0",
            finding_id=f"rt_dup_{group.group_id[:12]}",
            source_agent="Red Team Auditor Agent",
            source_agent_id="V8-RED",
            run_id="run_red",
            category=FindingCategory.OTHER,
            severity=1,  # Low severity — duplicates are not errors
            tier=FindingTier.LOW,
            evidence=f"Duplicate group: {', '.join(group.finding_ids)} from {', '.join(group.source_auditors)}",
            explanation=f"{len(group.finding_ids)} findings from {', '.join(group.source_auditors)} "
                        f"flag the same issue (category: {group.category}). This shows cross-auditor "
                        f"agreement but should be deduplicated in the final report.",
            recommendation="Merge these findings in the composite report, citing all source auditors.",
            resume_location=ResumeLocation(section="full_resume"),
            confidence=0.95,
            traceability=Traceability(
                agent_version="red_team_v1.0",
                produced_at="2026-06-20T14:30:25Z",
            ),
            validation_status=FindingValidationStatus.VALIDATED,
        )
