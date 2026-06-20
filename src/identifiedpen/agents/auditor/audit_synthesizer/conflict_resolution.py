"""Conflict Resolution Engine — resolves conflicts between findings.

Uses the strict-hierarchy model (V9 E):
1. Higher tier wins (Critical > High > Medium > Low)
2. Fabrication risk always wins
3. Detector wins on facts
4. Specific wins over general
5. Unresolved → DISPUTED

For the Synthesizer, conflicts are resolved by:
- Taking the highest-tier finding as canonical
- Noting the resolution in the composite finding
- If the conflict is a recommendation conflict, mark as DISPUTED
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from identifiedpen.schemas import AuditFinding
from identifiedpen.agents.auditor.red_team_auditor.models import ContradictionPair

from .utils import recommendation_conflict, severity_mismatch, tier_value

logger = logging.getLogger(__name__)


@dataclass
class ConflictResolutionResult:
    """Result of conflict resolution."""

    resolved_count: int = 0
    disputed_count: int = 0
    resolution_notes: dict[str, str] = field(default_factory=dict)
    """Maps composite_id -> resolution note"""


class ConflictResolutionEngine:
    """Resolves conflicts between findings from different auditors."""

    def resolve(
        self,
        contradiction_pairs: list[ContradictionPair],
        all_findings: list[AuditFinding],
    ) -> ConflictResolutionResult:
        """Resolve all contradictions.

        For each contradiction pair:
        - If severity mismatch: higher tier wins as canonical.
        - If recommendation conflict: mark as DISPUTED (can't auto-resolve).
        """
        result = ConflictResolutionResult()

        finding_map = {f.finding_id: f for f in all_findings}

        for pair in contradiction_pairs:
            finding_a = finding_map.get(pair.finding_a_id)
            finding_b = finding_map.get(pair.finding_b_id)

            if not finding_a or not finding_b:
                continue

            if pair.contradiction_type == "recommendation_conflict":
                result.disputed_count += 1
                result.resolution_notes[pair.contradiction_id] = (
                    f"Recommendation conflict between {pair.auditor_a} and {pair.auditor_b}. "
                    f"Cannot auto-resolve. Marking as DISPUTED."
                )
            elif pair.contradiction_type == "severity_mismatch":
                # Higher tier wins
                tier_a = tier_value(finding_a.tier.value)
                tier_b = tier_value(finding_b.tier.value)
                winner = finding_a if tier_a >= tier_b else finding_b
                loser = finding_b if tier_a >= tier_b else finding_a

                result.resolved_count += 1
                result.resolution_notes[pair.contradiction_id] = (
                    f"Severity mismatch resolved: {winner.source_agent} ({winner.tier.value}) "
                    f"overrides {loser.source_agent} ({loser.tier.value}). "
                    f"Higher tier wins per strict hierarchy."
                )
            else:
                result.disputed_count += 1
                result.resolution_notes[pair.contradiction_id] = (
                    f"Unresolved contradiction type: {pair.contradiction_type}. Marking as DISPUTED."
                )

        logger.info(
            "Conflict resolution: %d resolved, %d disputed",
            result.resolved_count, result.disputed_count,
        )

        return result
