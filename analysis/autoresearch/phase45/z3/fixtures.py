"""Randomised and adversarial fixtures: CP-SAT / greedy (`solver.solve`) vs the Z3 oracle, plus unsat-core
quality on contradictions with a known minimal conflict set. Offline, no LLM.

Usage: code/.venv/Scripts/python.exe fixtures.py OUT_JSON [N_RANDOM]"""
from __future__ import annotations

import collections
import json
import random
import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "code"))

from orchestrate.contracts import obligations as ob  # noqa: E402
from orchestrate.solver import OBJECTIVES, solve  # noqa: E402
from tests import z3_oracle  # noqa: E402
from tests.test_a_solver import SP, C, make_sb, reg  # noqa: E402

from ortools.sat.python import cp_model  # noqa: E402,F401  (warm import: keep it out of the timings)

OUT = Path(sys.argv[1])
N = int(sys.argv[2]) if len(sys.argv) > 2 else 400
rng = random.Random(20261213)


def money(lo, hi, cents):
    v = Decimal(rng.randint(lo, hi))
    return v + Decimal(rng.randint(0, 99)) / 100 if cents else v


def random_case(family: str):
    n = rng.randint(2, 6)
    cents = family == "cents"
    tight = family == "tight"
    cells = []
    for i in range(n):
        spend = rng.choice([5, 7, 10, 13, 20, 30])
        outcomes = rng.choice([0, 1, 2, 3, 5, 8]) if family != "ties" else 4
        cells.append((f"s{i % 3}", f"a{i}", spend if family != "ties" else 10, outcomes, 0, 10))
    budget = money(1, 4 if tight else 40, cents)
    caps = {f"s{j}": money(0 if tight else 1, 25, cents) for j in range(3) if rng.random() < 0.6}
    limits = [(s, a, money(1, 20, cents), None) for s, a, *_ in cells if rng.random() < 0.4]
    sb = make_sb(cells, budget=budget, value=rng.choice([None, 3, 6]), incentive=rng.choice([None, 1]),
                 scope_caps=caps, limits=limits)
    refs = [C(s, a) for s, a, *_ in cells]
    bodies = []
    if rng.random() < 0.6 or family == "blocks":
        for c in rng.sample(refs, rng.randint(1, max(1, n // 2))):
            bodies.append(ob.IndivisibleBlock(spans=SP, cell=c, price_usd=money(1, 30, cents)))
    if rng.random() < 0.5 or family == "blocks":
        bodies.append(ob.GroupCap(spans=SP, members=rng.sample(refs, rng.randint(2, n)), cap_usd=money(0, 30, cents)))
    if rng.random() < 0.5 or family == "atmostk":
        bodies.append(ob.AtMostK(spans=SP, members=rng.sample(refs, rng.randint(2, n)), k=rng.randint(1, 3)))
    if rng.random() < 0.5 or family == "linear":
        terms = [ob.LinearTerm(cell=c, coeff=Decimal(rng.choice(["1", "-1", "2", "-0.5", "0.3", "1.5"])))
                 for c in rng.sample(refs, rng.randint(1, min(3, n)))]
        op = rng.choice(["<=", "<=", ">=", "="]) if family == "linear" else "<="
        bodies.append(ob.LinearAllocationConstraint(spans=SP, terms=terms, operator=op, bound_usd=money(0, 15, cents)))
    if family == "empty":
        bodies.append(ob.CellExclusion(spans=SP, cells=refs, kind="other"))
    return sb, reg(*bodies), budget


def check(sb, obs, budget, objective, tag, stats, bad):
    prio = []
    if objective == "priority_fill":
        prio = [f"{s.scope_id}|{a.ad_id}" for s in sb.scopes for a in sb.ads if (s.scope_id, a.ad_id) in set(sb.cells())]
        rng.shuffle(prio)
    t = time.perf_counter()
    res = solve(sb, {}, obs, objective, Decimal(budget), priority=prio)
    t_s = time.perf_counter() - t
    t = time.perf_counter()
    chk = z3_oracle.cross_check(sb, {}, obs, objective, Decimal(budget), res, priority=prio)
    t_z = time.perf_counter() - t
    stats["calls"] += 1
    stats[f"method_{res['method']}"] += 1
    stats["solver_s"] += t_s
    stats["z3_s"] += t_z
    both_inf = res["status"] == "infeasible" and chk["z3_status"] == "unsat"
    ok = chk["feasibility_agree"] and (both_inf or (chk.get("objective_agree") is not False and not chk["violations"]))
    if chk.get("objective_agree") is None and chk.get("downward_closed") is False:
        stats["fill_not_downward_closed"] += 1
        if chk.get("vector_equal") is False:
            stats["fill_differs_from_lex_max"] += 1
    stats["agree" if ok else "DISAGREE"] += 1
    if both_inf:
        stats["both_infeasible"] += 1
    if res["method"] == "cp_sat" and res["status"] != "infeasible" and not res["proved_optimal"]:
        stats["cp_sat_unproved"] += 1
    if t_s > 5:
        stats["solver_slow_gt5s"] += 1
        bad.append({"tag": tag, "objective": objective, "slow_solver_s": round(t_s, 2), "status": res["status"],
                    "proved": res["proved_optimal"], "objective_agree": chk.get("objective_agree")})
    if chk["z3_status"] == "unsat":
        stats["z3_unsat"] += 1
    if res["status"] == "infeasible":
        stats["solver_infeasible"] += 1
    if chk.get("cents_gain") not in (None, "0"):
        stats["cents_gain_positive"] += 1
    if not ok:
        bad.append({"tag": tag, "objective": objective, "method": res["method"], "solver_status": res["status"],
                    "allocations": {f"{a['scope_id']}|{a['ad_id']}": str(a["allocation_usd"]) for a in res["allocations"]},
                    **{k: v for k, v in chk.items() if k not in ("cons",)}})
    return chk


def main():
    out = {"random": {}, "adversarial": [], "contradictions": []}
    bad = []
    for family in ("mixed", "tight", "cents", "blocks", "atmostk", "linear", "ties", "empty"):
        stats = collections.Counter()
        for i in range(N // 8):
            sb, obs, budget = random_case(family)
            for objective in OBJECTIVES:
                check(sb, obs, budget, objective, f"{family}#{i}", stats, bad)
        stats["solver_s"] = round(stats["solver_s"], 2)
        stats["z3_s"] = round(stats["z3_s"], 2)
        out["random"][family] = dict(stats)
        print(family, dict(stats))

    # adversarial: greedy fill with a lower-bound clause (not downward closed)
    cells = [("s0", "a0", 10, 5, 0, 10), ("s0", "a1", 10, 3, 0, 10)]
    sb = make_sb(cells, budget=5)
    obs = reg(ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a1"))], operator=">=",
                                            bound_usd=Decimal(5)))
    for objective in OBJECTIVES:
        res = solve(sb, {}, obs, objective, Decimal(5), priority=["s0|a0", "s0|a1"])
        chk = z3_oracle.cross_check(sb, {}, obs, objective, Decimal(5), res, priority=["s0|a0", "s0|a1"])
        out["adversarial"].append({"name": "fill_vs_lower_bound", "objective": objective, "solver_status": res["status"],
                                   "allocations": {f"{a['scope_id']}|{a['ad_id']}": str(a["allocation_usd"]) for a in res["allocations"]},
                                   **{k: chk[k] for k in ("z3_status", "feasibility_agree", "violations") if k in chk},
                                   "objective_agree": chk.get("objective_agree")})
    # adversarial: whole-dollar convention vs cents with a fractional linear coefficient
    sb = make_sb([("s0", "a0", 10, 5, 0, 10), ("s0", "a1", 10, 1, 0, 10)], budget=10)
    obs = reg(ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0"), coeff=Decimal(3)),
                                                             ob.LinearTerm(cell=C("s0", "a1"), coeff=Decimal(-1))],
                                            operator="<=", bound_usd=Decimal(1)))
    res = solve(sb, {}, obs, "max_projected_outcomes", Decimal(10))
    chk = z3_oracle.cross_check(sb, {}, obs, "max_projected_outcomes", Decimal(10), res)
    out["adversarial"].append({"name": "dollars_vs_cents_linear", "unit": chk["unit"], "solver": str(res["objective_exact"]),
                               "z3_objective": chk.get("z3_objective"), "cents_objective": chk.get("cents_objective"),
                               "cents_gain": chk.get("cents_gain"), "objective_agree": chk.get("objective_agree")})

    # contradictions with a known minimal conflict set: does the solver output name it? does the Z3 core?
    def contra(name, cells, budget, bodies, expected, objective="max_total_spend", **kw):
        sb = make_sb(cells, budget=budget, **kw)
        obs = reg(*bodies)
        res = solve(sb, {}, obs, objective, Decimal(budget))
        m = z3_oracle.build(sb, {}, obs, objective, Decimal(budget))
        t = time.perf_counter()
        st, core = z3_oracle.core(m)
        dt = time.perf_counter() - t
        named = set(res.get("binding", [])) | {v.split(":", 1)[-1] for v in res.get("excluded", {}).values()}
        out["contradictions"].append({
            "name": name, "expected": sorted(expected), "solver_status": res["status"],
            "solver_names": sorted(res.get("binding", [])), "solver_excluded": res.get("excluded", {}),
            "solver_names_expected": sorted(e for e in expected if any(e in n for n in named)),
            "z3_status": st, "z3_core": core, "core_equals_expected": set(core) == set(expected), "core_s": round(dt, 4)})

    two = [("s0", "a0", 10, 5, 0, 10), ("s1", "a1", 10, 3, 0, 10)]
    contra("linear_ge_over_ad_limits", two, 50,
           [ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0")), ob.LinearTerm(cell=C("s1", "a1"))],
                                          operator=">=", bound_usd=Decimal(20))],
           {"O1", "ad_limit:ad-limit_0", "ad_limit:ad-limit_1"}, limits=[("s0", "a0", 6, None), ("s1", "a1", 7, None)])
    contra("linear_ge_over_budget", two, 9,
           [ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0")), ob.LinearTerm(cell=C("s1", "a1"))],
                                          operator=">=", bound_usd=Decimal(10))], {"O1", "budget"})
    contra("linear_eq_vs_block", two, 50,
           [ob.IndivisibleBlock(spans=SP, cell=C("s0", "a0"), price_usd=Decimal(8)),
            ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0"))], operator="=", bound_usd=Decimal(5))],
           {"O1", "O2"})
    contra("linear_ge_vs_group_cap", two, 50,
           [ob.GroupCap(spans=SP, members=[C("s0", "a0"), C("s1", "a1")], cap_usd=Decimal(12)),
            ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0")), ob.LinearTerm(cell=C("s1", "a1"))],
                                          operator=">=", bound_usd=Decimal(15))], {"O1", "O2"})
    contra("two_lower_bounds_vs_at_most_1", two, 50,
           [ob.AtMostK(spans=SP, members=[C("s0", "a0"), C("s1", "a1")], k=1),
            ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0"))], operator=">=", bound_usd=Decimal(1)),
            ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s1", "a1"))], operator=">=", bound_usd=Decimal(1))],
           {"O1", "O2", "O3"})
    contra("lower_bound_vs_scope_cap_with_irrelevant_clauses", two, 50,
           [ob.GroupCap(spans=SP, members=[C("s0", "a0"), C("s1", "a1")], cap_usd=Decimal(40)),
            ob.AtMostK(spans=SP, members=[C("s0", "a0"), C("s1", "a1")], k=2),
            ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0"))], operator=">=", bound_usd=Decimal(9))],
           {"O3", "scope_cap:s0"}, scope_caps={"s0": 4})
    contra("lower_bound_on_excluded_cell", two, 50,
           [ob.CellExclusion(spans=SP, cells=[C("s0", "a0")], kind="other"),
            ob.LinearAllocationConstraint(spans=SP, terms=[ob.LinearTerm(cell=C("s0", "a0"))], operator=">=", bound_usd=Decimal(1))],
           {"O2"})
    for c in out["contradictions"]:
        print(c["name"], c["solver_status"], "solver names expected:", c["solver_names_expected"], "core:", c["z3_core"], c["core_equals_expected"])
    for a in out["adversarial"]:
        print(a)
    out["disagreements"] = bad[:50]
    out["n_disagreements"] = len(bad)
    OUT.write_text(json.dumps(out, indent=1, default=str))
    for b in bad[:12]:
        print("DISAGREE", b)


main()
