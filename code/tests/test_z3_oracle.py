"""Phase 4.5 (z3): the solver against an independent Z3 encoding with exact rationals (TEST-ONLY oracle).

Evidence: analysis/autoresearch/phase45/z3/REPORT.md (784/784 replayed p4.1 solve calls agree)."""
from __future__ import annotations

import random
from decimal import Decimal
from fractions import Fraction

import pytest

z3 = pytest.importorskip("z3")

from orchestrate.contracts import obligations as ob
from orchestrate.solver import OBJECTIVES, solve

from . import z3_oracle
from .test_a_solver import SP, C, make_sb, reg

OPT = ("max_projected_outcomes", "max_net_value", "max_total_spend")


def _case(rng: random.Random, cents: bool):
    def money(lo, hi):
        v = Decimal(rng.randint(lo, hi))
        return v + Decimal(rng.randint(0, 99)) / 100 if cents else v

    n = rng.randint(2, 5)
    cells = [(f"s{i % 2}", f"a{i}", rng.choice([5, 10, 13]), rng.choice([0, 1, 3, 8]), 0, 10) for i in range(n)]
    refs = [C(s, a) for s, a, *_ in cells]
    budget = money(1, 30)
    sb = make_sb(cells, budget=budget, value=rng.choice([None, 4]), incentive=1,
                 scope_caps={"s0": money(1, 20)}, limits=[(cells[0][0], cells[0][1], money(1, 15), None)])
    obs = reg(ob.IndivisibleBlock(spans=SP, cell=refs[-1], price_usd=money(1, 20)),
              ob.GroupCap(spans=SP, members=refs[:2], cap_usd=money(0, 20)),
              ob.AtMostK(spans=SP, members=refs, k=rng.randint(1, 2)),
              ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=refs[0], coeff=Decimal("1.5")),
                                                             ob.LinearTerm(cell=refs[1], coeff=Decimal(-1))],
                                            operator="<=", bound_usd=money(0, 10)))
    return sb, obs, budget


@pytest.mark.parametrize("cents", [False, True])
def test_solver_agrees_with_z3_on_random_coupled_fixtures(cents):
    rng = random.Random(20261213 + cents)
    for _ in range(12):
        sb, obs, budget = _case(rng, cents)
        for objective in OBJECTIVES:
            res = solve(sb, {}, obs, objective, Decimal(budget))
            chk = z3_oracle.cross_check(sb, {}, obs, objective, Decimal(budget), res, cents=False)
            assert chk["feasibility_agree"], chk
            assert not chk["violations"], chk
            if objective in OPT:
                assert chk["objective_agree"], chk
            else:  # negative coefficient: the fill rule is a convention, not a lexicographic optimum (None)
                assert chk["objective_agree"] is not False, chk
            assert chk["unit"] == (100 if cents else 1)


@pytest.mark.parametrize("bodies,expected,kw", [
    ([ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0")), ob.LinearTerm(cell=C("s1", "a1"))],
                                    operator=">=", bound_usd=Decimal(20))],
     ["O1", "ad_limit:ad-limit_0", "ad_limit:ad-limit_1"], {"limits": [("s0", "a0", 6, None), ("s1", "a1", 7, None)]}),
    ([ob.GroupCap(spans=SP, members=[C("s0", "a0"), C("s1", "a1")], cap_usd=Decimal(40)),
      ob.AtMostK(spans=SP, members=[C("s0", "a0"), C("s1", "a1")], k=2),
      ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0"))], operator=">=", bound_usd=Decimal(9))],
     ["O3", "scope_cap:s0"], {"scope_caps": {"s0": 4}}),
])
def test_unsat_core_names_the_conflicting_clauses(bodies, expected, kw):
    sb = make_sb([("s0", "a0", 10, 5, 0, 10), ("s1", "a1", 10, 3, 0, 10)], budget=50, **kw)
    obs = reg(*bodies)
    res = solve(sb, {}, obs, "max_total_spend", Decimal(50))
    assert res["status"] == "infeasible"
    m = z3_oracle.build(sb, {}, obs, "max_total_spend", Decimal(50))
    assert z3_oracle.core(m) == ("unsat", expected)


def test_whole_dollar_convention_is_the_model_z3_checks():
    """All inputs are whole dollars, so the solver uses whole dollars; cents would reach 21/10 here."""
    sb = make_sb([("s0", "a0", 10, 5, 0, 10), ("s0", "a1", 10, 1, 0, 10)], budget=10)
    obs = reg(ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0"), coeff=Decimal(3)),
                                                             ob.LinearTerm(cell=C("s0", "a1"), coeff=Decimal(-1))],
                                            operator="<=", bound_usd=Decimal(1)))
    res = solve(sb, {}, obs, "max_projected_outcomes", Decimal(10))
    chk = z3_oracle.cross_check(sb, {}, obs, "max_projected_outcomes", Decimal(10), res)
    assert chk["unit"] == 1 and chk["objective_agree"]
    assert Fraction(chk["cents_objective"]) - Fraction(*res["objective_exact"]) == Fraction(3, 10)


@pytest.mark.xfail(strict=True, reason="known limitation: the fill rule checks `>=`/`=` clauses only after the fill "
                                       "(no p4.1 dev case registers one; see phase45/z3/REPORT.md)")
def test_priority_fill_with_a_lower_bound_clause_is_feasible():
    sb = make_sb([("s0", "a0", 10, 5, 0, 10), ("s0", "a1", 10, 3, 0, 10)], budget=5)
    obs = reg(ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a1"))], operator=">=",
                                            bound_usd=Decimal(5)))
    res = solve(sb, {}, obs, "priority_fill", Decimal(5), priority=["s0|a0", "s0|a1"])
    chk = z3_oracle.cross_check(sb, {}, obs, "priority_fill", Decimal(5), res, priority=["s0|a0", "s0|a1"])
    assert chk["z3_status"] == "sat"
    assert res["status"] != "infeasible"
