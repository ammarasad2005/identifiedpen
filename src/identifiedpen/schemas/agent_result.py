"""Agent Result schema (V7 G.4).

The envelope that every agent returns. Carries the agent's specific output
(findings, recommendations, validation, or synthesis ref) plus metadata
(confidence, traceability, errors).

Stability: Mostly Stable (V7 H.1)
Schema version: 1.0

Dependencies: common.py (Traceability), finding.py (AuditFinding),
              recommendation.py (OptimizationRecommendation),
              validation.py (ValidationResult)
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator

from .common import Traceability
from .finding import AuditFinding
from .recommendation import OptimizationRecommendation
from .validation import ValidationResult


class ResultType(str, Enum):
    """Type of result an agent produces."""

    FINDINGS = "findings"
    """Audit agent: produces a list of AuditFinding objects."""

    RECOMMENDATIONS = "recommendations"
    """Optimizer generator: produces a list of OptimizationRecommendation objects."""

    VALIDATION = "validation"
    """Validation agent: produces a ValidationResult."""

    SYNTHESIS = "synthesis"
    """Synthesis agent: produces an AuditReport or OptimizedResume (referenced by ID)."""


class AgentErrorType(str, Enum):
    """Type of agent error."""

    TIMEOUT = "timeout"
    """Agent exceeded its latency budget."""

    LLM_FAILURE = "llm_failure"
    """LLM API call failed (rate limit, service error, etc.)."""

    PARSE_FAILURE = "parse_failure"
    """Agent could not parse the LLM response."""

    INVALID_INPUT = "invalid_input"
    """Agent received invalid input (schema validation failed)."""

    INTERNAL = "internal"
    """Unexpected internal error."""


class AgentError(BaseModel):
    """An error produced by an agent that failed to complete."""

    error_type: AgentErrorType = Field(..., description="Type of error")
    message: str = Field(
        ..., min_length=1, description="Human-readable error message"
    )
    recoverable: bool = Field(
        ...,
        description="Can the orchestrator proceed without this agent's output?",
    )


class AgentResult(BaseModel):
    """The envelope that every agent returns (V7 G.4).

    Every agent returns this envelope. The specific output varies by agent
    type (findings for audit agents, recommendations for optimizer agents,
    validation for validation agents, synthesis_ref for synthesis agents)
    but the envelope is constant.

    An agent either produces exactly one output type OR an error — never
    both, never neither.
    """

    schema_version: str = Field("1.0", description="Contract version")
    agent_id: str = Field(
        ..., min_length=1, description="Which agent produced this result"
    )
    run_id: str = Field(
        ..., min_length=1, description="Run identifier, echoed from RunContext"
    )
    result_type: ResultType = Field(..., description="Type of result")

    # Agent-specific output (exactly one should be populated, unless error)
    findings: Optional[list[AuditFinding]] = Field(
        None, description="Findings, if result_type is 'findings'"
    )
    recommendations: Optional[list[OptimizationRecommendation]] = Field(
        None, description="Recommendations, if result_type is 'recommendations'"
    )
    validation_result: Optional[ValidationResult] = Field(
        None, description="Validation result, if result_type is 'validation'"
    )
    synthesis_output_ref: Optional[str] = Field(
        None,
        description="Reference to synthesized output (report_id or optimized_resume_id), if result_type is 'synthesis'",
    )

    # Metadata
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Agent self-assessed confidence in its output",
    )
    traceability: Traceability = Field(
        ..., description="Reproducibility metadata"
    )

    # Error (if the agent failed)
    error: Optional[AgentError] = Field(
        None, description="Error, if the agent failed"
    )

    @model_validator(mode="after")
    def exactly_one_output_or_error(self) -> "AgentResult":
        """An agent produces exactly one output type, or an error — not both.

        When error is present, no output fields should be populated.
        When error is absent, exactly one output field must be populated
        matching the result_type.
        """
        outputs = [
            self.findings,
            self.recommendations,
            self.validation_result,
            self.synthesis_output_ref,
        ]
        populated = [o for o in outputs if o is not None]

        if self.error is not None:
            if populated:
                raise ValueError(
                    "Errored agents must not produce findings, recommendations, "
                    "validation_result, or synthesis_output_ref"
                )
            return self

        # No error: exactly one output must be present
        if len(populated) == 0:
            raise ValueError(
                "Non-errored agents must produce at least one output "
                "(findings, recommendations, validation_result, or synthesis_output_ref)"
            )
        if len(populated) > 1:
            raise ValueError(
                "Agents must produce exactly one output type "
                "(got multiple of findings/recommendations/validation_result/synthesis_output_ref)"
            )

        # Validate that the output matches result_type
        expected_map = {
            ResultType.FINDINGS: self.findings,
            ResultType.RECOMMENDATIONS: self.recommendations,
            ResultType.VALIDATION: self.validation_result,
            ResultType.SYNTHESIS: self.synthesis_output_ref,
        }
        if expected_map.get(self.result_type) is None:
            raise ValueError(
                f"result_type is '{self.result_type.value}' but the corresponding "
                f"output field is not populated"
            )

        return self
