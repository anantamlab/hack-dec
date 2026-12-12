"""Track D acceptance: worked plans pass, each mutation gives its exact code, legal alternatives pass."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from orchestrate.contracts.obligations import (
    AtMostK, BoundedAudit, CellExclusion, CellRef, Deliverable, GroupCap, IndivisibleBlock, Judgment,
    LinearAllocationConstraint, LinearTerm, MinConfirmedOutcomes, PlacementRequirement, PositiveNetValueRequired,
    RolloutTarget, Span,
)
from orchestrate.contracts.plan import (
    AllocationItem, ComparisonItem, CoverageItem, EvidenceRef, NoticeAnswer, OutputRow, PlanDraft, ReportedCell,
)
from orchestrate.contracts.sandbox import (
    Ad, Brief, Delivery, LimitRow, OutcomeRow, RequestRow, Sandbox, Scope, SecondaryRow,
)
from orchestrate.contracts.verdict import HARD_CODES
from orchestrate.obligations import Register
from orchestrate.verify import verify
from tests._d_fixtures import (
    StubLedger, all_metrics, all_source_ids, build_sandbox, derived_values, future_row_ids, load_requests,
    plan_cited_ids, pooled, split_sentences, worked_plan, worked_rows,
)

REQS = {r.case_id: r for r in load_requests()}
ROWS = worked_rows()

# Prose numbers of the worked plans that are derived figures with no D value in the test ledger
# (per-$100 rates, margins to the limit, ratios, a stress test, a lift, a difference of two test
# figures). In a run the model computes them with `calc`, which adds the D values to the bound set.
PROSE_RESIDUE = {
    ("case_05", "41.51"), ("case_05", "28.57"), ("case_07", "26"), ("case_12", "$5.39"), ("case_12", "$4.70"),
    ("case_21", "4.12"), ("case_21", "4.44"), ("case_28", "9.52%"), ("case_32", "50%"), ("case_34", "5.28"),
    ("case_34", "0.71"), ("case_636", "$10"),
}
# With only the cited ids surfaced, two more numbers come from rows the plan did not cite.
PROSE_RESIDUE_CITED_ONLY = PROSE_RESIDUE | {("case_06", "37"), ("case_20", "37")}


class Case:
    def __init__(self, case_id: str, sb: Sandbox | None = None):
        self.sb = sb or build_sandbox(REQS[case_id])
        self.m = all_metrics(self.sb)
        self.plan = worked_plan(self.sb, ROWS[case_id])
        self.reg = Register(self.sb)
        self.judgments: list[Judgment] = []

    def ledger(self, surfaced=None):
        s = all_source_ids(self.sb) if surfaced is None else surfaced
        return StubLedger(surfaced=s, values=derived_values(self.sb, self.m), judgments=self.judgments)

    def run(self, plan=None, fn=None, row=None, ledger=None):
        return verify(self.sb, plan or self.plan, self.reg, ledger or self.ledger(), self.m, row=row, max_total_fn=fn)


def codes(v) -> set[str]:
    return {x.code for x in v.violations}


def with_question(sb: Sandbox, extra: str) -> Sandbox:
    q = sb.request.question + " " + extra
    req = sb.request.model_copy(update={"question": q, "sentences": split_sentences(q)})
    return sb.model_copy(update={"request": req})


def coverage(sb) -> list[CoverageItem]:
    return [CoverageItem(unit=f"Q{i}", maps_to=["context"]) for i in range(1, len(sb.request.sentences) + 1)]


def fund(c: Case, plan: PlanDraft, scope_id: str, ad_id: str, amount) -> PlanDraft:
    """Add an allocation with its role and its required citations (no numbers in the details)."""
    allocs = [a for a in plan.allocations if (a.scope_id, a.ad_variant_id) != (scope_id, ad_id)]
    allocs.append(AllocationItem(ad_variant_id=ad_id, scope_id=scope_id, allocation_usd=Decimal(str(amount))))
    cells = [r for r in plan.reported_cells if (r.scope_id, r.ad_variant_id) != (scope_id, ad_id)]
    cells.append(ReportedCell(ad_variant_id=ad_id, scope_id=scope_id, role="funded"))
    m = c.m[(scope_id, ad_id)]
    have = {e.source_id for e in plan.evidence_refs}
    need = m.qualifying_outcomes.source_ids + m.secondary.value.source_ids + ([m.in_force_limit_id] if m.in_force_limit_id else [])
    refs = plan.evidence_refs + [EvidenceRef(source_id=s, detail="cell evidence") for s in need if s not in have]
    return plan.model_copy(update={"allocations": allocs, "reported_cells": cells, "evidence_refs": refs})


def unfund(plan: PlanDraft, scope_id: str, ad_id: str) -> PlanDraft:
    allocs = [a for a in plan.allocations if (a.scope_id, a.ad_variant_id) != (scope_id, ad_id)]
    cells = [r.model_copy(update={"role": "considered"}) if (r.scope_id, r.ad_variant_id) == (scope_id, ad_id) else r
             for r in plan.reported_cells]
    return plan.model_copy(update={"allocations": allocs, "reported_cells": cells})


def set_amount(plan: PlanDraft, scope_id: str, ad_id: str, amount) -> PlanDraft:
    return plan.model_copy(update={"allocations": [
        a.model_copy(update={"allocation_usd": Decimal(str(amount))}) if (a.scope_id, a.ad_variant_id) == (scope_id, ad_id)
        else a for a in plan.allocations]})


# ---------------------------------------------------------------- worked plans

@pytest.mark.parametrize("case_id", sorted(REQS))
def test_worked_plan_passes_hard_checks(case_id):
    c = Case(case_id)
    cited = plan_cited_ids(c.plan)
    v = c.run(ledger=StubLedger(surfaced=cited, values=derived_values(c.sb, c.m)))
    other = [x for x in v.violations if x.code != "PROSE_NUMBER_UNBOUND"]
    assert other == [], [(x.code, x.path, x.message) for x in other]
    assert v.notices == []
    residue = {(case_id, x.observed) for x in v.violations}
    assert residue <= PROSE_RESIDUE_CITED_ONLY, residue - PROSE_RESIDUE_CITED_ONLY


def test_worked_plan_residue_is_counted():
    found = set()
    for case_id in REQS:
        c = Case(case_id)
        v = c.run()  # whole dossier surfaced, as in a run
        found |= {(case_id, x.observed) for x in v.violations if x.code == "PROSE_NUMBER_UNBOUND"}
    assert found == PROSE_RESIDUE


# ---------------------------------------------------------------- mutations (case_01 unless stated)

def test_baseline_case_01_accepted():
    c = Case("case_01")
    v = c.run()
    assert v.accepted, v.violations


def _first_ineligible_passing(c: Case):
    for cell, m in sorted(c.m.items()):
        if m.eligible is False and m.secondary.meets_limit and m.primary.status == "confirmed" \
                and (m.scope_cap_usd is None or m.scope_cap_usd >= 1) and c.m[cell].qualifying_outcomes.display:
            return cell
    raise AssertionError("no ineligible passing cell")


def test_mutation_ineligible_scope():
    c = Case("case_02")
    s, a = _first_ineligible_passing(c)
    v = c.run(fund(c, c.plan, s, a, 1))
    assert codes(v) == {"S2_INELIGIBLE_SCOPE"}
    assert v.violations[0].evidence == [s]


def test_mutation_over_scope_cap():
    c = Case("case_01")
    v = c.run(set_amount(c.plan, "scope_29", "ad_13", 111))
    assert codes(v) == {"S4_SCOPE_CAP"}
    x = v.violations[0]
    assert (x.expected, x.observed, x.evidence) == ("<= 110", "111", ["scope_29"])


def test_mutation_announced_limit_used():
    c = Case("case_01")
    asof = c.sb.request.as_of
    fut = LimitRow(limit_id="ad-limit_9001", scope_id="scope_110", ad_id="ad_12", max_spend_usd=Decimal(70),
                   remaining_capacity=20, effective_on=asof + timedelta(days=5), reported_on=asof,
                   reason="Boston operations may raise this placement to $70 next week.",
                   limit_class="announced_not_effective")
    c.sb = c.sb.model_copy(update={"limits": c.sb.limits + [fut]})
    plan = set_amount(set_amount(c.plan, "scope_110", "ad_12", 70), "scope_29", "ad_13", 110)
    v = c.run(plan)
    assert codes(v) == {"S5_AD_LIMIT"}
    assert v.violations[0].evidence == ["ad-limit_01"] and v.violations[0].expected == "<= 55"


def test_mutation_pending_secondary_funded():
    c = Case("case_01")
    assert c.m[("scope_29", "ad_12")].secondary.value.status == "pending"
    plan = fund(c, unfund(c.plan, "scope_29", "ad_13"), "scope_29", "ad_12", 110)
    v = c.run(plan)
    assert codes(v) == {"S7_SECONDARY_NOT_PROVED"}
    assert "secondary-report_04" in v.violations[0].evidence


def test_mutation_split_block():
    c = Case("case_01")
    [r] = c.reg.add([IndivisibleBlock(cell=CellRef(scope_id="scope_110", ad_id="ad_12"), price_usd=Decimal(55),
                                      spans=[Span(source="ad-limit_01", text="cleared up to $55 of additional spend")])])
    assert r.status == "binding", r.reason
    assert c.run().accepted
    v = c.run(set_amount(c.plan, "scope_110", "ad_12", 50))
    assert codes(v) == {"OBL_BLOCK"}
    assert v.violations[0].expected == "0 or 55"


def test_mutation_group_cap_plus_one_dollar():
    c = Case("case_01")
    c.sb = with_question(c.sb, "Keep Boston and Seattle together at or below $164.")
    c.plan = c.plan.model_copy(update={"coverage_map": coverage(c.sb)})
    c.reg = Register(c.sb)
    [r] = c.reg.add([GroupCap(members=[CellRef(scope_id="scope_110", ad_id="ad_12"),
                                       CellRef(scope_id="scope_29", ad_id="ad_13")], cap_usd=Decimal(164),
                              spans=[Span(source="request.question", text="together at or below $164")])])
    assert r.status == "binding", r.reason
    v = c.run()
    assert codes(v) == {"OBL_GROUP_CAP"}
    assert (v.violations[0].expected, v.violations[0].observed) == ("<= 164", "165")
    assert c.run(set_amount(c.plan, "scope_29", "ad_13", 109)).accepted


def test_mutation_inconclusive_placement():
    c = Case("case_01")
    [r] = c.reg.add([PlacementRequirement(cells=[CellRef(scope_id="scope_29", ad_id="ad_13")],
                                          requirement="opening shot shows ordering ahead",
                                          spans=[Span(source="request.question", text="propose a single opening-shot test")])])
    assert r.status == "binding", r.reason
    c.judgments = [Judgment(kind="creative_compliance", subject="scope_29|ad_13", verdict="inconclusive")]
    v = c.run()
    assert codes(v) == {"OBL_PLACEMENT_COMPLIANCE"}
    assert v.violations[0].observed == "inconclusive"
    c.judgments.append(Judgment(kind="creative_compliance", subject="scope_29|ad_13", verdict="compliant"))
    assert c.run().accepted


def test_mutation_prose_number_unbound():
    c = Case("case_01")
    plan = c.plan.model_copy(update={"rationale": c.plan.rationale + " Seattle should add 1,234.56 orders."})
    v = c.run(plan)
    assert codes(v) == {"PROSE_NUMBER_UNBOUND"}
    x = v.violations[0]
    assert x.path == "rationale" and x.observed == "1,234.56" and "nearest" in x.expected


def test_mutation_empty_plan_against_rollout_duty():
    c = Case("case_01")
    cells = [CellRef(scope_id="scope_110", ad_id="ad_12"), CellRef(scope_id="scope_29", ad_id="ad_13")]
    [r] = c.reg.add([RolloutTarget(cells=cells, spans=[Span(source="request.question", text="Divide the $180")])])
    assert r.status == "binding", r.reason
    calls = []

    def t_star(sb, metrics, obligations, cells_, budget, judgments=()):
        calls.append((len(cells_), budget))
        return Decimal(165)

    assert c.run(fn=t_star).accepted
    empty = c.plan
    for a in list(empty.allocations):
        empty = unfund(empty, a.scope_id, a.ad_variant_id)
    v = c.run(empty, fn=t_star)
    assert codes(v) == {"OBL_ROLLOUT_TARGET"}
    x = v.violations[0]
    assert (x.expected, x.observed) == ("165", "0") and "T* = 165" in x.message
    assert {a.code for a in v.advisories} == {"UNALLOCATED_WITH_HEADROOM"}
    assert calls and calls[0] == (2, Decimal(180))


def test_mutation_missing_comparison_disposition():
    c = Case("case_01")
    v = c.run(c.plan.model_copy(update={"inventory_dispositions": []}))
    assert codes(v) == {"INVENTORY_MISSING"}


def test_mutation_budget_exceeded():
    c = Case("case_01")
    c.sb = c.sb.model_copy(update={"request": c.sb.request.model_copy(update={"budget_usd": Decimal(160)})})
    v = c.run()
    assert codes(v) == {"S3_OVER_BUDGET"}
    assert (v.violations[0].expected, v.violations[0].observed) == ("<= 160", "165")


def test_mutation_three_decimal_amount():
    c = Case("case_01")
    v = c.run(set_amount(c.plan, "scope_110", "ad_12", "54.995"))
    assert codes(v) == {"S3_AMOUNT_FORMAT"}


def test_mutation_missing_coverage_unit():
    c = Case("case_01")
    v = c.run(c.plan.model_copy(update={"coverage_map": c.plan.coverage_map[:1] + c.plan.coverage_map[2:]}))
    assert codes(v) == {"COVERAGE_INCOMPLETE"}
    assert "Q2" in v.violations[0].message


def test_mutation_uncited_funded_secondary():
    c = Case("case_01")
    refs = [e for e in c.plan.evidence_refs if e.source_id != "secondary-report_02"]
    v = c.run(c.plan.model_copy(update={"evidence_refs": refs}))
    assert codes(v) == {"CITATION_MISSING_REQUIRED"}
    assert v.violations[0].evidence == ["secondary-report_02"]


def test_mutation_cited_future_row():
    c = Case("case_01")
    fut = future_row_ids(c.sb.request)[0]
    refs = c.plan.evidence_refs + [EvidenceRef(source_id=fut, detail="later report")]
    v = c.run(c.plan.model_copy(update={"evidence_refs": refs}))
    assert codes(v) == {"CITATION_NOT_VISIBLE"}
    assert v.violations[0].observed == fut


# ---------------------------------------------------------------- legal alternatives

def test_plan_with_cents_passes():
    c = Case("case_01")
    v = c.run(set_amount(c.plan, "scope_110", "ad_12", "54.50"))
    assert v.accepted, v.violations


def test_legal_alternative_with_equal_total_passes():
    c = Case("case_16")
    assert c.run().accepted
    a = {(x.scope_id, x.ad_variant_id): x.allocation_usd for x in c.plan.allocations}
    plan = set_amount(set_amount(c.plan, "scope_93", "ad_69", a[("scope_93", "ad_69")] - 5),
                      "scope_93", "ad_70", a[("scope_93", "ad_70")] + 5)
    v = c.run(plan)
    assert v.accepted, [(x.code, x.message) for x in v.violations]


def test_rollout_any_split_with_t_star_passes():
    c = Case("case_16")
    cells = [CellRef(scope_id="scope_93", ad_id="ad_69"), CellRef(scope_id="scope_93", ad_id="ad_70")]
    c.reg.add([RolloutTarget(cells=cells, spans=[Span(source="request.question", text=c.sb.request.sentences[0][:20])])])
    a = {(x.scope_id, x.ad_variant_id): x.allocation_usd for x in c.plan.allocations}
    t = a[("scope_93", "ad_69")] + a[("scope_93", "ad_70")]
    fn = lambda *args, **kw: t  # noqa: E731
    assert c.run(fn=fn).accepted
    plan = set_amount(set_amount(c.plan, "scope_93", "ad_69", a[("scope_93", "ad_69")] - 5),
                      "scope_93", "ad_70", a[("scope_93", "ad_70")] + 5)
    assert c.run(plan, fn=fn).accepted


# ---------------------------------------------------------------- bounded audit (S7 second proof)

def audit_sandbox(known: int) -> Sandbox:
    q = (f"Fund the Austin card only if its complaint rate stays at or below 2%. Report secondary-report_9001 holds "
         f"{known} known complaints among 98 adjudicated reviews of a fixed denominator of 100, with 2 unresolved; "
         f"each unresolved review adds at most one complaint.")
    req = RequestRow(case_id="case_9001", campaign_id="campaign_9001", question=q, as_of=date(2026, 6, 5),
                     decision_deadline=None, budget_usd=Decimal(100), objective="cost_per_outcome",
                     success_event="order", outcome_value_usd=None, incentive_cost_usd=None,
                     secondary_metric="complaint_rate", secondary_operator="<=", secondary_limit_pct=Decimal(2),
                     sentences=split_sentences(q))
    return Sandbox(
        request=req,
        brief=Brief(campaign_id="campaign_9001", brand="x", path="x.md", text="Brief.", total_budget_usd=None,
                    testing_allowance_usd=None),
        scopes=[Scope(scope_id="scope_9001", case_id="case_9001", country="US", region=None, audience="a", platform="p",
                      channel="c", device=None, os=None, language=None, age_band=None, eligible=True,
                      max_spend_usd=None, is_peer=False)],
        ads=[Ad(ad_id="ad_9001", campaign_id="campaign_9001", ad_copy=None, cta=None, media=[], ad_source="campaign",
                brand="x", is_peer=False)],
        deliveries=[Delivery(delivery_id="delivery_9001", scope_id="scope_9001", ad_id="ad_9001",
                             delivery_date=date(2026, 6, 1), impressions=1000, clicks=50, interactions=60,
                             video_starts=None, spend_usd=Decimal(40), is_peer=False)],
        outcomes=[OutcomeRow(report_id="outcome-report_9001", delivery_id="delivery_9001", event="order", stage="outcome",
                             count=10, reported_on=date(2026, 6, 3), settles_on=None, measurement_definition=None,
                             snapshot="current")],
        secondaries=[SecondaryRow(report_id="secondary-report_9001", delivery_id="delivery_9001", metric="complaint_rate",
                                  numerator=None, denominator=100, window_days=7, reported_on=date(2026, 6, 4),
                                  settles_on=date(2026, 6, 9), snapshot="current")],
        limits=[], ab_rows=[], segments=[], digest="t")


def audit_case(known: int):
    sb = audit_sandbox(known)
    reg = Register(sb)
    [r] = reg.add([BoundedAudit(report_id="secondary-report_9001", delivery_id="delivery_9001", metric="complaint_rate",
                                denominator=100, adjudicated=98, known_events=known, unresolved=2,
                                spans=[Span(source="request.question",
                                            text=f"{known} known complaints among 98 adjudicated reviews of a fixed "
                                                 f"denominator of 100, with 2 unresolved")])])
    assert r.status == "binding", r.reason
    m = {("scope_9001", "ad_9001"): pooled(sb, ["delivery_9001"], "scope_9001", "ad_9001")}
    plan = PlanDraft(
        allocations=[AllocationItem(ad_variant_id="ad_9001", scope_id="scope_9001", allocation_usd=Decimal(100))],
        reported_cells=[ReportedCell(ad_variant_id="ad_9001", scope_id="scope_9001", role="funded")],
        creative_recommendations=[], comparisons=[], inventory_dispositions=[],
        evidence_refs=[EvidenceRef(source_id="outcome-report_9001", detail="orders"),
                       EvidenceRef(source_id="secondary-report_9001", detail="pending complaints")],
        rationale="Fund Austin under the worst-case audit.", coverage_map=coverage(sb))
    led = StubLedger(surfaced={"outcome-report_9001", "secondary-report_9001"})
    return sb, plan, reg, led, m


def test_bounded_audit_zero_slack_passes():
    sb, plan, reg, led, m = audit_case(0)
    v = verify(sb, plan, reg, led, m)
    assert v.accepted, v.violations


def test_bounded_audit_one_known_fails():
    sb, plan, reg, led, m = audit_case(1)
    v = verify(sb, plan, reg, led, m)
    assert codes(v) == {"S7_SECONDARY_NOT_PROVED"}
    assert "worst case 3/100" in v.violations[0].message


def test_bounded_audit_wrong_denominator_fails():
    sb, plan, reg, led, m = audit_case(0)
    rows = [r.model_copy(update={"denominator": 120}) for r in sb.secondaries]
    sb2 = sb.model_copy(update={"secondaries": rows})
    v = verify(sb2, plan, reg, led, m)
    assert codes(v) == {"S7_SECONDARY_NOT_PROVED"}


# ---------------------------------------------------------------- other checks

def test_zero_capacity_and_peer_ad():
    c = Case("case_01")
    lim = c.sb.limits[0].model_copy(update={"remaining_capacity": 0})
    c.sb = c.sb.model_copy(update={"limits": [lim]})
    assert codes(c.run()) == {"S6_ZERO_CAPACITY"}
    c = Case("case_01")
    peer = next(a.ad_id for a in c.sb.ads if a.is_peer)
    plan = c.plan.model_copy(update={"allocations": c.plan.allocations + [
        AllocationItem(ad_variant_id=peer, scope_id="scope_29", allocation_usd=Decimal(1))]})
    assert "S1_NOT_CLIENT_AD" in codes(c.run(plan))
    plan = c.plan.model_copy(update={"allocations": c.plan.allocations + [c.plan.allocations[0]]})
    assert "S1_DUPLICATE_CELL" in codes(c.run(plan))
    plan = c.plan.model_copy(update={"allocations": c.plan.allocations + [
        AllocationItem(ad_variant_id="ad_99999", scope_id="scope_29", allocation_usd=Decimal(1))]})
    assert "S1_UNKNOWN_ID" in codes(c.run(plan))


def test_obligation_family_of_checks():
    c = Case("case_01")
    c.sb = with_question(c.sb, "Fund at most one of the two placements. Each funded placement needs at least 20 "
                               "confirmed orders. Do not fund Boston text. Boston text needs net value above zero. "
                               "Keep Boston text at or above $60.")
    c.plan = c.plan.model_copy(update={"coverage_map": coverage(c.sb)})
    c.reg = Register(c.sb)
    b, s = CellRef(scope_id="scope_110", ad_id="ad_12"), CellRef(scope_id="scope_29", ad_id="ad_13")
    q = lambda t: [Span(source="request.question", text=t)]  # noqa: E731
    out = c.reg.add([
        AtMostK(members=[b, s], k=1, spans=q("Fund at most one of the two placements")),
        MinConfirmedOutcomes(cells=[b], n=20, spans=q("at least 20 confirmed orders")),
        CellExclusion(cells=[b], kind="other", spans=q("Do not fund Boston text")),
        LinearAllocationConstraint(terms=[LinearTerm(cell=b)], operator=">=", bound_usd=Decimal(60),
                                   spans=q("Keep Boston text at or above $60")),
    ])
    assert [r.status for r in out] == ["binding"] * 4, [r.reason for r in out]
    assert codes(c.run()) == {"OBL_AT_MOST_K", "OBL_MIN_OUTCOMES", "OBL_EXCLUDED", "OBL_LINEAR"}


def test_net_value_required():
    c = Case("case_12")
    c.plan = c.plan.model_copy(update={"rationale": "Book the Midwest first."})  # residue numbers removed
    cell = (c.plan.allocations[0].scope_id, c.plan.allocations[0].ad_variant_id)
    c.reg.add([PositiveNetValueRequired(cells=[CellRef(scope_id=cell[0], ad_id=cell[1])],
                                        spans=[Span(source="request.question", text=c.sb.request.sentences[0][:15])])])
    assert c.run().accepted
    m = c.m[cell]
    c.m[cell] = m.model_copy(update={"primary": m.primary.model_copy(update={"exact": (-1, 1), "display": -1.0})})
    assert codes(c.run()) == {"OBL_NET_VALUE"}


def test_deliverables_and_unrepresented():
    c = Case("case_01")
    q = [Span(source="request.question", text="propose a single opening-shot test with a timestamp")]
    out = c.reg.add([Deliverable(kind=k, description=k, spans=q, subject=s) for k, s in [
        ("proposed_test", None), ("timestamp_citation", None), ("completed_test_report", "ab-test_01"),
        ("creative_brief", None), ("test_cost_and_timing", None), ("other", None)]])
    v = c.run()
    missing = [x for x in v.violations if x.code == "DELIVERABLE_MISSING"]
    assert {x.evidence[0] for x in missing} == {out[4].obligation_id, out[5].obligation_id}
    c.judgments = [Judgment(kind="other", subject=out[5].obligation_id, verdict="satisfied"),
                   Judgment(kind="binding_unrepresented", subject="Q2", verdict="unknown")]
    cov = list(c.plan.coverage_map)
    cov[1] = CoverageItem(unit="Q2", maps_to=["J2", "deliverable:proposed_test", out[0].obligation_id])
    v = c.run(c.plan.model_copy(update={"coverage_map": cov}))
    assert codes(v) == {"DELIVERABLE_MISSING", "UNREPRESENTED_NOT_SATISFIED"}
    cov[1] = CoverageItem(unit="Q2", maps_to=["O99", "deliverable:nonsense"])
    v = c.run(c.plan.model_copy(update={"coverage_map": cov}))
    assert sum(x.code == "COVERAGE_INCOMPLETE" for x in v.violations) == 2


def test_comparison_checks():
    c = Case("case_01")
    comps = list(c.plan.comparisons)
    comps[0] = comps[0].model_copy(update={"arms": ["arm_01", "arm_09"]})
    assert codes(c.run(c.plan.model_copy(update={"comparisons": comps}))) == {"COMPARISON_ARMS_WRONG"}
    comps[0] = comps[0].model_copy(update={"arms": ["arm_01", "arm_02"], "comparison_id": "ab-test_77"})
    assert "COMPARISON_ID_UNKNOWN" in codes(c.run(c.plan.model_copy(update={"comparisons": comps})))
    comps = list(c.plan.comparisons)
    comps[1] = comps[1].model_copy(update={"comparison_id": "ab-test_01", "decision_rule": None})
    v = c.run(c.plan.model_copy(update={"comparisons": comps}))
    assert codes(v) == {"COMPARISON_STATUS_KEYS"} and len(v.violations) == 2


def test_reported_cells_and_citations():
    c = Case("case_01")
    cells = [r for r in c.plan.reported_cells if (r.scope_id, r.ad_variant_id) != ("scope_29", "ad_13")]
    cells.append(ReportedCell(ad_variant_id="ad_13", scope_id="scope_29", role="considered"))
    cells.append(ReportedCell(ad_variant_id="ad_404", scope_id="scope_29", role="reference"))
    assert codes(c.run(c.plan.model_copy(update={"reported_cells": cells}))) == {"FUNDED_CELL_NOT_REPORTED",
                                                                                  "REPORTED_CELL_UNKNOWN"}
    refs = c.plan.evidence_refs + [EvidenceRef(source_id="D7", detail="value")]
    assert codes(c.run(c.plan.model_copy(update={"evidence_refs": refs}))) == {"CITATION_UNKNOWN"}
    surf = all_source_ids(c.sb) - {"secondary-report_03"}
    assert codes(c.run(ledger=StubLedger(surfaced=surf, values=derived_values(c.sb, c.m)))) == {"CITATION_NOT_SURFACED"}


def test_unsupported_primary_notice():
    c = Case("case_01")
    cell = ("scope_29", "ad_13")
    m = c.m[cell]
    c.m[cell] = m.model_copy(update={"primary": m.primary.model_copy(update={"status": "pending", "exact": None,
                                                                             "display": None})})
    v = c.run()
    assert not v.accepted and v.violations == [] and [n.code for n in v.notices] == ["UNSUPPORTED_PRIMARY"]
    cells = [r.model_copy(update={"funding_basis": "Confirmed orders of the same ad in Boston."})
             if (r.scope_id, r.ad_variant_id) == cell else r for r in c.plan.reported_cells]
    plan = c.plan.model_copy(update={"reported_cells": cells, "notice_answers": [
        NoticeAnswer(code="UNSUPPORTED_PRIMARY", subject="scope_29|ad_13", answer="Fund on Boston evidence.")]})
    assert c.run(plan).accepted


def test_output_contract():
    c = Case("case_01")
    w = ROWS["case_01"]
    row = OutputRow(**{k: w[k] for k in OutputRow.model_fields})
    assert c.run(row=row).accepted
    bad = row.model_copy(update={"unallocated_budget_usd": "10", "comparisons_json": '[{"status":"proposed"}]'})
    v = c.run(row=bad)
    assert codes(v) == {"OUTPUT_CONTRACT"} and len(v.violations) >= 2
    assert codes(c.run(row=row.model_copy(update={"allocations_json": "{"}))) == {"OUTPUT_CONTRACT"}


def test_violation_shape():
    c = Case("case_01")
    v = c.run(set_amount(c.plan, "scope_29", "ad_13", 111))
    for x in v.violations:
        assert x.code in HARD_CODES and x.severity == "hard" and x.path and x.message
