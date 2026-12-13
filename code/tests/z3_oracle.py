"""Independent Z3 oracle for the allocation solver (TEST-ONLY; z3-solver is a dev dependency).

Shared with the solver on purpose: the per-cell legality filter (`solver.analyse(...).legal`) and the
objective coefficient per cell (`solver._coefficient`). Re-derived here from the raw sandbox and the
binding obligations: budget, scope caps, in-force ad limits, group caps (latest effective version per
family), indivisible blocks, at-most-k and linear clauses. Every money value is an exact rational;
allocations are integer multiples of 1/unit dollars (unit 1 = whole dollars, 100 = cents).

`build` returns the constraint list once; `z3_solve` turns it into Z3 terms (tracked by name, so an
infeasible set yields an unsat core of obligation ids) and `violations` checks any vector against it
with Fractions.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction

import z3
from orchestrate import solver as S
from orchestrate.contracts.obligations import (
    AtMostK,
    GroupCap,
    IndivisibleBlock,
    LinearAllocationConstraint,
    RegisteredObligation,
)

FILL = ("priority_fill", "min_blended_cost")


def _k(c) -> str:
    return f"{c.scope_id}|{c.ad_id}"


@dataclass
class Model:
    unit: int
    cells: list  # CellRef, sorted; every other cell is 0
    free: list  # cells the objective may fund (support / priority order)
    cons: list = field(default_factory=list)  # (name, kind, data)
    coef: dict = field(default_factory=dict)  # optimising objectives: per dollar, or per block
    order: list = field(default_factory=list)  # fill objectives: lexicographic order
    blocks: dict = field(default_factory=dict)


def build(sb, metrics, obligations: list[RegisteredObligation], objective: str, budget, priority=(),
          candidates=None, judgments=(), unit: int | None = None) -> Model:
    an = S.analyse(sb, metrics, obligations, judgments, candidates)
    rq = sb.request
    obs = [o for o in obligations if o.status == "binding"]
    cells = sorted(an.legal, key=lambda c: (c.scope_id, c.ad_id))
    m = Model(unit=unit or S._unit(budget, an), cells=cells, free=[])
    if objective in FILL:
        if objective == "min_blended_cost":
            order = S.default_priority(sb, an, "min_blended_cost")
        else:
            order = [c for c in (S._cref(p) for p in priority) if c in an.legal] if priority else S.default_priority(sb, an)
        m.order = list(dict.fromkeys(order))
        m.free = list(m.order)
    else:
        for c in cells:
            f = S._coefficient(an, c, objective)
            if f is not None and f > 0:
                m.coef[c] = f
        m.free = [c for c in cells if c in m.coef]
    cs = set(cells)
    m.cons.append(("budget", "sum<=", (cells, Fraction(budget))))
    for s in sb.scopes:
        if not s.is_peer and s.max_spend_usd is not None:
            mem = [c for c in cells if c.scope_id == s.scope_id]
            if mem:
                m.cons.append((f"scope_cap:{s.scope_id}", "sum<=", (mem, Fraction(s.max_spend_usd))))
    for c in cells:
        lim = sb.in_force_limit(c.scope_id, c.ad_id)
        if lim is not None and lim.max_spend_usd is not None:
            m.cons.append((f"ad_limit:{lim.limit_id}", "sum<=", ([c], Fraction(lim.max_spend_usd))))
    fam: dict = {}
    for o in obs:
        b = o.body
        if isinstance(b, GroupCap) and (b.effective_on is None or b.effective_on <= rq.as_of):
            f = b.family or o.obligation_id
            r = b.effective_on or rq.as_of.replace(year=1)
            if f not in fam or r > fam[f][0]:
                fam[f] = (r, o)
    for _, o in fam.values():
        mem = [c for c in dict.fromkeys(o.body.members) if c in cs]
        if mem:
            m.cons.append((o.obligation_id, "sum<=", (mem, Fraction(o.body.cap_usd))))
    prices: dict = {}
    for o in obs:
        if isinstance(o.body, IndivisibleBlock) and o.body.cell in cs:
            prices.setdefault(o.body.cell, []).append((o.obligation_id, Fraction(o.body.price_usd)))
    for c, ps in prices.items():
        m.blocks[c] = ps[0][1] if len({p for _, p in ps}) == 1 else None  # conflicting prices: only 0
        m.cons.append((ps[0][0], "block", (c, sorted({p for _, p in ps}))))
    for o in obs:
        b = o.body
        if isinstance(b, AtMostK):
            mem = [c for c in dict.fromkeys(b.members) if c in cs]
            if mem:
                m.cons.append((o.obligation_id, "atmost", (mem, b.k)))
        elif isinstance(b, LinearAllocationConstraint):
            terms = [(t.cell, Fraction(t.coeff)) for t in b.terms]
            m.cons.append((o.obligation_id, "linear", (terms, b.operator, Fraction(b.bound_usd))))
    return m


def violations(m: Model, x: dict) -> list[str]:
    """Names of constraints that the dollar vector `x` (CellRef or key -> amount) violates."""
    v = {S._cref(c): Fraction(a) for c, a in x.items()}
    bad = []
    for c, a in v.items():
        if a < 0 or (a and c not in m.cells):
            bad.append(f"illegal_cell:{_k(c)}")
        elif a * m.unit != int(a * m.unit):
            bad.append(f"granularity:{_k(c)}")
    for name, kind, d in m.cons:
        if kind == "sum<=":
            ok = sum(v.get(c, 0) for c in d[0]) <= d[1]
        elif kind == "block":
            ok = v.get(d[0], 0) == 0 or (len(d[1]) == 1 and v.get(d[0], 0) == d[1][0])
        elif kind == "atmost":
            ok = sum(1 for c in d[0] if v.get(c, 0) > 0) <= d[1]
        else:
            terms, op, bound = d
            lhs = sum((a * v.get(c, 0) for c, a in terms), Fraction(0))
            ok = {"<=": lhs <= bound, ">=": lhs >= bound, "=": lhs == bound}[op]
        if not ok:
            bad.append(name)
    return bad


def objective_value(m: Model, x: dict) -> Fraction:
    v = {S._cref(c): Fraction(a) for c, a in x.items()}
    if not m.coef:
        return sum(v.values(), Fraction(0))
    return sum(((m.coef[c] if c in m.blocks else m.coef[c] * a) for c, a in v.items() if a and c in m.coef), Fraction(0))


def _terms(m: Model):
    n = {c: z3.Int(f"n_{_k(c)}") for c in m.cells}
    x = {c: z3.ToReal(n[c]) / m.unit for c in m.cells}
    hard = [n[c] >= 0 for c in m.cells] + [n[c] == 0 for c in m.cells if c not in m.free]
    tracked = []
    for name, kind, d in m.cons:
        if kind == "sum<=":
            e = z3.Sum([x[c] for c in d[0]]) <= z3.RealVal(d[1])
        elif kind == "block":
            e = z3.Or([x[d[0]] == 0] + ([x[d[0]] == z3.RealVal(d[1][0])] if len(d[1]) == 1 else []))
        elif kind == "atmost":
            e = z3.Sum([z3.If(n[c] > 0, 1, 0) for c in d[0]]) <= d[1]
        else:
            terms, op, bound = d
            lhs = z3.Sum([z3.RealVal(a) * (x[c] if c in x else z3.RealVal(0)) for c, a in terms])
            e = {"<=": lhs <= z3.RealVal(bound), ">=": lhs >= z3.RealVal(bound), "=": lhs == z3.RealVal(bound)}[op]
        tracked.append((name, e))
    return n, x, hard, tracked


def _frac(v) -> Fraction:
    if z3.is_int_value(v):
        return Fraction(v.as_long())
    return Fraction(v.numerator_as_long(), v.denominator_as_long())


def core(m: Model, timeout_ms: int = 20000) -> tuple[str, list[str]]:
    """('sat', []) or ('unsat', names of a conflicting constraint subset)."""
    _, _, hard, tracked = _terms(m)
    s = z3.Solver()
    s.set("timeout", timeout_ms)
    s.set("core.minimize", True)
    s.add(*hard)
    for name, e in tracked:
        s.assert_and_track(e, z3.Bool(name))
    r = s.check()
    if r == z3.unsat:
        return "unsat", sorted(str(b) for b in s.unsat_core())
    return str(r), []


def z3_solve(m: Model, timeout_ms: int = 60000) -> dict:
    """Exact optimum (optimising objectives) or lexicographic maximum (fill objectives)."""
    n, x, hard, tracked = _terms(m)
    o = z3.Optimize()
    o.set("timeout", timeout_ms)
    o.add(*hard, *[e for _, e in tracked])
    if m.order:
        for c in m.order:
            o.maximize(n[c])
    elif m.coef:
        o.maximize(z3.Sum([z3.RealVal(m.coef[c]) * (z3.If(n[c] > 0, 1, 0) if c in m.blocks else x[c]) for c in m.coef]))
    r = o.check()
    if r != z3.sat:
        return {"status": str(r), "x": None, "objective": None}
    mod = o.model()
    xs = {c: Fraction(_frac(mod.eval(n[c], model_completion=True)), m.unit) for c in m.cells}
    return {"status": "sat", "x": xs, "objective": objective_value(m, xs)}


def cross_check(sb, metrics, obligations, objective, budget, res: dict, priority=(), candidates=None,
                judgments=(), cents: bool = True) -> dict:
    """Compare a `solver.solve` result with the Z3 model at the solver's unit (and at cents)."""
    m = build(sb, metrics, obligations, objective, budget, priority, candidates, judgments)
    xs = {S.CellRef(scope_id=a["scope_id"], ad_id=a["ad_id"]): Fraction(str(a["allocation_usd"])) for a in res["allocations"]}
    z = z3_solve(m)
    out = {"objective": objective, "unit": m.unit, "cells": len(m.cells), "cons": [n for n, *_ in m.cons],
           "solver_status": res["status"], "z3_status": z["status"], "violations": violations(m, xs)}
    out["feasibility_agree"] = (z["status"] == "sat") == (res["status"] != "infeasible")
    sv = Fraction(*res["objective_exact"])
    if z["status"] == "sat":
        if m.order:
            # the fill rule equals the lexicographic maximum only on a downward-closed set (every linear
            # clause `<=` with coefficients >= 0); otherwise it is a documented convention, not an optimum
            closed = all(k != "linear" or (d[1] == "<=" and all(a >= 0 for _, a in d[0])) for _, k, d in m.cons)
            out["vector_equal"] = all(z["x"].get(c, 0) == xs.get(c, 0) for c in set(m.cells) | set(xs))
            out["objective_agree"] = out["vector_equal"] if closed else None
            out["downward_closed"] = closed
        else:
            out["z3_objective"] = str(z["objective"])
            out["objective_agree"] = z["objective"] == sv and objective_value(m, xs) == sv
    if cents and m.unit == 1 and z["status"] == "sat" and not m.order:
        mc = build(sb, metrics, obligations, objective, budget, priority, candidates, judgments, unit=100)
        zc = z3_solve(mc)
        out["cents_objective"] = str(zc["objective"])
        out["cents_gain"] = str(zc["objective"] - z["objective"]) if zc["objective"] is not None else None
    if res["status"] == "infeasible" or z["status"] == "unsat":
        out["core"] = core(m)
    return out
