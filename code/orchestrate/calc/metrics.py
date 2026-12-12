"""Exact cell and pooled metrics (Track A). Fractions decide; `display` only formats.

Status precedence (contracts/metrics.py, final_architecture.md 4.3 rule 3, first match wins):
unavailable (no usable input or zero denominator) > pending > unavailable (missing/incompatible)
> partial_window > confirmed. `partial_window` is set only by a model-registered definition note,
so these functions never produce it.
"""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

from orchestrate.contracts.metrics import CellMetrics, DerivedValue, Population, SecondaryCheck
from orchestrate.contracts.sandbox import Delivery, Sandbox

__all__ = ["cell_metrics", "pooled_metrics", "meets_limit", "display", "frac", "status_of"]


def frac(x) -> Fraction:
    return x if isinstance(x, Fraction) else Fraction(x)


def _round_int(q: Fraction, mode: str) -> int:
    """Round a non-negative rational to an integer; ties per `mode`."""
    f = q.numerator // q.denominator
    r = q - f
    if r > Fraction(1, 2) or (r == Fraction(1, 2) and (mode == "half_up" or f % 2 == 1)):
        return f + 1
    return f


def display(x: Fraction | int | Decimal | None, unit: str, mode: str = "half_even") -> float | int | None:
    """Round the exact value to 2 decimals (counts and days to int).

    DEVIATION from the contract text ("half-up"): the default is round-half-even on the exact
    rational, because the worked plans use it. All 11 exact ties among the 466 money/percent values
    of dataset/sample_output.csv go to the even digit (5.125 -> 5.12, 4.625 -> 4.62); half-up
    reproduces 0 of the 10 ties that differ. Pass `mode="half_up"` for the other convention.
    Display never decides a check.
    """
    if x is None:
        return None
    x = frac(x)
    sign = -1 if x < 0 else 1
    if unit in ("count", "days"):
        return sign * _round_int(abs(x), mode)
    cents = _round_int(abs(x) * 100, mode)
    return float(Decimal(sign * cents) / Decimal(100))


def meets_limit(num: int, den: int, op: str, limit: Decimal) -> bool:
    """Exact: compare 100*num with limit*den. Equality passes both operators."""
    if den <= 0:
        raise ValueError("denominator must be positive")
    lhs, rhs = 100 * Fraction(num), frac(limit) * den
    if op == "<=":
        return lhs <= rhs
    if op == ">=":
        return lhs >= rhs
    raise ValueError(f"unknown operator {op!r}")


def status_of(expected: int, included: int, pending: int, missing: int) -> str:
    """Metric status from input accounting (4.3 rule 3)."""
    if expected == 0 or included + pending == 0:
        return "unavailable"
    if pending:
        return "pending"
    if missing:
        return "unavailable"
    return "confirmed"


def _exact(x: Fraction | None):
    return None if x is None else (x.numerator, x.denominator)


def _metrics(sb: Sandbox, deliveries: list[Delivery], scope_id, ad_id, unit_value: Fraction | None) -> CellMetrics:
    rq = sb.request
    ids = [d.delivery_id for d in deliveries]
    spend = sum((d.spend_usd for d in deliveries), Decimal(0))

    # ---- qualifying outcomes (stage outcome, event == success_event, current snapshot)
    pop = Population(expected=list(ids))
    n = 0
    out_ids: list[str] = []
    settles: list[str] = []
    notes: list[str] = []
    for d in deliveries:
        row = sb.current_outcome(d.delivery_id, rq.success_event)
        if row is None:
            contested = [o for o in sb.outcomes if o.delivery_id == d.delivery_id and o.event == rq.success_event
                         and o.snapshot == "contested"]
            pop.missing.append(d.delivery_id)
            if contested:
                notes.append(f"{d.delivery_id}: contested snapshot")
            continue
        out_ids.append(row.report_id)
        if row.stage != "outcome":
            pop.incompatible.append(d.delivery_id)
        elif row.count is None:
            pop.pending.append(d.delivery_id)
            if row.settles_on:
                settles.append(row.settles_on.isoformat())
        else:
            pop.included.append(d.delivery_id)
            n += row.count
    o_status = status_of(len(ids), len(pop.included), len(pop.pending), len(pop.missing) + len(pop.incompatible))
    n_val = Fraction(n) if o_status == "confirmed" else None
    common = dict(source_ids=out_ids, population=pop, settles_on=min(settles) if o_status == "pending" and settles else None,
                  note="; ".join(notes) or None)
    qual = DerivedValue(formula="sum", name="qualifying_outcomes", unit="count", exact=_exact(n_val),
                        display=display(n_val, "count"), status=o_status,
                        operands={"event": rq.success_event, "count": n if o_status == "confirmed" else None}, **common)

    # ---- primary
    p_ids = ids + out_ids
    pcommon = dict(source_ids=p_ids, population=pop.model_copy(deep=True), settles_on=common["settles_on"],
                   note=common["note"])
    if rq.objective == "cost_per_outcome":
        val = frac(spend) / n_val if (n_val is not None and n_val > 0) else None
        st = o_status if o_status != "confirmed" else ("confirmed" if val is not None else "unavailable")
        primary = DerivedValue(formula="cost_per_outcome", name="cost_per_outcome", unit="USD", exact=_exact(val),
                               display=display(val, "USD"), status=st,
                               operands={"spend_usd": str(spend), "count": n if n_val is not None else None},
                               **{**pcommon, "note": pcommon["note"] or ("zero confirmed outcomes" if n_val == 0 else None)})
    elif rq.objective == "max_confirmed_outcomes":
        primary = DerivedValue(formula="sum", name="max_confirmed_outcomes", unit="count", exact=_exact(n_val),
                               display=display(n_val, "count"), status=o_status,
                               operands={"count": n if n_val is not None else None}, **pcommon)
    else:
        uv = frac(rq.outcome_value_usd) if rq.outcome_value_usd is not None else (
            frac(unit_value) if unit_value is not None else None)
        inc = frac(rq.incentive_cost_usd) if rq.incentive_cost_usd is not None else Fraction(0)
        val = n_val * (uv - inc) - frac(spend) if (n_val is not None and uv is not None) else None
        st = o_status if (o_status != "confirmed" or uv is not None) else "unavailable"
        primary = DerivedValue(formula="net_value", name="net_value", unit="USD", exact=_exact(val),
                               display=display(val, "USD"), status=st,
                               operands={"spend_usd": str(spend), "count": n if n_val is not None else None,
                                         "unit_value_usd": None if uv is None else float(uv),
                                         "incentive_usd": float(inc)},
                               **{**pcommon, "note": pcommon["note"] or (None if uv is not None else "no unit value")})

    # ---- secondary (request metric, current snapshot, summed numerators and denominators)
    spop = Population(expected=list(ids))
    num = den = 0
    sec_ids: list[str] = []
    ssettles: list[str] = []
    for d in deliveries:
        row = sb.current_secondary(d.delivery_id, rq.secondary_metric)
        if row is None:
            spop.missing.append(d.delivery_id)
            continue
        sec_ids.append(row.report_id)
        if row.numerator is None:
            spop.pending.append(d.delivery_id)
            if row.settles_on:
                ssettles.append(row.settles_on.isoformat())
        elif row.denominator is None:
            spop.incompatible.append(d.delivery_id)
        else:
            spop.included.append(d.delivery_id)
            num += row.numerator
            den += row.denominator
    s_status = status_of(len(ids), len(spop.included), len(spop.pending), len(spop.missing) + len(spop.incompatible))
    if s_status == "confirmed" and den == 0:
        s_status = "unavailable"
    rate = Fraction(100 * num, den) if s_status == "confirmed" else None
    sval = DerivedValue(formula="secondary_rate", name=rq.secondary_metric, unit="percent", exact=_exact(rate),
                        display=display(rate, "percent"), status=s_status,
                        operands={"numerator": num if rate is not None else None,
                                  "denominator": den if rate is not None else None},
                        source_ids=sec_ids, population=spop,
                        settles_on=min(ssettles) if s_status == "pending" and ssettles else None)
    secondary = SecondaryCheck(value=sval, numerator=num if rate is not None else None,
                               denominator=den if rate is not None else None, operator=rq.secondary_operator,
                               limit=rq.secondary_limit_pct,
                               meets_limit=meets_limit(num, den, rq.secondary_operator, rq.secondary_limit_pct)
                               if rate is not None else None)

    # ---- cell facts
    sc = sb.scope(scope_id) if scope_id else None
    lim = sb.in_force_limit(scope_id, ad_id) if (scope_id and ad_id) else None
    return CellMetrics(scope_id=scope_id, ad_id=ad_id, delivery_ids=ids, spend_usd=spend, qualifying_outcomes=qual,
                       primary=primary, secondary=secondary, eligible=sc.eligible if sc else None,
                       scope_cap_usd=sc.max_spend_usd if sc else None,
                       in_force_limit_id=lim.limit_id if lim else None,
                       in_force_limit_usd=lim.max_spend_usd if lim else None,
                       remaining_capacity=lim.remaining_capacity if lim else None)


def cell_metrics(sb: Sandbox, scope_id: str, ad_id: str, unit_value: Fraction | None = None) -> CellMetrics:
    """Metrics of one client cell: all its visible deliveries pooled (sum spend, counts, num, den)."""
    return _metrics(sb, sb.deliveries_of(scope_id, ad_id), scope_id, ad_id, unit_value)


def pooled_metrics(sb: Sandbox, delivery_ids: list[str], unit_value: Fraction | None = None) -> CellMetrics:
    """Metrics of a population of visible deliveries (e.g. an A/B arm or several scopes).

    `scope_id` / `ad_id` are set only when every delivery shares them. Unknown ids raise KeyError.
    """
    dels: list[Delivery] = []
    for did in dict.fromkeys(delivery_ids):
        d = sb.record(did)
        if not isinstance(d, Delivery):
            raise KeyError(f"{did} is not a visible delivery")
        dels.append(d)
    scopes = {d.scope_id for d in dels}
    ads = {d.ad_id for d in dels}
    return _metrics(sb, dels, next(iter(scopes)) if len(scopes) == 1 else None,
                    next(iter(ads)) if len(ads) == 1 else None, unit_value)
