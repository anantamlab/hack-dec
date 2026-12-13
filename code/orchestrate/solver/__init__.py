"""Allocation solver (Track A): legal cell bounds, exact objectives, CP-SAT for coupled constraints.

Hard rules (final_architecture.md 6.3) and binding obligations (6.2) decide which cells are legal.
Objectives (all on whole dollars; cents when a budget, cap, price or bound carries cents):
- `priority_fill`: walk the cells in the given order (default: the request objective rank, see
  `default_priority`); give each min(remaining budget, scope headroom, ad limit, group headroom,
  linear `<=` headroom). A block gets its full price or nothing. At-most-k skips a cell once k are funded.
- `min_blended_cost`: `priority_fill` in cost-per-outcome ascending order (a fill rule: minimum blended
  cost per outcome is not linear; this is the documented convention of the worked plans).
- `max_projected_outcomes`: maximise sum x * outcomes / spend (a block counts
  `projection_floor(price, spend, outcomes)`).
- `max_net_value`: maximise sum x * (outcomes * (value - incentive) / spend - 1); only cells with a
  positive coefficient are funded (a block counts its projected net value, funded only when > 0).
- `max_total_spend`: maximise the total (used by `max_total`).
Linear objectives without blocks, group caps, at-most-k or linear constraints have laminar capacities
(cell within scope within budget): greedy by coefficient is exact there. Otherwise CP-SAT runs with one
worker and a fixed seed. Every returned vector is re-scored with exact Fractions.
Cells without confirmed, positive qualifying outcomes get no objective support and are never funded
by the optimising objectives (an explicit `priority` list may still name them; legality is unchanged).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Iterable

from orchestrate.calc.metrics import cell_metrics, display, meets_limit
from orchestrate.calc.projection import projection_floor
from orchestrate.contracts.metrics import CellMetrics
from orchestrate.contracts.obligations import (
    AtMostK,
    BoundedAudit,
    CellExclusion,
    CellRef,
    GroupCap,
    IndivisibleBlock,
    Judgment,
    LinearAllocationConstraint,
    MinConfirmedOutcomes,
    PlacementRequirement,
    PositiveNetValueRequired,
    RegisteredObligation,
    UnitEconomics,
)
from orchestrate.contracts.sandbox import Sandbox

__all__ = ["CellBounds", "legal_cell_bounds", "analyse", "solve", "max_total", "default_priority", "OBJECTIVES"]

OBJECTIVES = ("priority_fill", "min_blended_cost", "max_projected_outcomes", "max_net_value", "max_total_spend")
_SEED = 20261212


@dataclass(frozen=True)
class CellBounds:
    cell: CellRef
    ub_usd: Decimal | None  # min of scope cap, in-force ad limit and group caps; None = only the budget
    block_price: Decimal | None  # allocation is 0 or exactly this
    rate: Fraction | None  # confirmed qualifying outcomes per dollar of historical spend


def _key(c: CellRef) -> str:
    return f"{c.scope_id}|{c.ad_id}"


def _cref(k) -> CellRef:
    if isinstance(k, CellRef):
        return k
    if isinstance(k, str):
        s, a = k.split("|", 1)
        return CellRef(scope_id=s, ad_id=a)
    return CellRef(scope_id=k[0], ad_id=k[1])


def _min(*xs):
    vals = [x for x in xs if x is not None]
    return min(vals) if vals else None


@dataclass
class Analysis:
    """Everything the solver needs about one case (legal cells and coupled constraints)."""

    legal: dict[CellRef, CellBounds]
    excluded: dict[str, str]
    metrics: dict[CellRef, CellMetrics]
    scope_caps: dict[str, Decimal | None]
    ad_limits: dict[CellRef, tuple[str, Decimal | None]]
    groups: list[tuple[str, list[CellRef], Decimal]] = field(default_factory=list)
    blocks: dict[CellRef, tuple[str, Decimal]] = field(default_factory=dict)
    at_most: list[tuple[str, list[CellRef], int]] = field(default_factory=list)
    linear: list[tuple[str, list[tuple[CellRef, Fraction]], str, Fraction]] = field(default_factory=list)
    unit_values: dict[CellRef, tuple[Fraction | None, Fraction]] = field(default_factory=dict)


def _binding(obligations: Iterable[RegisteredObligation]) -> list[RegisteredObligation]:
    return [o for o in obligations if o.status == "binding"]


def _covers(cells, c: CellRef) -> bool:
    return cells == "all" or c in set(cells)


def _unit_value(sb: Sandbox, obs: list[RegisteredObligation], c: CellRef) -> tuple[Fraction | None, Fraction]:
    """Value and incentive per outcome: request fields first, else the latest effective UnitEconomics
    clause covering the cell (a clause naming the cell beats an `all` clause)."""
    rq = sb.request
    best = None
    for o in obs:
        b = o.body
        if isinstance(b, UnitEconomics) and _covers(b.cells, c) and (b.effective_on is None or b.effective_on <= rq.as_of):
            rank = (b.cells != "all", b.effective_on or rq.as_of.replace(year=1))
            if best is None or rank > best[0]:
                best = (rank, b)
    value = Fraction(rq.outcome_value_usd) if rq.outcome_value_usd is not None else (
        Fraction(best[1].value_per_outcome_usd) if best else None)
    inc = Fraction(rq.incentive_cost_usd) if rq.incentive_cost_usd is not None else (
        Fraction(best[1].incentive_per_outcome_usd) if best else Fraction(0))
    return value, inc


def _secondary_proved(sb: Sandbox, m: CellMetrics, obs: list[RegisteredObligation]) -> tuple[bool, str]:
    sec = m.secondary
    if sec.value.status == "confirmed":
        return (True, "") if sec.meets_limit else (False, "secondary_fails_limit")
    if sec.value.status != "pending":
        return False, f"secondary_{sec.value.status}"
    rq = sb.request
    audits = {o.body.delivery_id: o for o in obs if isinstance(o.body, BoundedAudit)}
    num = den = 0
    for did in m.delivery_ids:
        row = sb.current_secondary(did, rq.secondary_metric)
        if row is None:
            return False, "secondary_unavailable"
        if row.numerator is not None:
            num += row.numerator
            den += row.denominator or 0
            continue
        o = audits.get(did)
        if o is None:
            return False, "secondary_pending"
        a: BoundedAudit = o.body
        if (a.report_id != row.report_id or a.metric != rq.secondary_metric
                or (row.denominator is not None and row.denominator != a.denominator)
                or (a.adjudicated is not None and a.adjudicated + a.unresolved != a.denominator)
                or a.known_events + a.unresolved * a.max_added_per_unresolved > a.denominator or a.denominator <= 0):
            return False, f"bounded_audit_invalid:{o.obligation_id}"
        worst = a.known_events + (a.unresolved * a.max_added_per_unresolved if rq.secondary_operator == "<=" else 0)
        num += worst
        den += a.denominator
    if den <= 0:
        return False, "secondary_unavailable"
    if not meets_limit(num, den, rq.secondary_operator, rq.secondary_limit_pct):
        return False, "bounded_audit_worst_case_fails"
    return True, ""


def _block_outcomes(m: CellMetrics, price: Decimal) -> int | None:
    n = m.qualifying_outcomes
    if n.status != "confirmed" or not m.spend_usd:
        return None
    return projection_floor(price, m.spend_usd, int(n.display))


def _rate(m: CellMetrics) -> Fraction | None:
    n = m.qualifying_outcomes
    if n.status != "confirmed" or not m.spend_usd or n.exact is None:
        return None
    return Fraction(*n.exact) / Fraction(m.spend_usd)


def analyse(sb: Sandbox, metrics: dict | None, obligations: list[RegisteredObligation],
            judgments: Iterable[Judgment] = (), candidates: Iterable | None = None) -> Analysis:
    rq = sb.request
    obs = _binding(obligations)
    mets: dict[CellRef, CellMetrics] = {_cref(k): v for k, v in (metrics or {}).items()}
    client_scopes = {s.scope_id: s for s in sb.scopes if not s.is_peer}
    client_ads = {a.ad_id for a in sb.ads if not a.is_peer and a.campaign_id == rq.campaign_id}
    cells = [CellRef(scope_id=s, ad_id=a) for s, a in sb.cells()]
    if candidates is not None:
        cand = [_cref(c) for c in candidates]
        cells = list(dict.fromkeys(cand))
    verdicts: dict[str, str] = {}
    for j in judgments:  # the latest creative_compliance judgment on a subject wins (same rule as verify)
        if j.kind == "creative_compliance":
            verdicts[j.subject] = j.verdict

    # group caps: latest effective version per family binds
    fam: dict[str, tuple] = {}
    for o in obs:
        b = o.body
        if isinstance(b, GroupCap):
            if b.effective_on is not None and b.effective_on > rq.as_of:
                continue
            f = b.family or o.obligation_id
            rank = b.effective_on or rq.as_of.replace(year=1)
            if f not in fam or rank > fam[f][0]:
                fam[f] = (rank, o)
    groups = [(f"group_cap:{o.obligation_id}", list(dict.fromkeys(o.body.members)), o.body.cap_usd)
              for _, o in sorted(fam.values(), key=lambda t: t[1].obligation_id)]
    blocks: dict[CellRef, tuple[str, Decimal]] = {}
    for o in obs:
        if isinstance(o.body, IndivisibleBlock):
            c = o.body.cell
            if c in blocks and blocks[c][1] != o.body.price_usd:
                blocks[c] = (blocks[c][0], Decimal(-1))  # conflicting prices: not fundable
            else:
                blocks.setdefault(c, (f"block:{o.obligation_id}", o.body.price_usd))
    at_most = [(f"at_most_k:{o.obligation_id}", list(dict.fromkeys(o.body.members)), o.body.k)
               for o in obs if isinstance(o.body, AtMostK)]
    linear = [(f"linear:{o.obligation_id}", [(t.cell, Fraction(t.coeff)) for t in o.body.terms], o.body.operator,
               Fraction(o.body.bound_usd)) for o in obs if isinstance(o.body, LinearAllocationConstraint)]

    legal: dict[CellRef, CellBounds] = {}
    excluded: dict[str, str] = {}
    ad_limits: dict[CellRef, tuple[str, Decimal | None]] = {}
    unit_values: dict[CellRef, tuple[Fraction | None, Fraction]] = {}
    visible_cells = set(sb.cells())
    for c in cells:
        k = _key(c)
        sc = client_scopes.get(c.scope_id)
        if sc is None or c.ad_id not in client_ads:
            excluded[k] = "not_client_cell"
            continue
        if (c.scope_id, c.ad_id) not in visible_cells:
            excluded[k] = "no_visible_delivery"
            continue
        m = mets.get(c)
        if m is None:
            m = mets[c] = cell_metrics(sb, c.scope_id, c.ad_id)
        uv = unit_values[c] = _unit_value(sb, obs, c)
        lim = sb.in_force_limit(c.scope_id, c.ad_id)
        if lim is not None:
            ad_limits[c] = (f"ad_limit:{lim.limit_id}", lim.max_spend_usd)
        reason = ""
        if not sc.eligible:
            reason = "scope_ineligible"
        elif sc.max_spend_usd is not None and sc.max_spend_usd <= 0:
            reason = "scope_cap_zero"
        elif lim is not None and lim.max_spend_usd is not None and lim.max_spend_usd <= 0:
            reason = f"ad_limit_zero:{lim.limit_id}"
        elif lim is not None and lim.remaining_capacity == 0:
            reason = f"remaining_capacity_zero:{lim.limit_id}"
        else:
            ok, why = _secondary_proved(sb, m, obs)
            if not ok:
                reason = why
        if not reason:
            for o in obs:
                b = o.body
                if isinstance(b, CellExclusion) and c in set(b.cells):
                    reason = f"cell_exclusion:{o.obligation_id}"
                elif isinstance(b, PlacementRequirement) and c in set(b.cells) and verdicts.get(k) != "compliant":
                    reason = f"placement_not_compliant:{o.obligation_id}"
                elif isinstance(b, MinConfirmedOutcomes) and _covers(b.cells, c) and not (
                        m.qualifying_outcomes.status == "confirmed" and m.qualifying_outcomes.display >= b.n):
                    reason = f"min_confirmed_outcomes:{o.obligation_id}"
                elif isinstance(b, PositiveNetValueRequired) and _covers(b.cells, c):
                    nv = _cell_net_value_sign(m, uv, blocks.get(c))
                    if nv is None or nv <= 0:
                        reason = f"net_value_not_positive:{o.obligation_id}"
                if reason:
                    break
        ub = _min(sc.max_spend_usd, lim.max_spend_usd if lim else None,
                  *[cap for _, mem, cap in groups if c in mem])
        price = blocks[c][1] if c in blocks else None
        if not reason and price is not None and (price <= 0 or (ub is not None and price > ub)
                                                  or price > rq.budget_usd):
            reason = f"block_not_fundable:{blocks[c][0].split(':', 1)[1]}"
        if not reason and ub is not None and ub <= 0:
            reason = "zero_headroom"
        if reason:
            excluded[k] = reason
            continue
        legal[c] = CellBounds(cell=c, ub_usd=ub, block_price=price, rate=_rate(m))
    return Analysis(legal=legal, excluded=excluded, metrics=mets,
                    scope_caps={s: client_scopes[s].max_spend_usd for s in client_scopes},
                    ad_limits=ad_limits, groups=groups, blocks=blocks, at_most=at_most, linear=linear,
                    unit_values=unit_values)


def _cell_net_value_sign(m: CellMetrics, uv, block) -> Fraction | None:
    value, inc = uv
    r = _rate(m)
    if value is None or r is None:
        return None
    if block is not None and block[1] > 0:
        proj = _block_outcomes(m, block[1])
        return None if proj is None else proj * (value - inc) - Fraction(block[1])
    return r * (value - inc) - 1


def legal_cell_bounds(sb: Sandbox, metrics: dict, obligations: list[RegisteredObligation],
                      judgments: Iterable[Judgment] = ()) -> dict[CellRef, CellBounds]:
    """Legal client cells with their bounds (illegal cells are omitted; `solve` reports their reasons)."""
    return analyse(sb, metrics, obligations, judgments).legal


# --------------------------------------------------------------------------- objectives

def _coefficient(an: Analysis, c: CellRef, objective: str) -> Fraction | None:
    """Objective value per dollar (or per block for a block cell). None = no objective support."""
    m = an.metrics[c]
    r = an.legal[c].rate
    block = an.blocks.get(c)
    if objective == "max_total_spend":
        return Fraction(block[1]) if block else Fraction(1)
    if r is None or r <= 0:
        return None
    if objective == "max_projected_outcomes":
        if block:
            proj = _block_outcomes(m, block[1])
            return Fraction(proj) if proj else None
        return r
    if objective == "max_net_value":
        value, inc = an.unit_values.get(c, (None, Fraction(0)))
        if value is None:
            return None
        coef = _cell_net_value_sign(m, (value, inc), block)
        return coef if coef is not None and coef > 0 else None
    raise ValueError(objective)


def default_priority(sb: Sandbox, an: Analysis, objective: str | None = None) -> list[CellRef]:
    """Legal cells with confirmed positive outcomes ranked by the request objective:
    cost per outcome ascending, confirmed outcomes descending, or net value per dollar descending;
    ties by scope_id then ad_id."""
    objective = objective or sb.request.objective
    ranked = []
    for c in an.legal:
        m = an.metrics[c]
        r = an.legal[c].rate
        if r is None or r <= 0:
            continue
        if objective in ("cost_per_outcome", "min_blended_cost"):
            score = 1 / r
        elif objective == "max_confirmed_outcomes":
            score = -Fraction(m.qualifying_outcomes.display)
        elif objective == "net_value":
            value, inc = an.unit_values.get(c, (None, Fraction(0)))
            if value is None:
                continue
            score = -(r * (value - inc) - 1)
        else:
            raise ValueError(objective)
        ranked.append((score, c.scope_id, c.ad_id, c))
    ranked.sort(key=lambda t: t[:3])
    return [t[3] for t in ranked]


# --------------------------------------------------------------------------- solving

def _unit(budget: Decimal, an: Analysis) -> int:
    """1 = whole dollars, 100 = cents (when any money input carries cents)."""
    vals = [budget, *[v for v in an.scope_caps.values() if v is not None],
            *[v for _, v in an.ad_limits.values() if v is not None], *[cap for _, _, cap in an.groups],
            *[p for _, p in an.blocks.values()], *[Decimal(b.numerator) / Decimal(b.denominator) for *_, b in an.linear]]
    return 100 if any(Decimal(v) != Decimal(v).to_integral_value() for v in vals) else 1


def _scaled_floor(x, u: int) -> int:
    return math.floor(Fraction(x) * u)


class _State:
    """Constraint bookkeeping in integer units for greedy fills and headroom."""

    def __init__(self, an: Analysis, budget: Decimal, u: int, cells: list[CellRef]):
        self.an, self.u = an, u
        self.cells = cells
        self.x = {c: 0 for c in cells}
        self.budget = _scaled_floor(budget, u)

    def headroom(self, c: CellRef) -> int:
        an, u, x = self.an, self.u, self.x
        if c not in an.legal:
            return 0
        h = self.budget - sum(x.values())
        cap = an.scope_caps.get(c.scope_id)
        if cap is not None:
            h = min(h, _scaled_floor(cap, u) - sum(v for d, v in x.items() if d.scope_id == c.scope_id))
        lim = an.ad_limits.get(c)
        if lim is not None and lim[1] is not None:
            h = min(h, _scaled_floor(lim[1], u) - x[c])
        for _, mem, cap in an.groups:
            if c in mem:
                h = min(h, _scaled_floor(cap, u) - sum(x.get(d, 0) for d in mem))
        for _, mem, k in an.at_most:
            if c in mem and x[c] == 0 and sum(1 for d in mem if x.get(d, 0) > 0) >= k:
                h = 0
        for _, terms, op, bound in an.linear:
            coef = sum((a for d, a in terms if d == c), Fraction(0))
            if coef == 0:
                continue
            lhs = sum((a * x.get(d, 0) for d, a in terms), Fraction(0))
            if op == "=" or (op == "<=" and coef < 0) or (op == ">=" and coef > 0):
                continue  # adding never violates `>=` with a positive coefficient; `=` is checked after
            slack = (bound * u - lhs) / coef if op == "<=" else (lhs - bound * u) / (-coef)
            h = min(h, math.floor(slack))
        if c in an.blocks:
            price = _scaled_floor(an.blocks[c][1], u)
            return price if (x[c] == 0 and h >= price) else 0
        return max(0, h)


def _greedy(an: Analysis, budget: Decimal, u: int, order: list[CellRef], cells: list[CellRef]) -> dict[CellRef, int]:
    st = _State(an, budget, u, cells)
    for c in order:
        if c in st.x:
            st.x[c] += st.headroom(c)
    return st.x


def _linear_ok(an: Analysis, x: dict[CellRef, int], u: int) -> bool:
    for _, terms, op, bound in an.linear:
        lhs = sum((a * x.get(d, 0) for d, a in terms), Fraction(0))
        b = bound * u
        if (op == "<=" and lhs > b) or (op == ">=" and lhs < b) or (op == "=" and lhs != b):
            return False
    return True


def _cp_sat(an: Analysis, budget: Decimal, u: int, cells: list[CellRef], coef: dict[CellRef, Fraction]):
    from ortools.sat.python import cp_model

    m = cp_model.CpModel()
    B = _scaled_floor(budget, u)
    x, y = {}, {}
    for c in cells:
        lb = an.legal[c]
        if c in an.blocks:
            price = _scaled_floor(an.blocks[c][1], u)
            y[c] = m.NewBoolVar(f"y_{_key(c)}")
            x[c] = m.NewIntVar(0, price, f"x_{_key(c)}")
            m.Add(x[c] == price * y[c])
        else:
            ub = B if lb.ub_usd is None else min(B, _scaled_floor(lb.ub_usd, u))
            x[c] = m.NewIntVar(0, max(0, ub), f"x_{_key(c)}")
            y[c] = m.NewBoolVar(f"y_{_key(c)}")
            m.Add(x[c] <= max(0, ub) * y[c])
            m.Add(x[c] >= 1).OnlyEnforceIf(y[c])
    m.Add(sum(x.values()) <= B)
    for s, cap in an.scope_caps.items():
        mem = [x[c] for c in cells if c.scope_id == s]
        if cap is not None and mem:
            m.Add(sum(mem) <= _scaled_floor(cap, u))
    for c, (_, lim) in an.ad_limits.items():
        if c in x and lim is not None:
            m.Add(x[c] <= _scaled_floor(lim, u))
    for _, mem, cap in an.groups:
        vs = [x[c] for c in mem if c in x]
        if vs:
            m.Add(sum(vs) <= _scaled_floor(cap, u))
    for _, mem, k in an.at_most:
        vs = [y[c] for c in mem if c in y]
        if vs:
            m.Add(sum(vs) <= k)
    for _, terms, op, bound in an.linear:
        den = math.lcm(*[a.denominator for _, a in terms], (bound * u).denominator)
        expr = sum(int(a * den) * x[c] for c, a in terms if c in x)
        rhs = int(bound * u * den)
        if not isinstance(expr, int):
            m.Add(expr <= rhs) if op == "<=" else (m.Add(expr >= rhs) if op == ">=" else m.Add(expr == rhs))
        elif (op == "<=" and 0 > rhs) or (op == ">=" and 0 < rhs) or (op == "=" and rhs != 0):
            m.Add(sum(x.values()) <= -1)  # infeasible constant constraint
    # objective in units of 1/u dollars: per-dollar coefficients on x (counted in units) and the per-block
    # value times u on y, so a block keeps its weight against divisible cells when u = 100 (cents)
    terms = {c: (coef[c] * u if c in an.blocks else coef[c], y[c] if c in an.blocks else x[c])
             for c in cells if coef.get(c)}
    exact = True
    if terms:
        L = math.lcm(*[f.denominator for f, _ in terms.values()])
        big = max(abs(f) * L for f, _ in terms.values()) * max(B, 1) * len(terms)
        if big > 2 ** 60:
            exact = False
            scale = Fraction(2 ** 40) / max(abs(f) for f, _ in terms.values()) / max(B, 1)
            ints = {c: round(f * scale) for c, (f, _) in terms.items()}
        else:
            ints = {c: int(f * L) for c, (f, _) in terms.items()}
        m.Maximize(sum(ints[c] * v for c, (_, v) in terms.items()))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = _SEED
    solver.parameters.max_time_in_seconds = 30.0
    st = solver.Solve(m)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, False, exact
    return {c: int(solver.Value(x[c])) for c in cells}, st == cp_model.OPTIMAL, exact


def _score(an: Analysis, x: dict[CellRef, int], u: int, objective: str) -> Fraction:
    total = Fraction(0)
    for c, v in x.items():
        if not v:
            continue
        if objective in ("priority_fill", "min_blended_cost", "max_total_spend"):
            total += Fraction(v, u)
            continue
        coef = _coefficient(an, c, objective) or Fraction(0)
        total += coef if c in an.blocks else coef * Fraction(v, u)
    return total


def solve(sb: Sandbox, metrics: dict, obligations: list[RegisteredObligation], objective: str, budget: Decimal,
          priority: Iterable = (), candidates=None, judgments: Iterable[Judgment] = ()) -> dict:
    """Allocation vector under every hard rule and binding obligation. See the module docstring."""
    if objective not in OBJECTIVES:
        raise ValueError(f"unknown objective {objective!r}")
    an = analyse(sb, metrics, obligations, judgments, candidates)
    budget = Decimal(budget)
    u = _unit(budget, an)
    cells = sorted(an.legal, key=lambda c: (c.scope_id, c.ad_id))
    excluded = dict(an.excluded)
    coupled = bool(an.blocks.keys() & set(cells)) or bool(an.groups) or bool(an.at_most) or bool(an.linear)
    method, proved = "greedy_fill", False
    if objective in ("priority_fill", "min_blended_cost"):
        if objective == "min_blended_cost":
            order = default_priority(sb, an, "min_blended_cost")
        else:
            order = [c for c in (_cref(p) for p in priority) if c in an.legal] if priority else default_priority(sb, an)
        for c in cells:
            if c not in order and _key(c) not in excluded:
                excluded[_key(c)] = "not_in_priority" if priority else "no_objective_support"
        x = _greedy(an, budget, u, order, cells)
        status = "feasible" if _linear_ok(an, x, u) else "infeasible"
    else:
        coef = {c: _coefficient(an, c, objective) for c in cells}
        support = [c for c in cells if coef[c] is not None and coef[c] > 0]
        for c in cells:
            if c not in support:
                excluded[_key(c)] = "no_objective_support"
        if not coupled:
            order = sorted(support, key=lambda c: (-coef[c], c.scope_id, c.ad_id))
            x = _greedy(an, budget, u, order, cells)
            method, proved, status = "greedy_exact", True, "optimal"
        else:
            sub = Analysis(**{**an.__dict__, "legal": {c: an.legal[c] for c in support}})
            res, opt, exact = _cp_sat(sub, budget, u, support, coef)
            if res is None:
                x, status = {c: 0 for c in cells}, "infeasible"
            else:
                x = {c: res.get(c, 0) for c in cells}
                status = "optimal" if opt else "feasible"
            method, proved = "cp_sat", bool(res is not None and opt and exact)
    allocs = [{"scope_id": c.scope_id, "ad_id": c.ad_id, "allocation_usd": Decimal(v) / u}
              for c, v in sorted(x.items(), key=lambda t: (t[0].scope_id, t[0].ad_id)) if v > 0]
    total = sum((a["allocation_usd"] for a in allocs), Decimal(0))
    obj = _score(an, x, u, objective)
    st = _State(an, budget, u, cells)
    st.x = dict(x)
    return {
        "allocations": allocs,
        "total_usd": total,
        "objective_value": display(obj, "USD"),
        "objective_exact": (obj.numerator, obj.denominator),
        "proved_optimal": proved,
        "status": status,
        "method": method,
        "binding": _binding_names(an, x, u, budget),
        "headroom": {_key(c): Decimal(st.headroom(c)) / u for c in cells},
        "excluded": dict(sorted(excluded.items())),
    }


def _binding_names(an: Analysis, x: dict[CellRef, int], u: int, budget: Decimal) -> list[str]:
    out = []
    if sum(x.values()) == _scaled_floor(budget, u):
        out.append("budget")
    for s, cap in sorted(an.scope_caps.items()):
        used = sum(v for c, v in x.items() if c.scope_id == s)
        if cap is not None and used and used == _scaled_floor(cap, u):
            out.append(f"scope_cap:{s}")
    for c, (name, lim) in sorted(an.ad_limits.items(), key=lambda t: _key(t[0])):
        if lim is not None and x.get(c) and x[c] == _scaled_floor(lim, u):
            out.append(name)
    for name, mem, cap in an.groups:
        if sum(x.get(c, 0) for c in mem) == _scaled_floor(cap, u):
            out.append(name)
    for c, (name, _) in sorted(an.blocks.items(), key=lambda t: _key(t[0])):
        if x.get(c):
            out.append(name)
    for name, mem, k in an.at_most:
        if sum(1 for c in mem if x.get(c, 0) > 0) >= k:
            out.append(name)
    for name, terms, op, bound in an.linear:
        if sum((a * x.get(c, 0) for c, a in terms), Fraction(0)) == bound * u:
            out.append(name)
    return out


def max_total(sb: Sandbox, metrics: dict, obligations: list[RegisteredObligation], cells: list[CellRef],
              budget: Decimal, judgments: Iterable[Judgment] = ()) -> Decimal:
    """T*: the largest total on `cells` that every hard rule and every binding obligation permits."""
    res = solve(sb, metrics, obligations, "max_total_spend", budget, candidates=cells, judgments=judgments)
    return res["total_usd"]
