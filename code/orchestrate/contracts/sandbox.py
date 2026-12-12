"""Frozen contract: evidence records and the per-case sandbox (Track A builds it).

Every record keeps the dataset id as `source_id`. Money is Decimal. Dates are datetime.date.
A sandbox holds only rows visible at `as_of` (section 4.1 of final_architecture.md).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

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

    # ---- helper methods (Track A; no field change). The index is built once, lazily.
    _index: dict | None = PrivateAttr(default=None)

    def _idx(self) -> dict:
        if self._index is None:
            by_id: dict[str, object] = {self.request.case_id: self.request, self.request.campaign_id: self.brief}
            for s in self.scopes:
                by_id[s.scope_id] = s
            for a in self.ads:
                by_id[a.ad_id] = a
            for group in (self.deliveries,):
                for d in group:
                    by_id[d.delivery_id] = d
            for o in self.outcomes:
                by_id[o.report_id] = o
            for r in self.secondaries:
                by_id[r.report_id] = r
            for lim in self.limits:
                by_id[lim.limit_id] = lim
            for seg in self.segments:
                by_id[seg.segment_report_id] = seg
            comps: dict[str, list[ABArmRow]] = {}
            for ab in self.ab_rows:
                comps.setdefault(ab.comparison_id, []).append(ab)
                by_id.setdefault(ab.comparison_id, comps[ab.comparison_id])
                by_id.setdefault(ab.arm_id, ab)
            client = {s.scope_id for s in self.scopes if not s.is_peer}
            cells: dict[tuple[str, str], list[Delivery]] = {}
            for d in self.deliveries:
                if d.scope_id in client and not d.is_peer:
                    cells.setdefault((d.scope_id, d.ad_id), []).append(d)
            cur_out = {(o.delivery_id, o.event): o for o in self.outcomes if o.snapshot == "current"}
            cur_sec = {(r.delivery_id, r.metric): r for r in self.secondaries if r.snapshot == "current"}
            in_force = {(lim.scope_id, lim.ad_id): lim for lim in self.limits if lim.limit_class == "in_force"}
            self._index = dict(by_id=by_id, comps=comps, cells=cells, cur_out=cur_out, cur_sec=cur_sec,
                               in_force=in_force)
        return self._index

    def cells(self) -> list[tuple[str, str]]:
        """Sorted (scope_id, ad_id) client cells with a visible delivery in a client scope."""
        return sorted(self._idx()["cells"])

    def record(self, source_id: str):
        """Record by dataset id (case_id -> request, campaign_id -> brief, comparison id -> its rows)."""
        return self._idx()["by_id"].get(source_id)

    def visible_ids(self) -> set[str]:
        return set(self._idx()["by_id"])

    def scope(self, scope_id: str) -> Scope | None:
        r = self.record(scope_id)
        return r if isinstance(r, Scope) else None

    def in_force_limit(self, scope_id: str, ad_id: str) -> LimitRow | None:
        return self._idx()["in_force"].get((scope_id, ad_id))

    def deliveries_of(self, scope_id: str, ad_id: str) -> list[Delivery]:
        """Client deliveries of one cell, ordered by (delivery_date, delivery_id)."""
        return list(self._idx()["cells"].get((scope_id, ad_id), []))

    def current_outcome(self, delivery_id: str, event: str) -> OutcomeRow | None:
        return self._idx()["cur_out"].get((delivery_id, event))

    def current_secondary(self, delivery_id: str, metric: str) -> SecondaryRow | None:
        return self._idx()["cur_sec"].get((delivery_id, metric))

    def comparisons(self) -> dict[str, list[ABArmRow]]:
        return {k: list(v) for k, v in sorted(self._idx()["comps"].items())}
