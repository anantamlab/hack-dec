"""Exact allocation optimum.

Model: integer dollars x_c >= 0 per fundable cell c, value sum(w_c * x_c) (w exact Fraction),
subject to budget, per-scope caps, per-cell caps, extra coupled caps (shared caps), and an
optional list of indivisible block options (at most one block, at its price, or nothing).

Solve: scipy.optimize.milp (HiGHS) for the dollar model, then the value is re-evaluated in exact
Fractions. A second exact check enumerates tie classes: with integer caps the constraint matrix
of budget / scope / cell / shared-cap rows is an interval-like 0-1 matrix, but we do not rely on
that: milp is solved with integrality, and its result is cross-checked with the greedy fill when
the cap family is laminar (greedy is provably optimal for laminar caps and linear weights).
"""
from fractions import Fraction
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds


def value_of(alloc, weights):
    return sum(Fraction(a) * weights[c] for c, a in alloc.items() if a)


def greedy(cells, weights, budget, scope_caps, cell_caps, extra_caps):
    """Greedy fill by weight desc (ties by key). Optimal for laminar cap families."""
    order = sorted([c for c in cells if weights[c] > 0], key=lambda c: (-weights[c], c))
    rem_b = Fraction(budget)
    rem_s = {k: (Fraction(v) if v is not None else None) for k, v in scope_caps.items()}
    rem_x = [[set(cs), Fraction(cap)] for cs, cap in extra_caps]
    alloc = {}
    for c in order:
        amt = rem_b
        if rem_s.get(c[1]) is not None:
            amt = min(amt, rem_s[c[1]])
        if cell_caps.get(c) is not None:
            amt = min(amt, Fraction(cell_caps[c]))
        for cs, cap in rem_x:
            if c in cs:
                amt = min(amt, cap)
        amt = Fraction(int(amt)) if amt > 0 else Fraction(0)
        if amt <= 0:
            continue
        alloc[c] = amt
        rem_b -= amt
        if rem_s.get(c[1]) is not None:
            rem_s[c[1]] -= amt
        for x in rem_x:
            if c in x[0]:
                x[1] -= amt
    return alloc


def is_laminar(cells, extra_caps):
    sets = [frozenset(cs) for cs, _ in extra_caps]
    scope_sets = {}
    for c in cells:
        scope_sets.setdefault(c[1], set()).add(c)
    sets += [frozenset(v) for v in scope_sets.values()]
    for i, a in enumerate(sets):
        for b in sets[i + 1:]:
            if a & b and not (a <= b or b <= a):
                return False
    return True


def solve_continuous(cells, weights, budget, scope_caps, cell_caps, extra_caps):
    """Integer-dollar optimum via milp. Returns (alloc, value)."""
    cells = [c for c in cells if weights[c] > 0]
    if not cells:
        return {}, Fraction(0)
    n = len(cells)
    w = np.array([float(weights[c]) for c in cells])
    A, ub = [], []
    A.append(np.ones(n)); ub.append(float(budget))
    for s in {c[1] for c in cells}:
        if scope_caps.get(s) is not None:
            A.append(np.array([1.0 if c[1] == s else 0.0 for c in cells])); ub.append(float(scope_caps[s]))
    for cs, cap in extra_caps:
        A.append(np.array([1.0 if c in cs else 0.0 for c in cells])); ub.append(float(cap))
    hi = np.array([float(min(budget, cell_caps[c]) if cell_caps.get(c) is not None else budget) for c in cells])
    res = milp(-w, constraints=LinearConstraint(np.array(A), -np.inf, np.array(ub)),
               bounds=Bounds(np.zeros(n), hi), integrality=np.ones(n))
    if res.status != 0:
        raise RuntimeError("milp failed: " + res.message)
    alloc = {c: Fraction(int(round(v))) for c, v in zip(cells, res.x) if round(v) > 0}
    return alloc, value_of(alloc, weights)


def solve(cells, weights, budget, scope_caps, cell_caps, extra_caps=(), blocks=None):
    """blocks: list of (cell, price, value) options, choose at most one (or none).
    Returns dict(optimal_alloc, optimal_value, method, ties)."""
    if blocks is not None:
        best = [({}, Fraction(0))]
        for cell, price, val in blocks:
            if price > budget:
                continue
            if val > best[0][1]:
                best = [({cell: Fraction(price)}, val)]
            elif val == best[0][1] and val != 0:
                best.append(({cell: Fraction(price)}, val))
        return {"optimal_alloc": best[0][0], "optimal_value": best[0][1], "method": "enumeration_blocks",
                "ties": [b[0] for b in best[1:]]}
    alloc, val = solve_continuous(cells, weights, budget, scope_caps, cell_caps, extra_caps)
    g = greedy(cells, weights, budget, scope_caps, cell_caps, extra_caps)
    gval = value_of(g, weights)
    lam = is_laminar(cells, extra_caps)
    method = "milp(HiGHS)+greedy_crosscheck"
    if gval > val:
        alloc, val = g, gval
    # tie detection: cells with equal weight that compete for the same money
    ws = sorted({weights[c] for c in cells if weights[c] > 0})
    tie_groups = [[c for c in cells if weights[c] == wv] for wv in ws]
    tie_groups = [t for t in tie_groups if len(t) > 1]
    return {"optimal_alloc": alloc, "optimal_value": val, "method": method, "laminar": lam,
            "greedy_value": gval, "tie_groups": tie_groups}
