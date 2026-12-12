"""Frozen contract: derived values (Track A computes them, everyone else reads them).

Exact values are rationals stored as (numerator, denominator) integers. `display` is the value
rounded half-even to 2 decimals (matches all 11 exact ties in sample_output.csv) (money, percent) or an int (counts). Display never decides a check.
Status precedence (final_architecture.md 4.3 rule 3, first match wins):
  unavailable (no usable input or zero denominator) > pending > unavailable (missing/incompatible)
  > partial_window > confirmed.  A confirmed zero count stays confirmed with value 0; the cost per
  outcome on it is None with status `unavailable`.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["confirmed", "pending", "unavailable", "partial_window", "projected"]


class Population(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected: list[str] = Field(default_factory=list, description="delivery ids that should contribute")
    included: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    pending: list[str] = Field(default_factory=list)
    incompatible: list[str] = Field(default_factory=list)


class DerivedValue(BaseModel):
    """A `D` ledger entry. `value_id` is assigned by the ledger (D1, D2, ...)."""

    model_config = ConfigDict(extra="forbid")
    value_id: str = ""
    formula: str  # e.g. "cost_per_outcome", "secondary_rate", "net_value", "sum", "projection_floor"
    name: str  # metric name as written in output (e.g. "cost_per_outcome", request.secondary_metric)
    unit: Literal["USD", "percent", "count", "ratio", "days", "date"]
    exact: tuple[int, int] | None  # (numerator, denominator) of the exact rational; None if no value
    display: float | int | str | None  # rounded value written to output; str only for dates
    status: Status
    operands: dict[str, str | int | float | None] = Field(default_factory=dict, description="named inputs, e.g. spend_usd, count, numerator, denominator")
    source_ids: list[str] = Field(default_factory=list, description="rows this value is computed from")
    population: Population | None = None
    settles_on: str | None = None  # ISO date of the earliest pending settlement, when pending
    note: str | None = None


class SecondaryCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: DerivedValue  # the rate (percent)
    numerator: int | None
    denominator: int | None
    operator: Literal["<=", ">="]
    limit: Decimal
    meets_limit: bool | None  # exact cross-multiplication; None when status is not confirmed


class CellMetrics(BaseModel):
    """Everything the plan reports about one (scope, ad) cell or one pooled population."""

    model_config = ConfigDict(extra="forbid")
    scope_id: str | None  # None for a pooled population across scopes (e.g. an A/B arm)
    ad_id: str | None
    delivery_ids: list[str]
    spend_usd: Decimal
    qualifying_outcomes: DerivedValue  # count of request.success_event (stage outcome)
    primary: DerivedValue  # per request.objective; name "cost_per_outcome" | "max_confirmed_outcomes" | "net_value"
    secondary: SecondaryCheck
    eligible: bool | None
    scope_cap_usd: Decimal | None
    in_force_limit_id: str | None
    in_force_limit_usd: Decimal | None
    remaining_capacity: int | None
