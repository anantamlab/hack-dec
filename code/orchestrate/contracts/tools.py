"""Frozen contract: argument models of the 8 model-facing tools (integrator builds the tool layer).

Every tool result is a JSON object: {"ok": true, ...} or {"ok": false, "error": {"code", "message"}}.
Every source row in a result carries its `source_id`; every derived value carries its `value_id`.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .obligations import CellRef, Judgment, Obligation
from .plan import PlanDraft


class _A(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GetEvidenceArgs(_A):
    """Read visible rows of one view with typed filters (no free SQL)."""

    view: Literal["cell", "deliveries", "outcomes", "secondaries", "limits", "comparison", "segments",
                  "creative", "peers", "scopes", "brief"]
    scope_id: str | None = None
    ad_id: str | None = None
    delivery_id: str | None = None
    comparison_id: str | None = None
    include_superseded: bool = False
    page: int = 0


class InspectMediaArgs(_A):
    ad_id: str
    panel: int | None = None
    delivery_id: str | None = Field(None, description="limit sampling to this delivery's played window")
    mode: Literal["overview", "played_window", "times", "crop"] = "overview"
    times_ms: list[int] = Field(default_factory=list, max_length=12)
    crop_box: tuple[float, float, float, float] | None = Field(None, description="x0,y0,x1,y1 as fractions 0..1")
    question: str = Field("", description="what you are checking; recorded with the observation")


class CalcArgs(_A):
    operation: Literal["cell_metrics", "pooled_metrics", "rate", "ratio", "per_100", "net_value",
                       "projection_floor", "stress_test", "wilson_interval", "difference", "sum", "bounded_audit"]
    delivery_ids: list[str] = Field(default_factory=list)
    cell: CellRef | None = None
    operands: dict[str, Decimal | int | str] = Field(default_factory=dict)
    label: str = ""
    projected: bool = Field(False, description="true when an operand is a forecast or a planned amount (projected "
                            "outcomes, a future spend): the value gets status projected")


class RegisterObligationsArgs(_A):
    add: list[Obligation] = Field(default_factory=list)
    withdraw: list[str] = Field(default_factory=list, description="O ids to withdraw")
    reason: str = ""


class RecordJudgmentsArgs(_A):
    judgments: list[Judgment] = Field(min_length=1)


class SolveAllocationArgs(_A):
    objective: Literal["max_projected_outcomes", "min_blended_cost", "max_net_value", "max_total_spend",
                       "priority_fill"] = "max_projected_outcomes"
    priority: list[CellRef] = Field(default_factory=list, description="for priority_fill: cells in the order to fill")
    candidate_cells: list[CellRef] | None = Field(None, description="restrict to these cells; default: every legal cell")
    budget_usd: Decimal | None = Field(None, description="default: request budget")


class PlanTestArgs(_A):
    test_terms_id: str
    rollout_total_usd: Decimal | None = Field(None, description="default: total of the last draft")


class SubmitPlanArgs(_A):
    plan: PlanDraft
    dry_run: bool = Field(False, description="true = check only (check_plan); false = final submission")


TOOL_ARG_MODELS: dict[str, type[BaseModel]] = {
    "get_evidence": GetEvidenceArgs,
    "inspect_media": InspectMediaArgs,
    "calc": CalcArgs,
    "register_obligations": RegisterObligationsArgs,
    "record_judgments": RecordJudgmentsArgs,
    "solve_allocation": SolveAllocationArgs,
    "plan_test": PlanTestArgs,
    "submit_plan": SubmitPlanArgs,
}
