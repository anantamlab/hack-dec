"""Frozen contract: atomic obligations the model registers from text (Track D enforces them).

Grounding rule (code): every Span.text must be a verbatim substring of the text of Span.source
after normalising whitespace, quote marks and dashes. Every numeric or date parameter of the
obligation must appear in at least one of its spans (number match after removing `$`, `,`, `%`).
A clause whose effective date is after `as_of` is accepted as `context` and never enforced.
A span from a limit row binds only when that row is `in_force`.
The model assigns no ids; the register assigns O1, O2, ... and versions on amend.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field


class Span(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(description="'request.question', 'brief', a limit id (ad-limit_NN), an ab-test id, or a field pointer like 'request.budget_usd'")
    text: str = Field(description="verbatim quote from that source")


class CellRef(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    scope_id: str
    ad_id: str


class _Ob(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spans: list[Span] = Field(min_length=1)
    note: str = ""


class GroupCap(_Ob):
    type: Literal["GroupCap"] = "GroupCap"
    members: list[CellRef] = Field(min_length=1)
    cap_usd: Decimal
    effective_on: date | None = None
    family: str | None = Field(None, description="same family = dated versions of one cap; latest effective_on <= as_of binds")


class IndivisibleBlock(_Ob):
    type: Literal["IndivisibleBlock"] = "IndivisibleBlock"
    cell: CellRef
    price_usd: Decimal  # allocation is 0 or exactly this


class AtMostK(_Ob):
    type: Literal["AtMostK"] = "AtMostK"
    members: list[CellRef] = Field(min_length=2)
    k: int = 1


class MinConfirmedOutcomes(_Ob):
    type: Literal["MinConfirmedOutcomes"] = "MinConfirmedOutcomes"
    cells: list[CellRef] | Literal["all"] = "all"
    n: int


class CellExclusion(_Ob):
    type: Literal["CellExclusion"] = "CellExclusion"
    cells: list[CellRef] = Field(min_length=1)
    kind: Literal["creative_compliance", "placement_requirement", "stock", "other"]


class PlacementRequirement(_Ob):
    type: Literal["PlacementRequirement"] = "PlacementRequirement"
    cells: list[CellRef] = Field(min_length=1)
    requirement: str  # what a creative must show/avoid; each funded covered cell needs a `compliant` judgment


class PositiveNetValueRequired(_Ob):
    type: Literal["PositiveNetValueRequired"] = "PositiveNetValueRequired"
    cells: list[CellRef] | Literal["all"] = "all"


class UnitEconomics(_Ob):
    type: Literal["UnitEconomics"] = "UnitEconomics"
    cells: list[CellRef] | Literal["all"] = "all"
    value_per_outcome_usd: Decimal
    incentive_per_outcome_usd: Decimal = Decimal(0)
    effective_on: date | None = None


class TestTerms(_Ob):
    type: Literal["TestTerms"] = "TestTerms"
    media_per_arm_usd: Decimal | None = Field(None, description="media price of one arm; give this or total_media_usd")
    total_media_usd: Decimal | None = Field(None, description="one quoted media price for all arms together "
                                            "(e.g. 'costs $N total'); never split or double it")
    setup_fee_usd: Decimal = Decimal(0)
    arms: int = 2
    required_per_arm: int | None = None
    available_per_arm: int | None = None
    assignable_per_day_per_arm: int | None = None
    review_days: int | None = None
    start_date: date | None = None
    result_deadline: date | None = Field(None, description="only from text that gives a date for using the result")


class RolloutTarget(_Ob):
    type: Literal["RolloutTarget"] = "RolloutTarget"
    cells: list[CellRef] = Field(min_length=1)
    target: Literal["up_to_applicable_caps"] | Decimal = "up_to_applicable_caps"


class BoundedAudit(_Ob):
    type: Literal["BoundedAudit"] = "BoundedAudit"
    report_id: str
    delivery_id: str
    metric: str
    denominator: int
    adjudicated: int | None = Field(None, description="items already reviewed; code checks adjudicated + unresolved == denominator when given")
    known_events: int
    unresolved: int
    max_added_per_unresolved: int = 1


class LinearTerm(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cell: CellRef
    coeff: Decimal = Decimal(1)


class LinearAllocationConstraint(_Ob):
    type: Literal["LinearAllocationConstraint"] = "LinearAllocationConstraint"
    terms: list[LinearTerm] = Field(min_length=1)
    operator: Literal["<=", ">=", "="]
    bound_usd: Decimal


class Deliverable(_Ob):
    type: Literal["Deliverable"] = "Deliverable"
    kind: Literal["completed_test_report", "proposed_test", "test_cost_and_timing", "creative_brief",
                  "timestamp_citation", "reference_disposition", "bounds", "other"]
    description: str
    subject: str | None = None  # e.g. an ab-test id or a delivery id named by the request


Obligation = Annotated[Union[GroupCap, IndivisibleBlock, AtMostK, MinConfirmedOutcomes, CellExclusion,
                             PlacementRequirement, PositiveNetValueRequired, UnitEconomics, TestTerms,
                             RolloutTarget, BoundedAudit, LinearAllocationConstraint, Deliverable],
                       Field(discriminator="type")]


class RegisteredObligation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    obligation_id: str  # O1, O2, ...
    version: int = 1
    status: Literal["binding", "context", "rejected", "withdrawn", "superseded"]
    reason: str = ""  # why context/rejected (grounding failure, future date, not in force)
    body: Obligation


class Judgment(BaseModel):
    """A `J` entry recorded by the model (record_judgment tool)."""

    model_config = ConfigDict(extra="forbid")
    judgment_id: str = ""  # J1, J2 assigned by the ledger
    kind: Literal["creative_compliance", "comparison_validity", "definition_compatibility",
                  "reference_disposition", "binding_unrepresented", "contested_snapshot", "other"]
    subject: str  # cell "scope_id|ad_id", comparison id, delivery id or request unit "Q3"
    verdict: Literal["compliant", "non_compliant", "inconclusive", "clean", "confounded",
                     "contaminated", "incomplete", "compatible", "incompatible", "satisfied",
                     "violated", "unknown", "reference_only", "comparable_benchmark", "not_comparable"]
    evidence_refs: list[str] = Field(default_factory=list, description="source ids or M/D ids")
    note: str = ""
