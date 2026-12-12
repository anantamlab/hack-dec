"""Frozen contract: PlanDraft (what the model submits) and OutputRow (what the assembler writes).

The model writes decisions and prose. Code writes every number in decision_metrics_json,
unallocated_budget_usd and test feasibility fields (from DerivedValue entries).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

OUTPUT_COLUMNS = [
    "case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json",
    "creative_recommendations_json", "comparisons_json", "evidence_refs_json", "rationale",
]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AllocationItem(_M):
    ad_variant_id: str
    scope_id: str
    allocation_usd: Decimal = Field(gt=0, description="positive, at most 2 decimals")


class ReportedCell(_M):
    """A cell that affects the decision. Code fills primary/secondary/spend/outcomes."""

    ad_variant_id: str
    scope_id: str
    role: Literal["funded", "rejected", "reference", "pending", "considered"]
    extra_value_ids: list[str] = Field(default_factory=list, description="D ids (projections, intervals) to attach as forecasts")
    funding_basis: str | None = Field(None, description="answer to UNSUPPORTED_PRIMARY when funding a cell without confirmed primary support")


class CreativeRecommendation(_M):
    ad_variant_id: str | None  # None = new idea with no base variant
    element: str
    proposed_change: str
    reference: str | None = None  # timestamp "00:03–00:04", image detail, or exact copy line
    reason: str
    source_ids: list[str] = Field(default_factory=list)


class ComparisonItem(_M):
    status: Literal["analyzed", "proposed"]
    comparison_id: str | None  # recorded id when analyzed; None when proposed
    arms: list[str]
    varied: list[str]
    held_fixed: list[str]
    finding: str | None = None  # analyzed: what the test showed (both arms, both metrics, pending parts)
    decision_rule: str | None = None  # proposed: the result that would change the plan
    validity: Literal["clean", "confounded", "contaminated", "incomplete"] | None = None
    test_terms_id: str | None = Field(None, description="O id of a TestTerms obligation; code attaches cost and timing fields")


class InventoryDisposition(_M):
    item: str  # ab-test id or a reference id named in the request
    disposition: Literal["used", "excluded"]
    reason: str


class EvidenceRef(_M):
    source_id: str
    detail: str


class CoverageItem(_M):
    unit: str  # request sentence id "Q1".. or an in-force limit id
    maps_to: list[str] = Field(min_length=1, description="O ids, J ids, 'deliverable:<kind>', 'definition', or 'context'")


class NoticeAnswer(_M):
    code: str  # notice code being answered, e.g. UNSUPPORTED_PRIMARY
    subject: str
    answer: str


class PlanDraft(_M):
    allocations: list[AllocationItem]
    reported_cells: list[ReportedCell]
    creative_recommendations: list[CreativeRecommendation]
    comparisons: list[ComparisonItem]
    inventory_dispositions: list[InventoryDisposition]
    evidence_refs: list[EvidenceRef]
    rationale: str
    coverage_map: list[CoverageItem]
    notice_answers: list[NoticeAnswer] = Field(default_factory=list)


class OutputRow(_M):
    """One CSV row. JSON columns hold compact JSON arrays (separators ',' ':', ensure_ascii False)."""

    case_id: str
    allocations_json: str
    unallocated_budget_usd: str  # rendered number, e.g. "15" or "12.5"
    decision_metrics_json: str
    creative_recommendations_json: str
    comparisons_json: str
    evidence_refs_json: str
    rationale: str
