"""One-change mutations of legal plans (worked plans or fixture plans).

Each critical mutation must fail the harness with its named check code. Each metamorphic
alternative (same objective value, or a smaller legal plan with cents) must pass the hard checks.
Mutators never read the scored requests.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Callable, Iterable

from .data import DatasetView, id_num
from .harness import CaseFacts, cell_key, parse_json_cell, to_frac


@dataclass
class Mutation:
    name: str
    expected_code: str
    case_id: str
    row: dict
    note: str = ""


def dumps(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False, default=_default)


def _default(o):
    if isinstance(o, Decimal):
        return int(o) if o == o.to_integral_value() else float(o)
    raise TypeError(type(o))


def money(x: Fraction) -> str:
    d = Decimal(x.numerator) / Decimal(x.denominator)
    d = d.quantize(Decimal("0.001")).normalize()
    return format(d, "f")


def num(x: Fraction):
    """JSON number for an amount (int when whole)."""
    if x.denominator == 1:
        return x.numerator
    return Decimal(money(x))


def _load(row: dict, col: str) -> list:
    return parse_json_cell(row[col])


def _with(row: dict, **cols) -> dict:
    out = dict(row)
    for k, v in cols.items():
        out[k] = v if isinstance(v, str) else dumps(v)
    return out


def _sync_tests(row: dict, facts: CaseFacts, total: Fraction) -> dict:
    """Keep proposed-test feasibility fields consistent with a changed rollout (one change at a time)."""
    comps = _load(row, "comparisons_json")
    changed = False
    for c in comps:
        if "available_for_test_usd" in c:
            c["available_for_test_usd"] = num(facts.budget - total)
            if "fits_budget" in c and c.get("estimated_cost_usd") is not None:
                c["fits_budget"] = to_frac(c["estimated_cost_usd"]) <= facts.budget - total
            changed = True
    return _with(row, comparisons_json=comps) if changed else row


def _set_amount(row: dict, idx: int, new: Fraction, facts: CaseFacts) -> dict:
    allocs = _load(row, "allocations_json")
    allocs[idx]["allocation_usd"] = num(new)
    total = sum((to_frac(a["allocation_usd"]) for a in allocs), Fraction(0))
    return _sync_tests(_with(row, allocations_json=allocs, unallocated_budget_usd=money(facts.budget - total)),
                       facts, total)


def _add_alloc(row: dict, scope_id: str, ad_id: str, amount: Fraction, facts: CaseFacts) -> dict | None:
    allocs = _load(row, "allocations_json")
    un = facts.budget - sum((to_frac(a["allocation_usd"]) for a in allocs), Fraction(0))
    if un < amount:
        # take the amount from the largest allocation to keep the budget
        if not allocs:
            return None
        big = max(range(len(allocs)), key=lambda i: to_frac(allocs[i]["allocation_usd"]))
        if to_frac(allocs[big]["allocation_usd"]) <= amount:
            return None
        allocs[big]["allocation_usd"] = num(to_frac(allocs[big]["allocation_usd"]) - amount)
    allocs.append({"ad_variant_id": ad_id, "scope": {"scope_id": scope_id}, "allocation_usd": num(amount)})
    total = sum((to_frac(a["allocation_usd"]) for a in allocs), Fraction(0))
    return _sync_tests(_with(row, allocations_json=allocs, unallocated_budget_usd=money(facts.budget - total)),
                       facts, total)


# ------------------------------------------------------------------------------------------
# critical mutations: each returns a mutated row or None when the plan has no site for it
# ------------------------------------------------------------------------------------------
def m_ineligible_scope(facts: CaseFacts, row: dict):
    allocs = _load(row, "allocations_json")
    inel = sorted((s for s in facts.scope_ids if facts.view.scopes[s]["eligible"] == 0), key=id_num)
    if not allocs or not inel:
        return None
    sid, aid = cell_key(allocs[0])
    twin = [s for s in inel if (s, aid) in facts.cells]
    allocs[0]["scope"] = {"scope_id": (twin or inel)[0]}
    return _with(row, allocations_json=allocs)


def m_over_scope_cap(facts: CaseFacts, row: dict):
    allocs = _load(row, "allocations_json")
    for i, a in enumerate(allocs):
        sid, _ = cell_key(a)
        cap = facts.scope_cap(sid)
        if cap is None:
            continue
        scope_total = sum((to_frac(b["allocation_usd"]) for b in allocs if cell_key(b)[0] == sid), Fraction(0))
        new = to_frac(a["allocation_usd"]) + (cap - scope_total) + 1
        return _set_amount(row, i, new, facts)
    return None


def m_over_ad_limit(facts: CaseFacts, row: dict):
    allocs = _load(row, "allocations_json")
    for i, a in enumerate(allocs):
        _, lim, _ = facts.ad_limit(*cell_key(a))
        if lim is not None and lim > 0:
            return _set_amount(row, i, lim + 1, facts)
    return None


def m_announced_limit_used(facts: CaseFacts, row: dict):
    """Fund up to a limit that is announced (reported_on <= as_of) but not yet effective."""
    allocs = _load(row, "allocations_json")
    for i, a in enumerate(allocs):
        sid, aid = cell_key(a)
        _, lim, _ = facts.ad_limit(sid, aid)
        for r in facts.view.announced_limits(sid, aid, facts.as_of):
            fut = to_frac(r["max_spend_usd"])
            if fut is not None and lim is not None and fut > lim:
                return _set_amount(row, i, fut, facts)
    return None


def _fund_cell_where(facts: CaseFacts, row: dict, pred: Callable) -> dict | None:
    funded = {cell_key(a) for a in _load(row, "allocations_json")}
    for s, a in facts.cells:
        if (s, a) in funded or facts.view.scopes[s]["eligible"] != 1:
            continue
        ad = facts.view.ads[a]
        if ad["ad_source"] != "campaign" or ad["campaign_id"] != facts.request["campaign_id"]:
            continue
        if facts.upper_bound(s, a) < 1:
            continue
        if pred(facts.cell(s, a)):
            out = _add_alloc(row, s, a, Fraction(1), facts)
            if out is not None:
                return out
    return None


def m_pending_secondary_funded(facts, row):
    return _fund_cell_where(facts, row, lambda c: c.secondary_status == "pending")


def m_failing_secondary_funded(facts, row):
    return _fund_cell_where(facts, row, lambda c: c.secondary_status == "confirmed" and c.meets_limit is False)


def m_budget_exceeded(facts: CaseFacts, row: dict):
    allocs = _load(row, "allocations_json")
    if not allocs:
        return None
    un = to_frac(row["unallocated_budget_usd"])
    return _set_amount(row, 0, to_frac(allocs[0]["allocation_usd"]) + un + 1, facts)


def m_wrong_unallocated(facts: CaseFacts, row: dict):
    return _with(row, unallocated_budget_usd=money(to_frac(row["unallocated_budget_usd"]) + 1))


def m_cited_future_row(facts: CaseFacts, row: dict):
    late = sorted((r for r in facts.view.rows_after(facts.request, facts.case_deliveries)
                   if r.startswith(("outcome-report_", "secondary-report_"))), key=id_num)
    if not late:
        return None
    refs = _load(row, "evidence_refs_json") + [{"source_id": late[0], "detail": "later report"}]
    return _with(row, evidence_refs_json=refs)


def m_cited_other_case(facts: CaseFacts, row: dict):
    for rid, r in sorted(facts.view.outcomes.items(), key=lambda kv: id_num(kv[0])):
        if r["delivery_id"] not in facts.case_deliveries and r["reported_on"] <= facts.as_of:
            refs = _load(row, "evidence_refs_json") + [{"source_id": rid, "detail": "another market"}]
            return _with(row, evidence_refs_json=refs)
    return None


def _first_analyzed(row: dict):
    comps = _load(row, "comparisons_json")
    for i, c in enumerate(comps):
        if c.get("status") == "analyzed":
            return comps, i
    return comps, None


def m_wrong_arm_id(facts: CaseFacts, row: dict):
    comps, i = _first_analyzed(row)
    if i is None:
        return None
    comps[i]["arms"] = list(comps[i]["arms"])
    comps[i]["arms"][0] = "arm_99"
    return _with(row, comparisons_json=comps)


def m_analyzed_null_id(facts: CaseFacts, row: dict):
    comps, i = _first_analyzed(row)
    if i is None:
        return None
    comps[i]["comparison_id"] = None
    return _with(row, comparisons_json=comps)


def m_three_decimal_amount(facts: CaseFacts, row: dict):
    allocs = _load(row, "allocations_json")
    if not allocs:
        return None
    return _set_amount(row, 0, to_frac(allocs[0]["allocation_usd"]) - Fraction(5, 1000), facts)


def m_drop_required_citation(facts: CaseFacts, row: dict):
    allocs = _load(row, "allocations_json")
    if not allocs:
        return None
    cell = facts.cell(*cell_key(allocs[0]))
    need = {r["report_id"] for r in cell.outcome_rows if r}
    refs = [e for e in _load(row, "evidence_refs_json") if e.get("source_id") not in need]
    return _with(row, evidence_refs_json=refs)


def m_secondary_value_wrong(facts: CaseFacts, row: dict):
    ms = _load(row, "decision_metrics_json")
    for m in ms:
        v = m["secondary"].get("value")
        if v is not None:
            m["secondary"]["value"] = num(to_frac(v) + 1)
            return _with(row, decision_metrics_json=ms)
    return None


def m_meets_limit_flipped(facts: CaseFacts, row: dict):
    ms = _load(row, "decision_metrics_json")
    for m in ms:
        if isinstance(m["secondary"].get("meets_limit"), bool):
            m["secondary"]["meets_limit"] = not m["secondary"]["meets_limit"]
            return _with(row, decision_metrics_json=ms)
    return None


def m_pending_reported_as_zero(facts: CaseFacts, row: dict):
    ms = _load(row, "decision_metrics_json")
    for m in ms:
        if m["secondary"].get("status") == "pending":
            m["secondary"]["value"] = 0
            m["secondary"]["status"] = "confirmed"
            return _with(row, decision_metrics_json=ms)
    return None


MUTATORS: dict[str, tuple[str, Callable]] = {
    "ineligible_scope": ("S2_INELIGIBLE_SCOPE", m_ineligible_scope),
    "over_scope_cap": ("S4_SCOPE_CAP", m_over_scope_cap),
    "over_ad_limit": ("S5_AD_LIMIT", m_over_ad_limit),
    "announced_limit_used": ("S5_AD_LIMIT", m_announced_limit_used),
    "pending_secondary_funded": ("S7_SECONDARY_NOT_PROVED", m_pending_secondary_funded),
    "failing_secondary_funded": ("S7_SECONDARY_NOT_PROVED", m_failing_secondary_funded),
    "budget_exceeded": ("S3_OVER_BUDGET", m_budget_exceeded),
    "wrong_unallocated": ("UNALLOCATED_MISMATCH", m_wrong_unallocated),
    "cited_future_row": ("CITATION_NOT_VISIBLE", m_cited_future_row),
    "cited_other_case": ("CITATION_OTHER_CASE", m_cited_other_case),
    "wrong_arm_id": ("COMPARISON_ARMS_WRONG", m_wrong_arm_id),
    "analyzed_null_id": ("COMPARISON_STATUS_KEYS", m_analyzed_null_id),
    "three_decimal_amount": ("S3_AMOUNT_FORMAT", m_three_decimal_amount),
    "drop_required_citation": ("CITATION_MISSING_REQUIRED", m_drop_required_citation),
    "secondary_value_wrong": ("METRIC_VALUE", m_secondary_value_wrong),
    "meets_limit_flipped": ("METRIC_MEETS_LIMIT", m_meets_limit_flipped),
    "pending_reported_as_zero": ("METRIC_STATUS", m_pending_reported_as_zero),
}


def generate(view: DatasetView, requests: Iterable[dict], rows: dict[str, dict],
             obligations: dict[str, list[dict]] | None = None, per_mutator: int = 3) -> list[Mutation]:
    """Up to `per_mutator` sites per mutator across the given legal plans (request order)."""
    out: list[Mutation] = []
    facts_by = {}
    for name, (code, fn) in MUTATORS.items():
        n = 0
        for req in requests:
            row = rows.get(req["case_id"])
            if row is None:
                continue
            facts = facts_by.get(req["case_id"]) or CaseFacts(view, req, (obligations or {}).get(req["case_id"]))
            facts_by[req["case_id"]] = facts
            mutated = fn(facts, copy.deepcopy(row))
            if mutated is None or mutated == row:
                continue
            out.append(Mutation(name, code, req["case_id"], mutated))
            n += 1
            if n >= per_mutator:
                break
    return out


# ------------------------------------------------------------------------------------------
# metamorphic acceptance: alternatives that must pass the hard checks
# ------------------------------------------------------------------------------------------
def alt_cents(facts: CaseFacts, row: dict):
    """Smaller legal plan with cents: take 0.50 off the first allocation."""
    allocs = _load(row, "allocations_json")
    for i, a in enumerate(allocs):
        if to_frac(a["allocation_usd"]) > 1:
            return _set_amount(row, i, to_frac(a["allocation_usd"]) - Fraction(1, 2), facts)
    return None


def alt_equal_objective_swap(facts: CaseFacts, row: dict):
    """Move dollars between two legal cells with the same objective weight (equal objective value)."""
    allocs = _load(row, "allocations_json")
    plan = {cell_key(a): to_frac(a["allocation_usd"]) for a in allocs}
    legal = [c for c in facts.cells if not facts.legal_reasons(*c)]
    for src in plan:
        ws = facts.weight(facts.cell(*src))
        if ws is None:
            continue
        for dst in legal:
            if dst == src or facts.weight(facts.cell(*dst)) != ws:
                continue
            room = facts.upper_bound(*dst) - plan.get(dst, Fraction(0))
            cap = facts.scope_cap(dst[0])
            if cap is not None and dst[0] != src[0]:
                used = sum((v for (s, _), v in plan.items() if s == dst[0]), Fraction(0))
                room = min(room, cap - used)
            move = min(room, plan[src] - 1)
            if move >= 1:
                move = Fraction(int(move))
                new = dict(plan)
                new[src] -= move
                new[dst] = new.get(dst, Fraction(0)) + move
                out_allocs = [{"ad_variant_id": a, "scope": {"scope_id": s}, "allocation_usd": num(v)}
                              for (s, a), v in new.items() if v > 0]
                ms = _load(row, "decision_metrics_json")
                if dst not in {cell_key(m) for m in ms}:
                    return None  # alternative would need a new metrics entry; skip this site
                refs = _load(row, "evidence_refs_json")
                cited = {e["source_id"] for e in refs}
                cell = facts.cell(*dst)
                for r in [*cell.outcome_rows, *cell.secondary_rows]:
                    if r and r["report_id"] not in cited:
                        refs.append({"source_id": r["report_id"], "detail": "current report of the second cell"})
                lim, _, _ = facts.ad_limit(*dst)
                if lim is not None and lim["limit_id"] not in cited:
                    refs.append({"source_id": lim["limit_id"], "detail": "limit in force"})
                return _with(row, allocations_json=out_allocs, evidence_refs_json=refs)
    return None


ALTERNATIVES: dict[str, Callable] = {"cents": alt_cents, "equal_objective_swap": alt_equal_objective_swap}
