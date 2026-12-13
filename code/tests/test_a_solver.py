"""Track A: solver legality, objectives, brute-force equality, determinism and 37/37 worked allocations."""
from __future__ import annotations

import csv
import itertools
import json
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from orchestrate.contracts import obligations as ob
from orchestrate.contracts.sandbox import (
    Ad, Brief, Delivery, LimitRow, OutcomeRow, RequestRow, Sandbox, Scope, SecondaryRow,
)
from orchestrate.gateway import Dataset
from orchestrate.solver import analyse, legal_cell_bounds, max_total, solve

DS = Path(__file__).resolve().parents[2] / "dataset"
AS_OF = date(2026, 6, 10)
SP = [ob.Span(source="request.question", text="x")]


# --------------------------------------------------------------------------- synthetic fixtures

def make_sb(cells, budget=12, objective="max_confirmed_outcomes", value=None, incentive=None, limit_pct=10,
            op="<=", scope_caps=None, eligible=None, limits=()):
    """cells: list of (scope, ad, spend, outcomes|None, sec_num|None, sec_den)."""
    scope_caps = scope_caps or {}
    eligible = eligible or {}
    rq = RequestRow(case_id="case_x", campaign_id="campaign_x", question="Q.", as_of=AS_OF, decision_deadline=None,
                    budget_usd=Decimal(budget), objective=objective, success_event="ev",
                    outcome_value_usd=None if value is None else Decimal(value),
                    incentive_cost_usd=None if incentive is None else Decimal(incentive),
                    secondary_metric="sec", secondary_operator=op, secondary_limit_pct=Decimal(limit_pct),
                    sentences=["Q."])
    scopes = sorted({c[0] for c in cells})
    ads = sorted({c[1] for c in cells})
    dels, outs, secs = [], [], []
    for i, (s, a, spend, n, num, den) in enumerate(cells):
        did = f"delivery_{i}"
        dels.append(Delivery(delivery_id=did, scope_id=s, ad_id=a, delivery_date=date(2026, 6, 1), impressions=1000,
                             clicks=10, interactions=12, video_starts=None, spend_usd=Decimal(spend), is_peer=False))
        outs.append(OutcomeRow(report_id=f"outcome-report_{i}", delivery_id=did, event="ev", stage="outcome", count=n,
                               reported_on=date(2026, 6, 5), settles_on=None if n is not None else date(2026, 6, 20),
                               measurement_definition=None, snapshot="current"))
        secs.append(SecondaryRow(report_id=f"secondary-report_{i}", delivery_id=did, metric="sec", numerator=num,
                                 denominator=den, window_days=7, reported_on=date(2026, 6, 5),
                                 settles_on=None if num is not None else date(2026, 6, 20), snapshot="current"))
    lims = [LimitRow(limit_id=f"ad-limit_{i}", scope_id=s, ad_id=a, max_spend_usd=None if mx is None else Decimal(mx),
                     remaining_capacity=rc, effective_on=date(2026, 6, 1), reported_on=date(2026, 6, 1), reason="r",
                     limit_class="in_force") for i, (s, a, mx, rc) in enumerate(limits)]
    return Sandbox(
        request=rq, brief=Brief(campaign_id="campaign_x", brand="B", path="", text="", total_budget_usd=None,
                                testing_allowance_usd=None),
        scopes=[Scope(scope_id=s, case_id="case_x", country="US", region=None, audience="a", platform="p", channel="c",
                      device=None, os=None, language=None, age_band=None, eligible=eligible.get(s, True),
                      max_spend_usd=None if scope_caps.get(s) is None else Decimal(scope_caps[s]), is_peer=False)
                for s in scopes],
        ads=[Ad(ad_id=a, campaign_id="campaign_x", ad_copy="c", cta=None, media=[], ad_source="campaign", brand="B",
                is_peer=False) for a in ads],
        deliveries=dels, outcomes=outs, secondaries=secs, limits=lims, ab_rows=[], segments=[], digest="x")


def C(s, a):
    return ob.CellRef(scope_id=s, ad_id=a)


def reg(*bodies, status="binding"):
    return [ob.RegisteredObligation(obligation_id=f"O{i + 1}", status=status, body=b) for i, b in enumerate(bodies)]


def _ok_vector(sb, obs, x: dict, budget) -> bool:
    """Independent feasibility check of an integer allocation vector (brute force side)."""
    if sum(x.values()) > budget:
        return False
    scopes = {s.scope_id: s for s in sb.scopes}
    for s, sc in scopes.items():
        if sc.max_spend_usd is not None and sum(v for c, v in x.items() if c.scope_id == s) > sc.max_spend_usd:
            return False
    for c, v in x.items():
        lim = sb.in_force_limit(c.scope_id, c.ad_id)
        if lim is not None and lim.max_spend_usd is not None and v > lim.max_spend_usd:
            return False
    latest = {}
    for o in obs:  # dated family: the latest effective version binds
        b = o.body
        if isinstance(b, ob.GroupCap):
            f = b.family or o.obligation_id
            if f not in latest or (b.effective_on or date.min) > (latest[f].effective_on or date.min):
                latest[f] = b
    for o in obs:
        b = o.body
        if isinstance(b, ob.GroupCap) and b is latest[b.family or o.obligation_id] and \
                sum(x.get(c, 0) for c in b.members) > b.cap_usd:
            return False
        if isinstance(b, ob.IndivisibleBlock) and x.get(b.cell, 0) not in (0, b.price_usd):
            return False
        if isinstance(b, ob.AtMostK) and sum(1 for c in b.members if x.get(c, 0) > 0) > b.k:
            return False
        if isinstance(b, ob.LinearAllocationConstraint):
            lhs = sum(t.coeff * x.get(t.cell, 0) for t in b.terms)
            if (b.operator == "<=" and lhs > b.bound_usd) or (b.operator == ">=" and lhs < b.bound_usd) or (
                    b.operator == "=" and lhs != b.bound_usd):
                return False
    return True


def _value(sb, obs, x, objective):
    """Independent exact objective (brute force side)."""
    blocks = {o.body.cell: o.body.price_usd for o in obs if isinstance(o.body, ob.IndivisibleBlock)}
    total = Fraction(0)
    for c, v in x.items():
        if not v:
            continue
        d = sb.deliveries_of(c.scope_id, c.ad_id)[0]
        n = sb.current_outcome(d.delivery_id, "ev").count
        spend = Fraction(d.spend_usd)
        if objective == "max_total_spend":
            total += v
        elif objective == "max_projected_outcomes":
            total += (Fraction(blocks[c]) / spend * n).__floor__() if c in blocks else Fraction(v) * n / spend
        else:
            val = Fraction(sb.request.outcome_value_usd) - Fraction(sb.request.incentive_cost_usd or 0)
            total += ((Fraction(blocks[c]) / spend * n).__floor__() * val - Fraction(blocks[c])) if c in blocks else \
                Fraction(v) * (n * val / spend - 1)
    return total


def brute(sb, obs, objective, budget):
    legal = sorted(legal_cell_bounds(sb, {}, obs), key=lambda c: (c.scope_id, c.ad_id))
    best = None
    for vec in itertools.product(range(budget + 1), repeat=len(legal)):
        x = dict(zip(legal, vec))
        if _ok_vector(sb, obs, x, budget):
            v = _value(sb, obs, x, objective)
            if objective == "max_net_value" and any(
                    xv and _value(sb, obs, {c: xv}, objective) <= 0 for c, xv in x.items()):
                continue  # positive-only funding
            if best is None or v > best:
                best = v
    return best


FIX_CELLS = [("s1", "a1", 10, 5, 1, 20), ("s1", "a2", 10, 3, 0, 20), ("s2", "a1", 20, 12, 1, 20),
             ("s2", "a3", 10, 4, 1, 20)]


def fixture_obligations():
    return reg(
        ob.GroupCap(spans=SP, members=[C("s1", "a1"), C("s2", "a1")], cap_usd=Decimal(7), family="g", effective_on=date(2026, 6, 1)),
        ob.GroupCap(spans=SP, members=[C("s1", "a1"), C("s2", "a1")], cap_usd=Decimal(3), family="g", effective_on=date(2026, 5, 1)),
        ob.IndivisibleBlock(spans=SP, cell=C("s2", "a3"), price_usd=Decimal(5)),
        ob.AtMostK(spans=SP, members=[C("s1", "a2"), C("s2", "a3")], k=1),
    )


@pytest.mark.parametrize("objective", ["max_projected_outcomes", "max_total_spend", "max_net_value"])
def test_solve_equals_brute_force(objective):
    sb = make_sb(FIX_CELLS, budget=12, value=3, incentive=1, scope_caps={"s1": 8})
    obs = fixture_obligations()
    res = solve(sb, {}, obs, objective, Decimal(12))
    assert res["method"] == "cp_sat" and res["proved_optimal"]
    x = {C(a["scope_id"], a["ad_id"]): int(a["allocation_usd"]) for a in res["allocations"]}
    assert _ok_vector(sb, obs, x, 12)
    assert Fraction(*res["objective_exact"]) == brute(sb, obs, objective, 12) == _value(sb, obs, x, objective)


@settings(max_examples=25, derandomize=True, database=None, deadline=None)
@given(st.data())
def test_solve_equals_brute_force_random(data):
    n = data.draw(st.integers(2, 3))
    cells = [(f"s{i % 2}", f"a{i}", data.draw(st.integers(5, 30)), data.draw(st.integers(0, 15)), 0, 10) for i in range(n)]
    budget = data.draw(st.integers(1, 9))
    cap = data.draw(st.integers(0, 9))
    price = data.draw(st.integers(1, 9))
    obs = reg(ob.GroupCap(spans=SP, members=[C(cells[0][0], cells[0][1]), C(cells[1][0], cells[1][1])], cap_usd=Decimal(cap)),
              ob.IndivisibleBlock(spans=SP, cell=C(cells[-1][0], cells[-1][1]), price_usd=Decimal(price)),
              ob.AtMostK(spans=SP, members=[C(c[0], c[1]) for c in cells], k=data.draw(st.integers(1, 2))),
              ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C(cells[0][0], cells[0][1]), coeff=Decimal(1)),
                                                             ob.LinearTerm(cell=C(cells[1][0], cells[1][1]), coeff=Decimal(-2))],
                                            operator="<=", bound_usd=Decimal(data.draw(st.integers(0, 6)))))
    sb = make_sb(cells, budget=budget, value=4, incentive=1, scope_caps={"s0": data.draw(st.integers(1, 9))})
    for objective in ("max_projected_outcomes", "max_total_spend", "max_net_value"):
        res = solve(sb, {}, obs, objective, Decimal(budget))
        x = {C(a["scope_id"], a["ad_id"]): int(a["allocation_usd"]) for a in res["allocations"]}
        assert _ok_vector(sb, obs, x, budget)
        assert Fraction(*res["objective_exact"]) == (brute(sb, obs, objective, budget) or 0)


def test_greedy_exact_path_equals_brute_force():
    sb = make_sb(FIX_CELLS, budget=12, value=3, scope_caps={"s1": 8}, limits=[("s2", "a1", 6, None)])
    for objective in ("max_projected_outcomes", "max_total_spend", "max_net_value"):
        res = solve(sb, {}, [], objective, Decimal(12))
        assert res["method"] == "greedy_exact" and res["proved_optimal"]
        assert Fraction(*res["objective_exact"]) == brute(sb, [], objective, 12)


def test_repeated_runs_identical():
    sb = make_sb(FIX_CELLS, budget=12, value=3, incentive=1, scope_caps={"s1": 8})
    obs = fixture_obligations()
    runs = [solve(sb, {}, obs, "max_projected_outcomes", Decimal(12)) for _ in range(5)]
    assert all(r == runs[0] for r in runs)


def test_priority_fill_block_all_or_nothing_and_group_cap():
    sb = make_sb(FIX_CELLS, budget=12, scope_caps={"s1": 8})
    obs = fixture_obligations()
    order = [C("s2", "a3"), C("s2", "a1"), C("s1", "a1"), C("s1", "a2")]
    r = solve(sb, {}, obs, "priority_fill", Decimal(12), priority=order)
    got = {(a["scope_id"], a["ad_id"]): a["allocation_usd"] for a in r["allocations"]}
    # block 5 first; group cap (latest family version = 7) on a1 cells: s2/a1 takes 7; s1/a1 has 0 group headroom;
    # s1/a2 is in the at-most-one set with the funded block.
    assert got == {("s2", "a3"): 5, ("s2", "a1"): 7}
    assert "group_cap:O1" in r["binding"] and "block:O3" in r["binding"] and "at_most_k:O4" in r["binding"]
    assert "budget" in r["binding"] and r["headroom"]["s1|a2"] == 0
    r = solve(sb, {}, obs, "priority_fill", Decimal(4), priority=order)
    assert {(a["scope_id"], a["ad_id"]) for a in r["allocations"]} == {("s2", "a1")}  # block 5 > budget 4


def test_legality_reasons():
    cells = [("s1", "a1", 10, 5, 1, 20), ("s2", "a1", 10, 5, 1, 20), ("s3", "a1", 10, 5, 1, 20),
             ("s4", "a1", 10, 5, 1, 20), ("s4", "a2", 10, 5, 1, 20), ("s5", "a1", 10, 5, 3, 20),
             ("s5", "a2", 10, 5, None, 20), ("s6", "a1", 10, 5, 2, 20), ("s6", "a2", 10, 1, 1, 20),
             ("s6", "a3", 10, None, 1, 20)]
    sb = make_sb(cells, budget=100, eligible={"s2": False}, scope_caps={"s3": 0},
                 limits=[("s4", "a1", 0, None), ("s4", "a2", 50, 0)])
    obs = reg(ob.CellExclusion(spans=SP, cells=[C("s6", "a1")], kind="stock"),
              ob.MinConfirmedOutcomes(spans=SP, cells="all", n=2))
    an = analyse(sb, {}, obs)
    assert an.excluded == {
        "s2|a1": "scope_ineligible", "s3|a1": "scope_cap_zero", "s4|a1": "ad_limit_zero:ad-limit_0",
        "s4|a2": "remaining_capacity_zero:ad-limit_1", "s5|a1": "secondary_fails_limit",
        "s5|a2": "secondary_pending", "s6|a1": "cell_exclusion:O1", "s6|a2": "min_confirmed_outcomes:O2",
        "s6|a3": "min_confirmed_outcomes:O2"}
    assert set(an.legal) == {C("s1", "a1")}
    # obligations that are not binding do nothing
    assert set(analyse(sb, {}, reg(ob.CellExclusion(spans=SP, cells=[C("s1", "a1")], kind="stock"),
                                   status="context")).legal) >= {C("s1", "a1")}


def test_placement_requirement_needs_compliant_judgment():
    sb = make_sb([("s1", "a1", 10, 5, 1, 20)], budget=10)
    obs = reg(ob.PlacementRequirement(spans=SP, cells=[C("s1", "a1")], requirement="show the logo"))
    assert not legal_cell_bounds(sb, {}, obs)
    j = [ob.Judgment(kind="creative_compliance", subject="s1|a1", verdict="compliant")]
    assert C("s1", "a1") in legal_cell_bounds(sb, {}, obs, j)
    j.append(ob.Judgment(kind="creative_compliance", subject="s1|a1", verdict="inconclusive"))
    assert not legal_cell_bounds(sb, {}, obs, j)  # the latest verdict wins


def test_placement_judgment_not_replaced_by_other_kind():
    # Red team P5-01: a later judgment of another kind on the same cell must not erase the
    # creative_compliance verdict (verify reads creative_compliance only; the solver must agree).
    sb = make_sb([("s1", "a1", 10, 5, 1, 20)], budget=10)
    obs = reg(ob.PlacementRequirement(spans=SP, cells=[C("s1", "a1")], requirement="show the logo"))
    j = [ob.Judgment(kind="creative_compliance", subject="s1|a1", verdict="compliant"),
         ob.Judgment(kind="definition_compatibility", subject="s1|a1", verdict="compatible")]
    assert C("s1", "a1") in legal_cell_bounds(sb, {}, obs, j)
    j2 = [ob.Judgment(kind="other", subject="s1|a1", verdict="compliant")]
    assert not legal_cell_bounds(sb, {}, obs, j2)  # only a creative_compliance judgment proves placement


def test_bounded_audit_proves_pending_secondary():
    cells = [("s1", "a1", 10, 5, None, 100)]
    sb = make_sb(cells, budget=10, limit_pct=2)
    audit = dict(spans=SP, report_id="secondary-report_0", delivery_id="delivery_0", metric="sec", denominator=100,
                 unresolved=2, adjudicated=98)
    assert C("s1", "a1") in legal_cell_bounds(sb, {}, reg(ob.BoundedAudit(known_events=0, **audit)))
    an = analyse(sb, {}, reg(ob.BoundedAudit(known_events=1, **audit)))
    assert an.excluded["s1|a1"] == "bounded_audit_worst_case_fails"
    an = analyse(sb, {}, reg(ob.BoundedAudit(known_events=0, **{**audit, "report_id": "secondary-report_9"})))
    assert an.excluded["s1|a1"].startswith("bounded_audit_invalid")
    an = analyse(sb, {}, reg(ob.BoundedAudit(known_events=0, **{**audit, "adjudicated": 97})))
    assert an.excluded["s1|a1"].startswith("bounded_audit_invalid")


def test_positive_net_value_and_max_net_value():
    cells = [("s1", "a1", 10, 5, 1, 20), ("s1", "a2", 10, 2, 1, 20)]
    sb = make_sb(cells, budget=20, objective="net_value", value=3, incentive=1)
    obs = reg(ob.PositiveNetValueRequired(spans=SP))
    # a1: 5*(3-1)-10 = 0 -> not positive; a2: 2*2-10 < 0
    assert not legal_cell_bounds(sb, {}, obs)
    sb = make_sb(cells, budget=20, objective="net_value", value=4, incentive=1)
    assert set(legal_cell_bounds(sb, {}, obs)) == {C("s1", "a1")}
    r = solve(sb, {}, [], "max_net_value", Decimal(20))
    assert [(a["ad_id"], a["allocation_usd"]) for a in r["allocations"]] == [("a1", 20)]
    assert r["excluded"]["s1|a2"] == "no_objective_support"
    # unit value from a UnitEconomics clause when the request field is empty
    sb = make_sb(cells, budget=20, objective="net_value")
    obs = reg(ob.UnitEconomics(spans=SP, value_per_outcome_usd=Decimal(4), incentive_per_outcome_usd=Decimal(1)))
    assert solve(sb, {}, obs, "max_net_value", Decimal(20))["total_usd"] == 20


def test_linear_constraint_and_max_total():
    cells = [("s1", "a1", 10, 5, 1, 20), ("s2", "a2", 10, 5, 1, 20)]
    sb = make_sb(cells, budget=100, scope_caps={"s1": 30, "s2": 40})
    lin = reg(ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s1", "a1")),
                                                             ob.LinearTerm(cell=C("s2", "a2"))],
                                            operator="<=", bound_usd=Decimal(50)))
    assert max_total(sb, {}, [], [C("s1", "a1"), C("s2", "a2")], Decimal(100)) == 70
    assert max_total(sb, {}, lin, [C("s1", "a1"), C("s2", "a2")], Decimal(100)) == 50
    assert max_total(sb, {}, [], [C("s1", "a1")], Decimal(100)) == 30
    infeasible = reg(ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s1", "a1"))],
                                                   operator=">=", bound_usd=Decimal(31)))
    r = solve(sb, {}, infeasible, "max_total_spend", Decimal(100))
    assert r["status"] == "infeasible" and r["allocations"] == []


def test_cents_unit_when_cap_has_cents():
    sb = make_sb([("s1", "a1", 10, 5, 1, 20)], budget=100, scope_caps={"s1": Decimal("30.50")})
    assert solve(sb, {}, [], "max_total_spend", Decimal(100))["total_usd"] == Decimal("30.50")


@pytest.mark.parametrize("objective", ["max_total_spend", "max_projected_outcomes"])
def test_block_keeps_its_weight_in_cents_units(objective):
    """Phase 4.5 z3 finding: in cents units CP-SAT weighed a block 100 times too low against divisible cells."""
    sb = make_sb([("s0", "a0", 10, 1, 0, 10), ("s1", "a1", 10, 10, 0, 10)], budget=Decimal("13.50"),
                 scope_caps={"s0": Decimal("2.00")})
    obs = reg(ob.IndivisibleBlock(spans=SP, cell=C("s1", "a1"), price_usd=Decimal("13.20")),
              ob.AtMostK(spans=SP, members=[C("s0", "a0"), C("s1", "a1")], k=1))
    res = solve(sb, {}, obs, objective, Decimal("13.50"))
    assert res["method"] == "cp_sat" and res["proved_optimal"]
    assert [(a["ad_id"], a["allocation_usd"]) for a in res["allocations"]] == [("a1", Decimal("13.20"))]


# --------------------------------------------------------------------------- worked plans

def test_priority_fill_reproduces_37_worked_allocations():
    ds = Dataset(DS)
    reqs = {r.case_id: r for r in ds.requests(DS / "sample_marketing_requests.csv")}
    with open(DS / "sample_output.csv", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    ok, bad = 0, []
    for row in rows:
        rq = reqs[row["case_id"]]
        r = solve(ds.sandbox(rq), {}, [], "priority_fill", rq.budget_usd)
        got = sorted((a["scope_id"], a["ad_id"], Decimal(a["allocation_usd"])) for a in r["allocations"])
        exp = sorted((a["scope"]["scope_id"], a["ad_variant_id"], Decimal(str(a["allocation_usd"])))
                     for a in json.loads(row["allocations_json"]))
        assert Decimal(row["unallocated_budget_usd"]) == rq.budget_usd - r["total_usd"] or got != exp
        if got == exp:
            ok += 1
        else:
            bad.append((row["case_id"], exp, got))
    assert ok == 37, bad
