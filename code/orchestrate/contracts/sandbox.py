"""Frozen contract: evidence records and the per-case sandbox (Track A builds it).

Every record keeps the dataset id as `source_id`. Money is Decimal. Dates are datetime.date.
A sandbox holds only rows visible at `as_of` (section 4.1 of final_architecture.md).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Objective = Literal["cost_per_outcome", "max_confirmed_outcomes", "net_value"]
Operator = Literal["<=", ">="]
SnapshotRole = Literal["current", "superseded", "contested"]
LimitClass = Literal["in_force", "superseded", "announced_not_effective"]


class _Rec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RequestRow(_Rec):
    case_id: str
    campaign_id: str
    question: str
    as_of: date
    decision_deadline: date | None
    budget_usd: Decimal
    objective: Objective
    success_event: str
    outcome_value_usd: Decimal | None
    incentive_cost_usd: Decimal | None
    secondary_metric: str
    secondary_operator: Operator
    secondary_limit_pct: Decimal
    sentences: list[str] = Field(default_factory=list, description="question split into sentences; unit ids Q1..Qn")


class Brief(_Rec):
    campaign_id: str
    brand: str
    path: str
    text: str
    total_budget_usd: Decimal | None
    testing_allowance_usd: Decimal | None


class Scope(_Rec):
    scope_id: str
    case_id: str | None
    country: str | None
    region: str | None
    audience: str | None
    platform: str | None
    channel: str | None
    device: str | None
    os: str | None
    language: str | None
    age_band: str | None
    eligible: bool | None  # None for peer scopes
    max_spend_usd: Decimal | None  # None = no recorded cap (policy H-1: no ceiling)
    is_peer: bool


class MediaRef(_Rec):
    path: str  # relative to dataset root, e.g. "media/amul/x.jpg"
    panel: int  # 0-based index inside a carousel; 0 for single media
    kind: Literal["image", "video"]


class Ad(_Rec):
    ad_id: str
    campaign_id: str
    ad_copy: str | None
    cta: str | None
    media: list[MediaRef]
    ad_source: Literal["campaign", "peer"]
    brand: str | None
    is_peer: bool


class Delivery(_Rec):
    delivery_id: str
    scope_id: str
    ad_id: str
    delivery_date: date
    impressions: int
    clicks: int
    interactions: int
    video_starts: int | None
    spend_usd: Decimal
    is_peer: bool


class OutcomeRow(_Rec):
    report_id: str
    delivery_id: str
    event: str
    stage: Literal["funnel", "outcome"]
    count: int | None  # None = pending
    reported_on: date
    settles_on: date | None
    measurement_definition: str | None
    snapshot: SnapshotRole


class SecondaryRow(_Rec):
    report_id: str
    delivery_id: str
    metric: str
    numerator: int | None  # None = pending
    denominator: int | None
    window_days: int | None
    reported_on: date
    settles_on: date | None
    snapshot: SnapshotRole


class LimitRow(_Rec):
    limit_id: str
    scope_id: str
    ad_id: str
    max_spend_usd: Decimal | None
    remaining_capacity: int | None
    effective_on: date
    reported_on: date
    reason: str | None
    limit_class: LimitClass


class ABArmRow(_Rec):
    comparison_id: str
    arm_id: str
    delivery_id: str
    assignment_method: str | None
    changed_element: str | None
    held_fixed: str | None
    reported_on: date


class SegmentRow(_Rec):
    segment_report_id: str
    delivery_id: str
    start_ms: int
    end_ms: int
    playbacks_at_start: int
    playbacks_at_end: int
    cta_clicks: int
    reported_on: date


class Sandbox(_Rec):
    """Immutable, visible-only view of one case.

    Required helper behaviour (implemented in orchestrate.gateway):
    - `cells()`  -> sorted list of (scope_id, ad_id) client cells that have a visible delivery
      in a client scope of the case (eligible or not).
    - `record(source_id)` -> the record (any type above, the RequestRow for case_id, the Brief for
      campaign_id) or None. `visible_ids()` -> set of every source_id in the sandbox.
    - `in_force_limit(scope_id, ad_id)` -> LimitRow | None (latest effective_on <= as_of among
      reported_on <= as_of rows).
    """

    request: RequestRow
    brief: Brief
    scopes: list[Scope]  # client scopes of the case + peer scopes of peer deliveries
    ads: list[Ad]  # client ads seen in case deliveries + peer ads of the campaign
    deliveries: list[Delivery]
    outcomes: list[OutcomeRow]
    secondaries: list[SecondaryRow]
    limits: list[LimitRow]
    ab_rows: list[ABArmRow]
    segments: list[SegmentRow]
    digest: str  # sha256 over the canonical JSON of the visible content
    withheld_rows: int = Field(0, description="rows dropped by the cutoff; evaluator only, never shown to the model")
