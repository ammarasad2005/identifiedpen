"""Ranking Engine — sorts findings by priority and generates the optimization queue.

Ranking priority (in order):
1. Tier (Critical > High > Medium > Low)
2. Severity (5 > 1)
3. Consensus level (TRIPLE > DUAL > SINGLE)
4. Trust score (1.0 > 0.0)
5. Recency of affected content (role_index 0 > 10)

Only ACCEPTED and ACCEPTED_WITH_WARNING findings enter the optimization queue.
DISPUTED, REJECTED, and DEFERRED findings do not.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from .models import (
    CompositeFinding,
    FindingStatus,
    OptimizationTask,
    ConsensusLevel,
)

logger = logging.getLogger(__name__)

TIER_RANK = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}
CONSENSUS_RANK = {
    ConsensusLevel.TRIPLE_AUDITOR: 4,
    ConsensusLevel.RED_TEAM_VERIFIED: 4,
    ConsensusLevel.DUAL_AUDITOR: 3,
    ConsensusLevel.SINGLE_AUDITOR: 2,
    ConsensusLevel.RED_TEAM_CHALLENGED: 1,
}

# Findings in these statuses are actionable by the Optimizer
ACTIONABLE_STATUSES = {FindingStatus.ACCEPTED, FindingStatus.ACCEPTED_WITH_WARNING}

# Categories that map to optimization levers
CATEGORY_TO_LEVER = {
    "bullet": "rewording",
    "keyword": "keyword_injection",
    "metric": "context_adding",
    "structure": "formatting",
    "contact": "formatting",
    "parseability": "formatting",
    "scope": "context_adding",
    "signal": None,  # Informational; no lever
    "title": "rewording",
    "timeline": None,  # Informational
    "other": None,  # Unknown; no lever
}


@dataclass
class RankingResult:
    """Result of ranking and queue generation."""

    ranked_findings: list[CompositeFinding] = field(default_factory=list)
    optimization_queue: list[OptimizationTask] = field(default_factory=list)


class RankingEngine:
    """Ranks findings by priority and generates the optimization queue."""

    def rank_and_generate_queue(
        self,
        composite_findings: list[CompositeFinding],
    ) -> RankingResult:
        """Rank all composite findings and generate the optimization queue.

        Args:
            composite_findings: All composite findings from the consensus engine.

        Returns:
            RankingResult with ranked findings and the optimization queue.
        """
        # Sort all findings by priority
        ranked = sorted(
            composite_findings,
            key=self._priority_key,
            reverse=True,
        )

        # Assign priority ranks
        for i, finding in enumerate(ranked, start=1):
            finding.priority_rank = i

        # Generate optimization queue from actionable findings
        queue: list[OptimizationTask] = []
        queue_rank = 0

        for finding in ranked:
            if finding.status not in ACTIONABLE_STATUSES:
                continue

            # Check if the category maps to an actionable lever
            category = finding.canonical_finding.category.value
            lever = CATEGORY_TO_LEVER.get(category)
            if lever is None:
                continue  # No optimization lever for this category

            queue_rank += 1
            task = OptimizationTask(
                task_id=f"opt_task_{queue_rank:04d}",
                composite_finding_id=finding.composite_id,
                finding_category=category,
                tier=finding.canonical_finding.tier.value,
                severity=finding.canonical_finding.severity,
                target_location=finding.canonical_finding.resume_location,
                recommendation=finding.canonical_finding.recommendation,
                trust_score=finding.trust_score,
                priority_rank=queue_rank,
            )
            queue.append(task)

        logger.info(
            "Ranking engine: %d findings ranked, %d tasks in optimization queue",
            len(ranked), len(queue),
        )

        return RankingResult(
            ranked_findings=ranked,
            optimization_queue=queue,
        )

    def _priority_key(self, finding: CompositeFinding) -> tuple:
        """Sort key for ranking. Higher = higher priority.

        Order: tier, severity, consensus, trust, recency (lower role_index = more recent).
        """
        canonical = finding.canonical_finding
        tier_rank = TIER_RANK.get(canonical.tier.value, 0)
        severity = canonical.severity
        consensus_rank = CONSENSUS_RANK.get(finding.consensus_level, 0)
        trust = finding.trust_score
        # Recency: lower role_index = more recent = higher priority
        role_index = canonical.resume_location.role_index
        recency = -(role_index if role_index is not None else 999)

        return (tier_rank, severity, consensus_rank, trust, recency)
