"""Frozen contract: verifier verdicts (Track D) and evaluator verdicts (Track E)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["hard", "notice", "advisory"]

# Hard violation codes. The verifier must use exactly these strings.
HARD_CODES = {
    "S1_UNKNOWN_ID", "S1_NOT_CLIENT_AD", "S1_DUPLICATE_CELL", "S2_INELIGIBLE_SCOPE",
    "S3_AMOUNT_FORMAT", "S3_OVER_BUDGET", "S4_SCOPE_CAP", "S5_AD_LIMIT", "S6_ZERO_CAPACITY",
    "S7_SECONDARY_NOT_PROVED",
    "OBL_GROUP_CAP", "OBL_BLOCK", "OBL_AT_MOST_K", "OBL_MIN_OUTCOMES", "OBL_EXCLUDED",
    "OBL_PLACEMENT_COMPLIANCE", "OBL_NET_VALUE", "OBL_ROLLOUT_TARGET", "OBL_LINEAR",
    "DELIVERABLE_MISSING", "COVERAGE_INCOMPLETE", "INVENTORY_MISSING", "UNREPRESENTED_NOT_SATISFIED",
    "CITATION_UNKNOWN", "CITATION_NOT_VISIBLE", "CITATION_NOT_SURFACED", "CITATION_MISSING_REQUIRED",
    "PROSE_NUMBER_UNBOUND", "PROSE_INTERNAL_LABEL", "COMPARISON_ID_UNKNOWN", "COMPARISON_ARMS_WRONG", "COMPARISON_STATUS_KEYS",
    "REPORTED_CELL_UNKNOWN", "FUNDED_CELL_NOT_REPORTED", "OUTPUT_CONTRACT",
}
NOTICE_CODES = {"UNSUPPORTED_PRIMARY", "OBJECTIVE_GAP", "EVENT_LABEL_DIFFERS"}
ADVISORY_CODES = {"UNALLOCATED_WITH_HEADROOM", "INTERVAL_CROSSES_LIMIT", "ZERO_SLACK_AUDIT",
                  "TIED_CELLS", "OLD_EVIDENCE"}


class Violation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    severity: Severity
    path: str = ""  # e.g. "allocations[1]" or "rationale"
    message: str
    expected: str | None = None
    observed: str | None = None
    evidence: list[str] = Field(default_factory=list)


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accepted: bool  # True iff no hard violation and every notice is answered
    violations: list[Violation] = Field(default_factory=list)  # hard
    notices: list[Violation] = Field(default_factory=list)  # need an answer in notice_answers
    advisories: list[Violation] = Field(default_factory=list)


class CaseEvaluation(BaseModel):
    """Evaluator output per case (Track E). Mechanical and semantic results stay separate."""

    model_config = ConfigDict(extra="forbid")
    case_id: str
    verdict: Literal["pass", "pass_with_warnings", "fail", "missing"]
    mechanical_failures: list[Violation] = Field(default_factory=list)
    mechanical_warnings: list[Violation] = Field(default_factory=list)
    semantic: dict[str, str | float | None] = Field(default_factory=dict)  # rubric scores, "unverified" when not run
    metrics: dict[str, float | int | str | None] = Field(default_factory=dict)  # e.g. allocation_match, objective_gap
    notes: list[str] = Field(default_factory=list)
