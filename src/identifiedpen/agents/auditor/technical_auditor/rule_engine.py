"""Technical audit rule engine.

Iterates all registered technical rules against a ResumeObject, collects
findings, and returns them grouped by dimension for scoring.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from identifiedpen.schemas import AuditFinding, ResumeObject

from .rules import ALL_RULES, Rule

logger = logging.getLogger(__name__)


@dataclass
class RuleEngineResult:
    """Result of running all rules."""

    findings: list[AuditFinding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    rules_run: int = 0
    rules_passed: int = 0
    rules_failed: int = 0


class TechnicalRuleEngine:
    """Evaluates technical rules against a ResumeObject."""

    def __init__(self, rules: list[Rule] | None = None):
        self.rules = rules if rules is not None else ALL_RULES

    def evaluate(self, resume: ResumeObject) -> RuleEngineResult:
        """Run all rules against the resume."""
        result = RuleEngineResult()

        for rule in self.rules:
            result.rules_run += 1
            try:
                finding = rule.check(resume)
                if finding is not None:
                    result.findings.append(finding)
                    result.rules_failed += 1
                else:
                    result.rules_passed += 1
            except Exception as e:
                logger.warning("Rule %s failed: %s", rule.rule_id, e)
                result.errors.append(f"{rule.rule_id}: {e}")
                result.rules_passed += 1

        logger.info(
            "Technical rule engine: %d rules, %d findings, %d errors",
            result.rules_run, len(result.findings), len(result.errors),
        )
        return result

    def get_findings_by_dimension(
        self, findings: list[AuditFinding]
    ) -> dict[str, list[AuditFinding]]:
        """Group findings by dimension."""
        rule_dimensions = {r.rule_id: r.dimension for r in self.rules}
        grouped: dict[str, list[AuditFinding]] = {}

        for finding in findings:
            rule_id = finding.finding_id.rsplit("_", 1)[0]
            dimension = rule_dimensions.get(rule_id, "other")
            if dimension not in grouped:
                grouped[dimension] = []
            grouped[dimension].append(finding)

        return grouped
