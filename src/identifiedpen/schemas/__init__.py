"""IdentifiedPen Data Contract (V7).

The schemas package is the innermost layer of the system. Everything
depends on schemas; schemas depend on nothing. These are the canonical
data structures that flow between all components.

Usage:
    from identifiedpen.schemas import ResumeObject, AuditFinding, AuditReport

Stability: The schemas/ package is the most stable part of the repository.
Changes are additive only (new optional fields, new enum values) and
versioned via the schema_version field on every object.

Contract version: 1.0
"""

# Common shared sub-types
from .common import Range, Traceability

# Resume (V7 A)
from .resume import (
    ResumeObject,
    ContactBlock,
    Role,
    Bullet,
    EducationEntry,
    SkillsSection,
    ProjectEntry,
    CertEntry,
    StructuralStatus,
)

# JD Keywords (V7 G.4)
from .jd import JDKeyword, JDKeywordList, KeywordRequirement

# Finding (V7 B)
from .finding import (
    AuditFinding,
    ResumeLocation,
    FindingCategory,
    FindingTier,
    FindingValidationStatus,
)

# Validation (V7 C)
from .validation import ValidationResult, ValidationType

# Recommendation (V7 D)
from .recommendation import (
    OptimizationRecommendation,
    ChangeRecord,
    Lever,
    ChangeType,
    VerificationStatus,
)

# Optimized Resume (V7 E)
from .optimized_resume import (
    OptimizedResume,
    DiffEntry,
    UnactionedFinding,
    VerificationSummary,
    UnactionedReason,
)

# Audit Report (V7 F)
from .audit_report import (
    AuditReport,
    RunMetadata,
    ConfidenceSummary,
    ConflictEntry,
    ConflictResolution,
    FinalFormatCheck,
)

# Run Context (V7 G.4)
from .run_context import RunContext, PipelinePhase

# Agent Result (V7 G.4)
from .agent_result import (
    AgentResult,
    AgentError,
    AgentErrorType,
    ResultType,
)

__all__ = [
    # Common
    "Range",
    "Traceability",
    # Resume
    "ResumeObject",
    "ContactBlock",
    "Role",
    "Bullet",
    "EducationEntry",
    "SkillsSection",
    "ProjectEntry",
    "CertEntry",
    "StructuralStatus",
    # JD Keywords
    "JDKeyword",
    "JDKeywordList",
    "KeywordRequirement",
    # Finding
    "AuditFinding",
    "ResumeLocation",
    "FindingCategory",
    "FindingTier",
    "FindingValidationStatus",
    # Validation
    "ValidationResult",
    "ValidationType",
    # Recommendation
    "OptimizationRecommendation",
    "ChangeRecord",
    "Lever",
    "ChangeType",
    "VerificationStatus",
    # Optimized Resume
    "OptimizedResume",
    "DiffEntry",
    "UnactionedFinding",
    "VerificationSummary",
    "UnactionedReason",
    # Audit Report
    "AuditReport",
    "RunMetadata",
    "ConfidenceSummary",
    "ConflictEntry",
    "ConflictResolution",
    "FinalFormatCheck",
    # Run Context
    "RunContext",
    "PipelinePhase",
    # Agent Result
    "AgentResult",
    "AgentError",
    "AgentErrorType",
    "ResultType",
]

__version__ = "1.0"
