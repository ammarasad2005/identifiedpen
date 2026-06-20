"""ATS Rule Engine.

Iterates all registered ATS rules against a ResumeObject, collects
findings, and returns them grouped by dimension for scoring.

The engine is simple: it runs every rule function, collects non-None
results, and returns the list. No short-circuiting — every rule runs
so the candidate gets a complete picture.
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


class ATSRuleEngine:
    """Evaluates ATS rules against a ResumeObject.

    The engine runs every registered rule, catches exceptions per-rule
    (so one failing rule doesn't break the entire audit), and returns
    all findings.
    """

    def __init__(self, rules: list[Rule] | None = None):
        """Initialize with rules. Defaults to ALL_RULES."""
        self.rules = rules if rules is not None else ALL_RULES

    def evaluate(self, resume: ResumeObject) -> RuleEngineResult:
        """Run all rules against the resume.

        Returns a RuleEngineResult with all findings collected.
        """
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
                logger.warning("Rule %s failed with exception: %s", rule.rule_id, e)
                result.errors.append(f"{rule.rule_id}: {e}")
                result.rules_passed += 1  # Don't count as failure

        logger.info(
            "ATS rule engine: %d rules run, %d passed, %d failed, %d findings, %d errors",
            result.rules_run,
            result.rules_passed,
            result.rules_failed,
            len(result.findings),
            len(result.errors),
        )

        return result

    def get_findings_by_dimension(
        self, findings: list[AuditFinding]
    ) -> dict[str, list[AuditFinding]]:
        """Group findings by the dimension of the rule that produced them.

        Uses the rule registry to look up the dimension for each rule_id
        prefix in the finding_id.
        """
        rule_dimensions = {r.rule_id: r.dimension for r in self.rules}
        grouped: dict[str, list[AuditFinding]] = {}

        for finding in findings:
            # finding_id format: "{rule_id}_{resume_id_prefix}"
            rule_id = finding.finding_id.rsplit("_", 1)[0]
            dimension = rule_dimensions.get(rule_id, "other")
            if dimension not in grouped:
                grouped[dimension] = []
            grouped[dimension].append(finding)

        return grouped
