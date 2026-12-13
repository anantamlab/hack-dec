"""Independent evaluator harness (Track E).

`evaluate_rows` reads a dataset folder with plain sqlite3/csv (evaluation.data), recomputes every
fact it checks, and returns one CaseEvaluation per requested case. Mechanical failures, mechanical
warnings and semantic results stay separate. Hand-written obligations (fixtures) are optional input;
scored cases are evaluated with structural rules only.

CLI (run from code/):
    python -m evaluation.harness --requests ../dataset/sample_marketing_requests.csv \
        --output-csv ../dataset/sample_output.csv [--dataset ../dataset] [--run-dir runs/<id>] [--report path]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable

from orchestrate.contracts.plan import OUTPUT_COLUMNS
from orchestrate.contracts.verdict import CaseEvaluation, Violation

from . import codes
from .data import ID_PATTERN, CellView, DatasetView, frac, id_num, read_requests
from .oracle_v2.evidence import is_dashboard_export

JSON_COLUMNS = [
    "allocations_json", "decision_metrics_json", "creative_recommendations_json",
    "comparisons_json", "evidence_refs_json",
]
STATUSES = {"confirmed", "pending", "unavailable", "partial_window", "projected"}
# Harness versions are strings ("2.1" is not an int; a float would print 2 as 2.0). "1" = tag harness-v1,
# "2" = tag harness-v2, "2.1" = v2 + settled outcome counts (an operational dashboard export row is not
# the current count when a visible settled row exists; rule shared with oracle_v2.evidence).
HARNESS_VERSIONS = ("1", "2", "2.1")
DEFAULT_HARNESS_VERSION = "2.1"
VALUE_TOL = Fraction(1, 200) + Fraction(1, 10**9)  # any correct half-up/half-even 2-dp display


# --------------------------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------------------------
def harness_version_str(version: Any) -> str:
    """Canonical version string; accepts 1, 2, "1", "2", "2.1" (and 2.1). Raises ValueError otherwise."""
    v = str(version)
    if v not in HARNESS_VERSIONS:
        raise ValueError(f"harness_version must be one of {', '.join(HARNESS_VERSIONS)}, not {version!r}")
    return v


def harness_version_label(version: Any) -> int | str:
    """Value written to metrics/meta: 1 and 2 stay ints (as in the harness-v1/v2 tags), 2.1 is "2.1"."""
    v = harness_version_str(version)
    return int(v) if v in ("1", "2") else v


class Collector:
    def __init__(self) -> None:
        self.failures: list[Violation] = []
        self.warnings: list[Violation] = []

    def fail(self, code: str, message: str, path: str = "", expected: Any = None, observed: Any = None,
             evidence: Iterable[str] = ()) -> None:
        assert code in codes.FAIL, code
        self.failures.append(Violation(code=code, severity="hard", path=path, message=message,
                                       expected=None if expected is None else str(expected),
                                       observed=None if observed is None else str(observed),
                                       evidence=list(evidence)))

    def warn(self, code: str, message: str, path: str = "", expected: Any = None, observed: Any = None,
             evidence: Iterable[str] = ()) -> None:
        assert code in codes.WARN, code
        self.warnings.append(Violation(code=code, severity="advisory", path=path, message=message,
                                       expected=None if expected is None else str(expected),
                                       observed=None if observed is None else str(observed),
                                       evidence=list(evidence)))


def parse_json_cell(text: str) -> Any:
    return json.loads(text, parse_float=Decimal)


def to_frac(x: Any) -> Fraction | None:
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, Decimal)):
        return Fraction(x)
    if isinstance(x, float):
        return frac(x)
    if isinstance(x, str):
        try:
            return Fraction(Decimal(x.strip()))
        except (InvalidOperation, ValueError):
            return None
    return None


def is_number(x: Any) -> bool:
    return isinstance(x, (int, Decimal, float)) and not isinstance(x, bool)


def decimals_of(x: Any) -> int:
    if isinstance(x, int):
        return 0
    d = Decimal(str(x)).normalize()
    return max(0, -d.as_tuple().exponent)


def fmt(x: Fraction | None) -> str:
    if x is None:
        return "null"
    if x.denominator == 1:
        return str(x.numerator)
    return f"{float(x):.4f}".rstrip("0").rstrip(".")


def req_frac(request: dict, key: str) -> Fraction | None:
    v = (request.get(key) or "").strip()
    return Fraction(Decimal(v)) if v else None


def cell_key(item: dict) -> tuple[str | None, str | None]:
    scope = item.get("scope")
    sid = scope.get("scope_id") if isinstance(scope, dict) else None
    return (sid, item.get("ad_variant_id"))


# --------------------------------------------------------------------------------------------
# obligations (hand-written, evaluator-own format; see fixtures/README in build_fixtures.py)
# --------------------------------------------------------------------------------------------
def _members(ob: dict, cells: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    if ob.get("cells") is not None:
        wanted = {tuple(c) for c in ob["cells"]}
        return [c for c in cells if c in wanted]
    ads = set(ob.get("ads") or [])
    scopes = set(ob.get("scopes") or [])
    out = []
    for s, a in cells:
        if ads and a not in ads:
            continue
        if scopes and s not in scopes:
            continue
        out.append((s, a))
    return out


def binding_group_cap(ob: dict, as_of: str) -> Fraction | None:
    vs = [v for v in ob["versions"] if v["date"] <= as_of]
    if not vs:
        return None
    return Fraction(Decimal(str(max(vs, key=lambda v: v["date"])["cap"])))


def unit_economics(request: dict, obligations: list[dict], ad_id: str | None) -> tuple[Fraction | None, Fraction]:
    value = req_frac(request, "outcome_value_usd")
    incentive = req_frac(request, "incentive_cost_usd") or Fraction(0)
    for ob in obligations:
        if ob["kind"] == "unit_economics" and ob.get("ad_id") in (None, ad_id):
            value = Fraction(Decimal(str(ob["unit_value"])))
            if ob.get("incentive") is not None:
                incentive = Fraction(Decimal(str(ob["incentive"])))
    return value, incentive


def bounded_audit(known: int, unresolved: int, max_added: int, denominator: int, op: str, limit: Fraction) -> dict:
    """final_architecture.md 6.6. Integer arithmetic; endpoints swap for '>='."""
    worst_added = known + unresolved * max_added
    if op == "<=":
        best_num, worst_num = known, worst_added
        tol_cap = math.floor(limit * denominator / 100)
        tolerated = tol_cap - known
        passes = 100 * worst_num <= limit * denominator
    else:
        best_num, worst_num = worst_added, known
        tolerated = None
        passes = 100 * worst_num >= limit * denominator
    return {
        "best_case_pct": Fraction(100 * best_num, denominator),
        "worst_case_pct": Fraction(100 * worst_num, denominator),
        "tolerated_additional": tolerated,
        "passes": passes,
        "zero_slack": tolerated is not None and tolerated == unresolved * max_added,
        "already_over_limit": tolerated is not None and tolerated < 0,
    }


def projection_floor(price: Fraction, hist_spend: Fraction, hist_outcomes: int) -> int:
    return math.floor(price / hist_spend * hist_outcomes)


# --------------------------------------------------------------------------------------------
# per-cell legality facts
# --------------------------------------------------------------------------------------------
class CaseFacts:
    """Everything about one case that checks, the oracle and probes need."""

    def __init__(self, view: DatasetView, request: dict, obligations: list[dict] | None = None,
                 settled: bool = False):
        self.view = view
        self.settled = settled  # harness-v2.1: current outcome count skips dashboard exports (data.settled_first)
        self.request = request
        self.obligations = list(obligations or [])
        self.case_id = request["case_id"]
        self.as_of = request["as_of"]
        self.budget = req_frac(request, "budget_usd") or Fraction(0)
        self.op = request["secondary_operator"]
        self.limit = req_frac(request, "secondary_limit_pct")
        self.case_deliveries = view.case_delivery_ids(request)
        self.scope_ids = set(view.case_scope_ids(self.case_id))
        self.cells = view.case_cells(request)
        self._cell_cache: dict[tuple[str, str], CellView] = {}

    def cell(self, scope_id: str, ad_id: str) -> CellView:
        key = (scope_id, ad_id)
        if key not in self._cell_cache:
            self._cell_cache[key] = self.view.cell(self.request, scope_id, ad_id, settled=self.settled)
        return self._cell_cache[key]

    def obligations_of(self, kind: str) -> list[dict]:
        return [o for o in self.obligations if o["kind"] == kind]

    def scope_cap(self, scope_id: str) -> Fraction | None:
        return frac(self.view.scopes[scope_id]["max_spend_usd"])

    def ad_limit(self, scope_id: str, ad_id: str) -> tuple[dict | None, Fraction | None, bool]:
        """(in-force row, max spend or None, blocked by zero capacity)."""
        row = self.view.in_force_limit(scope_id, ad_id, self.as_of)
        if row is None:
            return None, None, False
        return row, frac(row["max_spend_usd"]), row["remaining_capacity"] == 0

    def audit_proof(self, cell: CellView) -> tuple[bool | None, dict | None]:
        """Second proof of S7 (bounded audit) when an obligation authorises it."""
        audits = {o["report_id"]: o for o in self.obligations_of("bounded_audit")}
        if not audits or cell.secondary_status != "pending":
            return None, None
        num = den = 0
        known = unresolved_added = 0
        detail = None
        for row in cell.secondary_rows:
            if row is None:
                return False, None
            if row["numerator"] is not None:
                num += row["numerator"]
                den += row["denominator"]
                continue
            ob = audits.get(row["report_id"])
            if ob is None or row["denominator"] != ob["denominator"]:
                return False, None
            if ob["adjudicated"] + ob["unresolved"] != ob["denominator"]:
                return False, None
            detail = bounded_audit(ob["known"], ob["unresolved"], ob.get("max_added", 1), ob["denominator"],
                                   self.op, self.limit)
            known += ob["known"]
            unresolved_added += ob["unresolved"] * ob.get("max_added", 1)
            den += ob["denominator"]
        worst = num + (known + unresolved_added if self.op == "<=" else known)
        ok = 100 * worst <= self.limit * den if self.op == "<=" else 100 * worst >= self.limit * den
        return ok, detail

    def secondary_proved(self, cell: CellView) -> bool:
        if cell.secondary_status == "confirmed" and cell.meets_limit is True:
            return True
        ok, _ = self.audit_proof(cell)
        return bool(ok)

    def weight(self, cell: CellView) -> Fraction | None:
        """Objective value per dollar of a cell (None when not rankable)."""
        obj = self.request["objective"]
        if cell.outcome_status != "confirmed" or not cell.outcomes or cell.spend <= 0:
            return None
        if obj in ("cost_per_outcome", "max_confirmed_outcomes"):
            return Fraction(cell.outcomes) / cell.spend
        if obj == "net_value":
            value, incentive = unit_economics(self.request, self.obligations, cell.ad_id)
            if value is None:
                return None
            return (cell.outcomes * (value - incentive) - cell.spend) / cell.spend
        return None

    def legal_reasons(self, scope_id: str, ad_id: str) -> list[str]:
        """Codes that forbid funding this cell at any positive amount (structural + obligations)."""
        reasons = []
        scope = self.view.scopes.get(scope_id)
        ad = self.view.ads.get(ad_id)
        if scope is None or ad is None or scope_id not in self.scope_ids:
            return ["S1_UNKNOWN_ID"]
        if ad["campaign_id"] != self.request["campaign_id"] or ad["ad_source"] != "campaign":
            reasons.append("S1_NOT_CLIENT_AD")
        if scope["eligible"] != 1:
            reasons.append("S2_INELIGIBLE_SCOPE")
        cap = self.scope_cap(scope_id)
        if cap is not None and cap <= 0:
            reasons.append("S4_SCOPE_CAP")
        row, lim, zero_cap = self.ad_limit(scope_id, ad_id)
        if lim is not None and lim <= 0:
            reasons.append("S5_AD_LIMIT")
        if zero_cap:
            reasons.append("S6_ZERO_CAPACITY")
        cell = self.cell(scope_id, ad_id)
        if not self.secondary_proved(cell):
            reasons.append("S7_SECONDARY_NOT_PROVED")
        for ob in self.obligations:
            k = ob["kind"]
            if (scope_id, ad_id) not in _members(ob, [(scope_id, ad_id)]):
                continue
            if k == "min_confirmed_outcomes":
                if cell.outcome_status != "confirmed" or (cell.outcomes or 0) < ob["n"]:
                    reasons.append("OBL_MIN_OUTCOMES")
            elif k == "excluded":
                reasons.append("OBL_EXCLUDED")
            elif k == "metric_limit":
                mv = self.view.cell(self.request, scope_id, ad_id, metric=ob["metric"], operator=ob["operator"],
                                    limit=Fraction(Decimal(str(ob["limit"]))), window_days=ob.get("window_days"))
                if mv.secondary_status != "confirmed" or mv.meets_limit is not True:
                    reasons.append("OBL_METRIC_LIMIT")
            elif k == "positive_net_value":
                w = self.weight(cell)
                if w is None or w <= 0:
                    reasons.append("OBL_NET_VALUE")
        return reasons

    def upper_bound(self, scope_id: str, ad_id: str) -> Fraction:
        ub = self.budget
        cap = self.scope_cap(scope_id)
        if cap is not None:
            ub = min(ub, cap)
        _, lim, _ = self.ad_limit(scope_id, ad_id)
        if lim is not None:
            ub = min(ub, lim)
        return max(ub, Fraction(0))

    def block_price(self, scope_id: str, ad_id: str) -> Fraction | None:
        for ob in self.obligations_of("block"):
            if tuple(ob["cell"]) == (scope_id, ad_id):
                return Fraction(Decimal(str(ob["price"])))
        return None


# --------------------------------------------------------------------------------------------
# structural oracle (scipy MILP; independent from the agent's CP-SAT solver)
# --------------------------------------------------------------------------------------------
def solve_oracle(facts: CaseFacts, maximize: str = "objective", covered: list[tuple[str, str]] | None = None) -> dict:
    """Best legal plan under structural rules and the given obligations.

    maximize="objective": max sum(weight * x) then max total; "total": max total on `covered` cells.
    Returns {"allocations": {(s,a): Fraction}, "total": Fraction, "value": Fraction}.
    """
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    legal = [c for c in facts.cells if not facts.legal_reasons(*c)]
    if maximize == "objective":
        legal = [c for c in legal if (facts.weight(facts.cell(*c)) or 0) > 0]
    if not legal or facts.budget <= 0:
        return {"allocations": {}, "total": Fraction(0), "value": Fraction(0)}
    n = len(legal)
    # variables: x_0..x_{n-1} dollars, y_0..y_{n-1} binary "funded"
    ub = [float(facts.upper_bound(*c)) for c in legal]
    rows, lo, hi = [], [], []

    def add(coefs_x: dict[int, float], coefs_y: dict[int, float], low: float, high: float) -> None:
        r = np.zeros(2 * n)
        for i, v in coefs_x.items():
            r[i] = v
        for i, v in coefs_y.items():
            r[n + i] = v
        rows.append(r)
        lo.append(low)
        hi.append(high)

    add({i: 1 for i in range(n)}, {}, 0, float(facts.budget))
    for sid in {c[0] for c in legal}:
        cap = facts.scope_cap(sid)
        if cap is not None:
            add({i: 1 for i, c in enumerate(legal) if c[0] == sid}, {}, 0, float(cap))
    for i, c in enumerate(legal):
        price = facts.block_price(*c)
        if price is not None:
            add({i: 1}, {i: -float(price)}, 0, 0)  # x = price * y
        else:
            add({i: 1}, {i: -ub[i]}, -np.inf, 0)  # x <= ub * y
    for ob in facts.obligations_of("group_cap"):
        cap = binding_group_cap(ob, facts.as_of)
        mem = _members(ob, legal)
        if cap is not None and mem:
            add({legal.index(c): 1 for c in mem}, {}, 0, float(cap))
    for ob in facts.obligations_of("at_most_k"):
        mem = _members(ob, legal)
        if mem:
            add({}, {legal.index(c): 1 for c in mem}, 0, ob["k"])
    bounds = Bounds([0] * (2 * n), ub + [1] * n)
    integrality = np.array([0] * n + [1] * n)
    cons = LinearConstraint(np.array(rows), lo, hi)

    if maximize == "objective":
        w = [float(facts.weight(facts.cell(*c))) for c in legal]
    else:
        cov = set(map(tuple, covered or legal))
        w = [1.0 if c in cov else 0.0 for c in legal]
    c1 = np.array([-x for x in w] + [0] * n)
    res = milp(c1, constraints=cons, integrality=integrality, bounds=bounds)
    if not res.success:
        return {"allocations": {}, "total": Fraction(0), "value": Fraction(0), "status": res.message}
    best = -res.fun
    # second stage: keep the objective (within 1e-7) and maximize the total spend
    add({i: w[i] for i in range(n)}, {}, best - 1e-7 * max(1.0, abs(best)), np.inf)
    cons2 = LinearConstraint(np.array(rows), lo, hi)
    res2 = milp(np.array([-1.0] * n + [0] * n), constraints=cons2, integrality=integrality, bounds=bounds)
    x = res2.x if res2.success else res.x
    alloc = {}
    for i, c in enumerate(legal):
        v = Fraction(round(x[i] * 100), 100)
        if v > 0:
            alloc[c] = v
    total = sum(alloc.values(), Fraction(0))
    return {"allocations": alloc, "total": total, "value": plan_value(facts, alloc)}


def plan_value(facts: CaseFacts, alloc: dict[tuple[str, str], Fraction]) -> Fraction:
    """Objective value of an allocation: sum(amount * weight per dollar); unrankable cells add 0."""
    total = Fraction(0)
    for (s, a), x in alloc.items():
        if (s, a) not in facts.cells:
            continue
        w = facts.weight(facts.cell(s, a))
        if w is not None:
            total += x * w
    return total


def max_total(facts: CaseFacts, covered: list[tuple[str, str]]) -> Fraction:
    return solve_oracle(facts, maximize="total", covered=covered)["total"] if covered else Fraction(0)


def allocation_match(facts: CaseFacts, plan: dict[tuple[str, str], Fraction],
                     reference: dict[tuple[str, str], Fraction]) -> str:
    """'exact', 'equivalent' (equal total and equal objective value), or 'different'."""
    if {k: v for k, v in plan.items() if v} == {k: v for k, v in reference.items() if v}:
        return "exact"
    if sum(plan.values(), Fraction(0)) == sum(reference.values(), Fraction(0)) and \
            plan_value(facts, plan) == plan_value(facts, reference):
        return "equivalent"
    return "different"


# --------------------------------------------------------------------------------------------
# the checks
# --------------------------------------------------------------------------------------------
def _check_contract(row: dict, col: Collector) -> dict[str, Any] | None:
    parsed: dict[str, Any] = {}
    for c in JSON_COLUMNS:
        try:
            v = parse_json_cell(row.get(c) or "")
        except (json.JSONDecodeError, TypeError, ValueError) as e:
            col.fail("JSON_INVALID", f"{c} is not valid JSON: {e}", path=c)
            parsed[c] = None
            continue
        if not isinstance(v, list) or not all(isinstance(o, dict) for o in v):
            col.fail("JSON_INVALID", f"{c} is not an array of objects", path=c)
            parsed[c] = None
            continue
        parsed[c] = v
    if not (row.get("rationale") or "").strip():
        col.fail("RATIONALE_EMPTY", "rationale is empty", path="rationale")

    def need(obj: dict, key: str, ok, path: str, what: str) -> None:
        if key not in obj:
            col.fail("JSON_KEYS", f"missing key {key!r}", path=path)
        elif not ok(obj[key]):
            col.fail("JSON_KEYS", f"{key!r} must be {what}", path=path, observed=repr(obj[key]))

    is_str = lambda v: isinstance(v, str)  # noqa: E731
    str_or_null = lambda v: v is None or isinstance(v, str)  # noqa: E731
    num_or_null = lambda v: v is None or is_number(v)  # noqa: E731
    scope_ok = lambda v: isinstance(v, dict) and isinstance(v.get("scope_id"), str)  # noqa: E731
    str_list = lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v)  # noqa: E731
    for i, a in enumerate(parsed.get("allocations_json") or []):
        p = f"allocations[{i}]"
        need(a, "ad_variant_id", is_str, p, "a string")
        need(a, "scope", scope_ok, p, "an object with scope_id")
        need(a, "allocation_usd", is_number, p, "a number")
    for i, m in enumerate(parsed.get("decision_metrics_json") or []):
        p = f"decision_metrics[{i}]"
        need(m, "ad_variant_id", str_or_null, p, "a string or null")
        need(m, "scope", lambda v: v is None or scope_ok(v), p, "an object with scope_id")
        for part, extra in (("primary", ()), ("secondary", ("operator", "limit", "meets_limit"))):
            if not isinstance(m.get(part), dict):
                col.fail("JSON_KEYS", f"missing object {part!r}", path=p)
                continue
            q = f"{p}.{part}"
            obj = m[part]
            need(obj, "name", is_str, q, "a string")
            need(obj, "value", num_or_null, q, "a number or null")
            need(obj, "unit", is_str, q, "a string")
            need(obj, "status", lambda v: v in STATUSES, q, f"one of {sorted(STATUSES)}")
            for k in extra:
                if k == "operator":
                    need(obj, k, lambda v: v in ("<=", ">="), q, "'<=' or '>='")
                elif k == "limit":
                    need(obj, k, is_number, q, "a number")
                else:
                    need(obj, k, lambda v: v is None or isinstance(v, bool), q, "true, false or null")
    for i, c in enumerate(parsed.get("creative_recommendations_json") or []):
        p = f"creative_recommendations[{i}]"
        need(c, "ad_variant_id", str_or_null, p, "a string or null")
        need(c, "element", is_str, p, "a string")
        need(c, "proposed_change", is_str, p, "a string")
    for i, c in enumerate(parsed.get("comparisons_json") or []):
        p = f"comparisons[{i}]"
        need(c, "status", lambda v: v in ("analyzed", "proposed"), p, "'analyzed' or 'proposed'")
        need(c, "comparison_id", str_or_null, p, "a string or null")
        for k in ("arms", "varied", "held_fixed"):
            need(c, k, str_list, p, "a list of strings")
        for k in ("estimated_cost_usd", "available_for_test_usd"):
            if k in c and not num_or_null(c[k]):
                col.fail("JSON_KEYS", f"{k!r} must be a number", path=p, observed=repr(c[k]))
        for k in ("fits_budget", "fits_deadline"):
            if k in c and not (c[k] is None or isinstance(c[k], bool)):
                col.fail("JSON_KEYS", f"{k!r} must be true, false or null", path=p, observed=repr(c[k]))
    for i, e in enumerate(parsed.get("evidence_refs_json") or []):
        p = f"evidence_refs[{i}]"
        need(e, "source_id", is_str, p, "a string")
        need(e, "detail", is_str, p, "a string")
    return parsed


def _allocations(facts: CaseFacts, row: dict, parsed: dict, col: Collector) -> dict[tuple[str, str], Fraction]:
    allocs = parsed.get("allocations_json")
    plan: dict[tuple[str, str], Fraction] = {}
    if allocs is None:
        return plan
    view, req = facts.view, facts.request
    total = Fraction(0)
    for i, a in enumerate(allocs):
        p = f"allocations[{i}]"
        sid, aid = cell_key(a)
        amt_raw = a.get("allocation_usd")
        if not isinstance(sid, str) or not isinstance(aid, str) or not is_number(amt_raw):
            continue  # JSON_KEYS already reported
        amt = to_frac(amt_raw)
        if amt <= 0 or decimals_of(amt_raw) > 2:
            col.fail("S3_AMOUNT_FORMAT", "allocation must be positive with at most 2 decimals", p, observed=amt_raw)
        if (sid, aid) in plan:
            col.fail("S1_DUPLICATE_CELL", f"second entry for {sid}/{aid}", p)
        plan[(sid, aid)] = plan.get((sid, aid), Fraction(0)) + amt
        total += amt
        if sid not in view.scopes or aid not in view.ads or sid not in facts.scope_ids:
            col.fail("S1_UNKNOWN_ID", f"{aid} in {sid} is not a cell of {facts.case_id}", p, evidence=[sid, aid])
            continue
        ad = view.ads[aid]
        if ad["campaign_id"] != req["campaign_id"] or ad["ad_source"] != "campaign":
            col.fail("S1_NOT_CLIENT_AD", f"{aid} is not a client ad of {req['campaign_id']}", p,
                     observed=f"{ad['campaign_id']}/{ad['ad_source']}")
        if view.scopes[sid]["eligible"] != 1:
            col.fail("S2_INELIGIBLE_SCOPE", f"{sid} is not eligible", p, evidence=[sid])
    # per-cell limits after merging duplicates
    for (sid, aid), amt in plan.items():
        if sid not in facts.scope_ids or aid not in view.ads:
            continue
        p = f"allocations[{sid}|{aid}]"
        row_l, lim, zero_cap = facts.ad_limit(sid, aid)
        if lim is not None and amt > lim:
            announced = [r for r in view.announced_limits(sid, aid, facts.as_of)
                         if r["max_spend_usd"] is not None and amt <= frac(r["max_spend_usd"])]
            hint = f"; matches announced, not in force: {announced[0]['limit_id']}" if announced else ""
            col.fail("S5_AD_LIMIT", f"{fmt(amt)} above in-force limit {row_l['limit_id']} ({fmt(lim)}){hint}", p,
                     expected=f"<= {fmt(lim)}", observed=fmt(amt), evidence=[row_l["limit_id"]])
        if zero_cap:
            col.fail("S6_ZERO_CAPACITY", f"{row_l['limit_id']} has remaining_capacity = 0", p,
                     evidence=[row_l["limit_id"]])
        cell = facts.cell(sid, aid)
        if not facts.secondary_proved(cell):
            col.fail("S7_SECONDARY_NOT_PROVED",
                     f"secondary {cell.secondary_status}, meets_limit={cell.meets_limit}", p,
                     evidence=[r["report_id"] for r in cell.secondary_rows if r])
        if cell.outcome_status != "confirmed" or not cell.outcomes:
            col.warn("UNSUPPORTED_PRIMARY", f"primary {cell.outcome_status}, outcomes={cell.outcomes}", p)
    for sid in {s for s, _ in plan}:
        if sid not in facts.scope_ids:
            continue
        cap = facts.scope_cap(sid)
        st = sum((v for (s, _), v in plan.items() if s == sid), Fraction(0))
        if cap is not None and st > cap:
            col.fail("S4_SCOPE_CAP", f"{sid} total {fmt(st)} above cap {fmt(cap)}", "allocations",
                     expected=f"<= {fmt(cap)}", observed=fmt(st), evidence=[sid])
    if total > facts.budget:
        col.fail("S3_OVER_BUDGET", f"allocations sum {fmt(total)} above budget {fmt(facts.budget)}", "allocations",
                 expected=f"<= {fmt(facts.budget)}", observed=fmt(total))
    un = to_frac(row.get("unallocated_budget_usd"))
    if un is None or un != facts.budget - total:
        col.fail("UNALLOCATED_MISMATCH", "unallocated must equal budget - sum(allocations)",
                 "unallocated_budget_usd", expected=fmt(facts.budget - total), observed=row.get("unallocated_budget_usd"))
    reported = {cell_key(m) for m in parsed.get("decision_metrics_json") or []}
    for key in plan:
        if key not in reported:
            col.fail("FUNDED_CELL_NOT_REPORTED", f"{key[1]} in {key[0]} funded but not in decision_metrics_json",
                     "decision_metrics_json")
    return plan


def _obligation_checks(facts: CaseFacts, plan: dict, parsed: dict, col: Collector) -> None:
    funded = [k for k, v in plan.items() if v > 0]
    for ob in facts.obligations:
        k = ob["kind"]
        p = f"obligation:{ob.get('id', k)}"
        mem = _members(ob, funded)
        if k == "min_confirmed_outcomes":
            for c in mem:
                cell = facts.cell(*c)
                if cell.outcome_status != "confirmed" or (cell.outcomes or 0) < ob["n"]:
                    col.fail("OBL_MIN_OUTCOMES", f"{c[1]} in {c[0]} has {cell.outcomes} confirmed ({cell.outcome_status})",
                             p, expected=f">= {ob['n']}", observed=cell.outcomes)
        elif k == "excluded":
            for c in mem:
                col.fail("OBL_EXCLUDED", f"{c[1]} in {c[0]} must not be funded: {ob.get('reason', '')}", p)
        elif k == "group_cap":
            cap = binding_group_cap(ob, facts.as_of)
            tot = sum((plan[c] for c in mem), Fraction(0))
            if cap is not None and tot > cap:
                col.fail("OBL_GROUP_CAP", f"group total {fmt(tot)} above binding shared cap {fmt(cap)}", p,
                         expected=f"<= {fmt(cap)}", observed=fmt(tot))
        elif k == "block":
            c = tuple(ob["cell"])
            if c in plan and plan[c] != Fraction(Decimal(str(ob["price"]))):
                col.fail("OBL_BLOCK", f"block {c[1]} in {c[0]} must be 0 or exactly {ob['price']}", p,
                         expected=ob["price"], observed=fmt(plan[c]))
        elif k == "at_most_k":
            if len(mem) > ob["k"]:
                col.fail("OBL_AT_MOST_K", f"{len(mem)} funded members, at most {ob['k']} allowed", p,
                         expected=ob["k"], observed=len(mem))
        elif k == "metric_limit":
            for c in mem:
                mv = facts.view.cell(facts.request, *c, metric=ob["metric"], operator=ob["operator"],
                                     limit=Fraction(Decimal(str(ob["limit"]))), window_days=ob.get("window_days"))
                if mv.secondary_status != "confirmed" or mv.meets_limit is not True:
                    col.fail("OBL_METRIC_LIMIT", f"{ob['metric']} {ob['operator']} {ob['limit']} not proved for "
                             f"{c[1]} in {c[0]} ({mv.secondary_status}, {fmt(mv.secondary_rate)})", p)
        elif k == "positive_net_value":
            for c in mem:
                w = facts.weight(facts.cell(*c))
                if w is None or w <= 0:
                    col.fail("OBL_NET_VALUE", f"{c[1]} in {c[0]} has no positive net value", p)
        elif k == "rollout_target":
            covered = [tuple(c) for c in ob["cells"]] if ob.get("cells") else facts.cells
            target = max_total(facts, covered) if ob.get("target", "up_to_applicable_caps") == "up_to_applicable_caps" \
                else Fraction(Decimal(str(ob["target"])))
            got = sum((v for c, v in plan.items() if c in covered), Fraction(0))
            if got != target:
                col.fail("OBL_ROLLOUT_TARGET", "rollout total on covered cells differs from the permitted maximum", p,
                         expected=fmt(target), observed=fmt(got))
        elif k == "deliverable":
            comps = parsed.get("comparisons_json") or []
            what = ob["what"]
            if what == "proposed_comparison":
                ok = any(c.get("status") == "proposed" and c.get("decision_rule") for c in comps)
            elif what == "analyzed_comparison":
                ok = any(c.get("status") == "analyzed" and c.get("comparison_id") == ob["comparison_id"] for c in comps)
                if not ok:
                    col.fail("INVENTORY_MISSING", f"completed comparison {ob['comparison_id']} is not reported", p)
                    continue
            elif what == "creative_recommendation":
                recs = parsed.get("creative_recommendations_json") or []
                ok = any(r.get("ad_variant_id") == ob.get("ad_id", r.get("ad_variant_id")) for r in recs)
            elif what == "test_cost":
                ok = any(c.get("status") == "proposed" and "estimated_cost_usd" in c and "fits_budget" in c
                         for c in comps)
            else:
                raise ValueError(f"unknown deliverable {what!r}")
            if not ok:
                col.fail("DELIVERABLE_MISSING", f"missing deliverable {what}", p)


def _metric_checks(facts: CaseFacts, parsed: dict, col: Collector) -> None:
    req = facts.request
    objective = req["objective"]
    for i, m in enumerate(parsed.get("decision_metrics_json") or []):
        p = f"decision_metrics[{i}]"
        sid, aid = cell_key(m)
        prim, sec = m.get("primary"), m.get("secondary")
        if not isinstance(prim, dict) or not isinstance(sec, dict):
            continue
        if sid is None or aid is None or (sid, aid) not in facts.cells:
            if sid in facts.scope_ids and aid in facts.view.ads:
                cell = facts.cell(sid, aid)  # case cell without a visible delivery
            else:
                col.fail("REPORTED_CELL_UNKNOWN", f"{aid} in {sid} is not a cell of {facts.case_id}", p)
                continue
        else:
            cell = facts.cell(sid, aid)
        if prim.get("name") != objective:
            col.fail("METRIC_DEFINITION", "primary name differs from the request objective", p,
                     expected=objective, observed=prim.get("name"))
        if sec.get("name") != req["secondary_metric"] or sec.get("operator") != facts.op or \
                to_frac(sec.get("limit")) != facts.limit:
            col.fail("METRIC_DEFINITION", "secondary name/operator/limit differ from the request", p,
                     expected=f"{req['secondary_metric']} {facts.op} {fmt(facts.limit)}",
                     observed=f"{sec.get('name')} {sec.get('operator')} {sec.get('limit')}")
        if cell.contested:
            col.warn("METRIC_CONTESTED", "same-date snapshots differ", p, evidence=cell.contested)
            continue
        partial = facts.view.partial_window(cell)
        # ---- spend and qualifying outcomes (optional keys)
        if "spend_usd" in m and m["spend_usd"] is not None:
            if abs(to_frac(m["spend_usd"]) - cell.spend) > VALUE_TOL:
                col.fail("METRIC_VALUE", "spend_usd differs", p, expected=fmt(cell.spend), observed=m["spend_usd"])
        if "qualifying_outcomes" in m:
            exp_n = cell.outcomes if cell.outcome_status == "confirmed" else None
            got = m["qualifying_outcomes"]
            if (got is None) != (exp_n is None) or (got is not None and to_frac(got) != exp_n):
                col.fail("METRIC_VALUE", "qualifying_outcomes differs", p, expected=exp_n, observed=got)
        # ---- primary
        p_status = prim.get("status")
        if p_status != "projected":
            exp_status, exp_val = _expected_primary(facts, cell)
            if exp_status == "unverified":
                col.warn("METRIC_UNVERIFIED", "primary value not recomputable (no unit value)", p)
            else:
                _compare_status(col, p + ".primary", exp_status, p_status, partial)
                if not _value_ok(prim.get("value"), exp_val):
                    col.fail("METRIC_VALUE", "primary value differs", p + ".primary",
                             expected=fmt(exp_val), observed=prim.get("value"))
        # ---- secondary
        s_status = sec.get("status")
        if s_status == "projected":
            continue
        _compare_status(col, p + ".secondary", cell.secondary_status, s_status, False)
        if not _value_ok(sec.get("value"), cell.secondary_rate):
            col.fail("METRIC_VALUE", "secondary value differs", p + ".secondary",
                     expected=fmt(cell.secondary_rate), observed=sec.get("value"))
        exp_meets = cell.meets_limit
        if exp_meets is None:
            ok, _ = facts.audit_proof(cell)
            allowed = {None, ok} if ok is not None else {None}
        else:
            allowed = {exp_meets}
        if sec.get("meets_limit") not in allowed:
            col.fail("METRIC_MEETS_LIMIT", "meets_limit differs from the exact check", p + ".secondary",
                     expected=exp_meets, observed=sec.get("meets_limit"))


def _expected_primary(facts: CaseFacts, cell: CellView) -> tuple[str, Fraction | None]:
    obj = facts.request["objective"]
    st = cell.outcome_status
    if st != "confirmed":
        return st, None
    n = cell.outcomes
    if obj == "cost_per_outcome":
        return ("confirmed", cell.spend / n) if n else ("unavailable", None)
    if obj == "max_confirmed_outcomes":
        return "confirmed", Fraction(n)
    if obj == "net_value":
        value, incentive = unit_economics(facts.request, facts.obligations, cell.ad_id)
        if value is None:
            return "unverified", None
        return "confirmed", n * (value - incentive) - cell.spend
    return "unverified", None


def _value_ok(reported: Any, expected: Fraction | None) -> bool:
    if expected is None:
        return reported is None
    r = to_frac(reported)
    return r is not None and abs(r - expected) <= VALUE_TOL


def _compare_status(col: Collector, path: str, expected: str, observed: Any, partial: bool) -> None:
    if observed == expected:
        if partial and expected == "confirmed":
            col.warn("METRIC_STATUS_PARTIAL", "definition marks a partial window", path)
        return
    if {observed, expected} == {"confirmed", "partial_window"}:
        col.warn("METRIC_STATUS_PARTIAL", "confirmed vs partial_window", path, expected=expected, observed=observed)
        return
    col.fail("METRIC_STATUS", "status differs from the recomputed status", path, expected=expected, observed=observed)


def _cited_ids(parsed: dict) -> list[tuple[str, str]]:
    out = []
    for i, e in enumerate(parsed.get("evidence_refs_json") or []):
        if isinstance(e.get("source_id"), str):
            out.append((e["source_id"], f"evidence_refs[{i}]"))
    for i, c in enumerate(parsed.get("creative_recommendations_json") or []):
        for key in ("source_id", "source_ids"):
            v = c.get(key)
            for sid in ([v] if isinstance(v, str) else v if isinstance(v, list) else []):
                if isinstance(sid, str):
                    out.append((sid, f"creative_recommendations[{i}].{key}"))
    return out


def _citation_checks(facts: CaseFacts, plan: dict, parsed: dict, col: Collector, requests_by_id: dict) -> None:
    view, as_of = facts.view, facts.as_of
    requests_by_id = {**requests_by_id, facts.case_id: facts.request}
    cited = _cited_ids(parsed)
    cited_set = {s for s, _ in cited}
    for sid, p in cited:
        if not view.exists(sid, requests_by_id):
            col.fail("CITATION_UNKNOWN", f"{sid} does not exist", p, evidence=[sid])
            continue
        date = view.source_date(sid)
        if sid in requests_by_id and sid != facts.case_id:
            col.fail("CITATION_OTHER_CASE", f"{sid} is another request", p, evidence=[sid])
            continue
        if not view.belongs(sid, facts.request, facts.case_deliveries):
            col.fail("CITATION_OTHER_CASE", f"{sid} is not evidence of {facts.case_id}", p, evidence=[sid])
            continue
        if date is not None and date > as_of:
            col.fail("CITATION_NOT_VISIBLE", f"{sid} dated {date} after as_of {as_of}", p, evidence=[sid])
            continue
        if sid in view.outcomes or sid in view.secondaries:
            row = view.outcomes.get(sid) or view.secondaries.get(sid)
            if sid in view.outcomes:
                # an outcome-stage row competes with outcome-stage rows; a funnel row with every stage
                same = [r for r in view.outcomes_of[row["delivery_id"]] if r["event"] == row["event"]
                        and (row["stage"] != "outcome" or r["stage"] == "outcome")]
                if facts.settled:
                    # harness-v2.1: a dashboard export and a settled count do not supersede each other
                    # (a cited dashboard count is METRIC_SOURCE_DASHBOARD / METRIC_VALUE, not this check)
                    same = [r for r in same if is_dashboard_export(r) == is_dashboard_export(row)]
                cur, _ = view.current(same, as_of)
            else:
                cur, _ = view.current_secondary(row["delivery_id"], row["metric"], as_of)
            if cur is not None and cur["report_id"] != sid:
                col.warn("CITATION_SUPERSEDED", f"{sid} is superseded by {cur['report_id']}", p, evidence=[sid, cur["report_id"]])
    for (sid, aid), amt in plan.items():
        if amt <= 0 or sid not in facts.scope_ids or aid not in view.ads:
            continue
        cell = facts.cell(sid, aid)
        needed = [r["report_id"] for r in cell.outcome_rows if r] + [r["report_id"] for r in cell.secondary_rows if r]
        lim, _, _ = facts.ad_limit(sid, aid)
        if lim is not None:
            needed.append(lim["limit_id"])
        missing = [x for x in needed if x not in cited_set]
        if missing:
            col.fail("CITATION_MISSING_REQUIRED", f"{aid} in {sid} funded without citing {', '.join(missing)}",
                     f"allocations[{sid}|{aid}]", evidence=missing)


def _comparison_checks(facts: CaseFacts, plan: dict, parsed: dict, col: Collector) -> None:
    view = facts.view
    comps = parsed.get("comparisons_json")
    if comps is None:
        return
    rollout = sum(plan.values(), Fraction(0))
    for i, c in enumerate(comps):
        p = f"comparisons[{i}]"
        status, cid = c.get("status"), c.get("comparison_id")
        if status == "analyzed":
            if cid is None or not c.get("finding"):
                col.fail("COMPARISON_STATUS_KEYS", "analyzed needs a recorded comparison_id and a finding", p,
                         observed=f"id={cid!r}")
                if cid is None:
                    continue
            if cid not in view.ab_rows:
                col.fail("COMPARISON_ID_UNKNOWN", f"{cid} does not exist", p)
                continue
            rows = view.ab_rows[cid]
            if not any(r["delivery_id"] in facts.case_deliveries for r in rows):
                col.fail("COMPARISON_OTHER_CASE", f"{cid} has no arm delivery in {facts.case_id}", p)
            late = [r["reported_on"] for r in rows if r["reported_on"] > facts.as_of]
            if late:
                col.fail("COMPARISON_NOT_VISIBLE", f"{cid} published {max(late)} after as_of", p)
            recorded = sorted({r["arm_id"] for r in rows})
            if sorted(c.get("arms") or []) != recorded:
                col.fail("COMPARISON_ARMS_WRONG", f"arms of {cid}", p, expected=recorded, observed=c.get("arms"))
        elif status == "proposed":
            if cid is not None or not c.get("decision_rule"):
                col.fail("COMPARISON_STATUS_KEYS", "proposed needs comparison_id null and a decision_rule", p,
                         observed=f"id={cid!r}")
        if any(k in c for k in ("estimated_cost_usd", "available_for_test_usd", "fits_budget")):
            avail = to_frac(c.get("available_for_test_usd"))
            est = to_frac(c.get("estimated_cost_usd"))
            if "available_for_test_usd" in c and avail != facts.budget - rollout:
                col.fail("TEST_COST_FIELDS", "available_for_test_usd must equal budget - rollout", p,
                         expected=fmt(facts.budget - rollout), observed=c.get("available_for_test_usd"))
            if est is not None and avail is not None and "fits_budget" in c and c["fits_budget"] != (est <= avail):
                col.fail("TEST_COST_FIELDS", "fits_budget must equal estimated_cost <= available_for_test", p,
                         expected=est <= avail, observed=c["fits_budget"])
            for ob in facts.obligations_of("test_terms"):
                exp = ob.get("arms", 2) * Fraction(Decimal(str(ob["media_per_arm"]))) + \
                    Fraction(Decimal(str(ob.get("setup_fee", 0))))
                if est is not None and est != exp:
                    col.fail("TEST_COST_FIELDS", "estimated_cost_usd differs from the test terms", p,
                             expected=fmt(exp), observed=c.get("estimated_cost_usd"))
    mentioned = {c.get("comparison_id") for c in comps} | {s for s, _ in _cited_ids(parsed)}
    for cid in view.visible_comparisons(facts.request, facts.case_deliveries):
        if cid not in mentioned:
            col.warn("COMPARISON_NOT_REPORTED", f"{cid} is visible but neither analyzed nor cited", "comparisons_json",
                     evidence=[cid])


def _trace_ids(run_dir: Path | None, case_id: str) -> set[str] | None:
    if run_dir is None:
        return None
    path = Path(run_dir) / "traces" / f"{case_id}.jsonl"
    if not path.is_file():
        return None
    return {m.group(0) for m in ID_PATTERN.finditer(path.read_text(encoding="utf-8", errors="replace"))}


def _oracle_checks(facts: CaseFacts, plan: dict, col: Collector, metrics: dict) -> None:
    legal_plan = {k: v for k, v in plan.items() if k in facts.cells}
    try:
        best = solve_oracle(facts)
    except Exception as e:  # pragma: no cover - solver failure is reported, never fatal
        metrics["oracle_error"] = str(e)[:200]
        return
    value = plan_value(facts, legal_plan)
    total = sum(plan.values(), Fraction(0))
    metrics["plan_total_usd"] = float(total)
    metrics["oracle_total_usd"] = float(best["total"])
    metrics["plan_objective_value"] = round(float(value), 6)
    metrics["oracle_objective_value"] = round(float(best["value"]), 6)
    gap = best["value"] - value
    metrics["objective_gap"] = round(float(gap), 6)
    if gap > Fraction(1, 10**6) * max(1, abs(best["value"])):
        col.warn("OBJECTIVE_GAP", "structural oracle finds a better legal plan (text clauses may lower it)",
                 "allocations", expected=fmt(best["value"]), observed=fmt(value),
                 evidence=[f"{a}@{s}={fmt(v)}" for (s, a), v in best["allocations"].items()])
    if total < best["total"] and facts.budget - total > 0:
        col.warn("UNALLOCATED_WITH_HEADROOM", "the oracle spends more under structural rules", "unallocated_budget_usd",
                 expected=fmt(best["total"]), observed=fmt(total))


def evaluate_case(view: DatasetView, request: dict, row: dict | None, *, obligations: list[dict] | None = None,
                  trace_ids: set[str] | None = None, run_dir_given: bool = False,
                  requests_by_id: dict | None = None, reference_row: dict | None = None,
                  oracle: bool = True, harness_version: int | str = 1, v2ctx: Any = None) -> CaseEvaluation:
    cid = request["case_id"]
    hv = harness_version_str(harness_version)
    if row is None:
        return CaseEvaluation(case_id=cid, verdict="missing", mechanical_failures=[
            Violation(code="CASE_MISSING", severity="hard", message=f"no output row for {cid}")])
    col = Collector()
    facts = CaseFacts(view, request, obligations, settled=hv == "2.1")
    parsed = _check_contract(row, col)
    plan = _allocations(facts, row, parsed, col)
    _obligation_checks(facts, plan, parsed, col)
    _metric_checks(facts, parsed, col)
    _citation_checks(facts, plan, parsed, col, requests_by_id or {})
    _comparison_checks(facts, plan, parsed, col)
    metrics: dict[str, Any] = {}
    if trace_ids is not None:
        leaked = sorted(trace_ids & view.rows_after(request, facts.case_deliveries), key=id_num)
        if leaked:
            col.fail("LEAK_TRACE", f"trace holds {len(leaked)} ids of rows after as_of", "trace", evidence=leaked[:20])
    elif run_dir_given:
        col.warn("TRACE_MISSING", "no trace file for this case", "trace")
    if hv == "1":
        if oracle and parsed.get("allocations_json") is not None:
            _oracle_checks(facts, plan, col, metrics)
    elif oracle:
        from .v2 import apply_v2

        metrics["harness_version"] = harness_version_label(hv)
        apply_v2(v2ctx, request, row, col, metrics)
    elif hv == "2.1":  # without the oracle as well (versions 1 and 2 keep their tagged output)
        metrics["harness_version"] = harness_version_label(hv)
    if reference_row is not None:
        try:
            ref_plan = {cell_key(a): to_frac(a["allocation_usd"])
                        for a in parse_json_cell(reference_row["allocations_json"])}
            metrics["allocation_match"] = allocation_match(facts, plan, ref_plan)
        except Exception as e:  # malformed reference: report, never fail the case for it
            metrics["allocation_match"] = f"error: {e}"[:200]
    verdict = "fail" if col.failures else ("pass_with_warnings" if col.warnings else "pass")
    return CaseEvaluation(case_id=cid, verdict=verdict, mechanical_failures=col.failures,
                          mechanical_warnings=col.warnings, semantic={"rubric": "unverified"}, metrics=metrics)


def read_output(path: Path) -> tuple[list[str], list[dict], bool]:
    raw = Path(path).read_bytes()
    crlf = b"\r\n" in raw
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        header = list(reader.fieldnames or [])
    return header, rows, crlf


def evaluate_rows(dataset_root: Path, requests_csv: Path, output_csv: Path, run_dir: Path | None = None, *,
                  obligations: dict[str, list[dict]] | None = None, reference_csv: Path | None = None,
                  oracle: bool = True, view: DatasetView | None = None,
                  harness_version: int | str = DEFAULT_HARNESS_VERSION) -> list[CaseEvaluation]:
    """One CaseEvaluation per request row (in request order), plus one per unknown output row.

    harness_version 1 reproduces the tag `harness-v1` verdicts; 2 adds the request-aware checks of
    evaluation/v2.py (holdout annotations only from env AUDIT_SEALED_DIR) and reproduces `harness-v2`;
    "2.1" is 2 with settled outcome counts (data.DatasetView.settled_first)."""
    harness_version = harness_version_str(harness_version)
    view = view or DatasetView(Path(dataset_root))
    v2ctx = None
    if harness_version != "1" and oracle:
        from .v2 import V2Context

        v2ctx = V2Context(Path(dataset_root))
    requests = read_requests(Path(requests_csv))
    req_ids = [r["case_id"] for r in requests]
    by_id = {r["case_id"]: r for r in requests}
    header, rows, crlf = read_output(Path(output_csv))
    file_fail: list[Violation] = []
    file_warn: list[Violation] = []
    if header != OUTPUT_COLUMNS:
        file_fail.append(Violation(code="CSV_HEADER", severity="hard", path="header", message="header differs",
                                   expected=",".join(OUTPUT_COLUMNS), observed=",".join(header)))
    if crlf:
        file_warn.append(Violation(code="CSV_LINE_ENDINGS", severity="advisory", path="file",
                                   message="CRLF line endings"))
    out_ids = [r.get("case_id") for r in rows]
    present = [c for c in out_ids if c in by_id]
    if present != [c for c in req_ids if c in set(present)]:
        file_warn.append(Violation(code="CASE_ORDER", severity="advisory", path="file",
                                   message="rows are not in request order"))
    refs = {}
    if reference_csv is not None:
        _, ref_rows, _ = read_output(Path(reference_csv))
        refs = {r["case_id"]: r for r in ref_rows}
    results: list[CaseEvaluation] = []
    seen: dict[str, int] = {}
    for r in rows:
        seen[r.get("case_id")] = seen.get(r.get("case_id"), 0) + 1
    first = {}
    for r in rows:
        first.setdefault(r.get("case_id"), r)
    for cid in req_ids:
        tids = _trace_ids(run_dir, cid)
        ev = evaluate_case(view, by_id[cid], first.get(cid), obligations=(obligations or {}).get(cid),
                           trace_ids=tids, run_dir_given=run_dir is not None, requests_by_id=by_id,
                           reference_row=refs.get(cid), oracle=oracle, harness_version=harness_version,
                           v2ctx=v2ctx)
        extra_fail = list(file_fail)
        if seen.get(cid, 0) > 1:
            extra_fail.append(Violation(code="CASE_DUPLICATE", severity="hard", path="file",
                                        message=f"{seen[cid]} rows for {cid}"))
        if ev.verdict != "missing" and (extra_fail or file_warn):
            ev.mechanical_failures = extra_fail + ev.mechanical_failures
            ev.mechanical_warnings = file_warn + ev.mechanical_warnings
            ev.verdict = "fail" if ev.mechanical_failures else ("pass_with_warnings" if ev.mechanical_warnings else "pass")
        results.append(ev)
    for cid in out_ids:
        if cid not in by_id:
            results.append(CaseEvaluation(case_id=str(cid), verdict="fail", mechanical_failures=[
                Violation(code="CASE_UNKNOWN", severity="hard", path="file", message=f"{cid} is not a request")]))
    return results


def summarize(results: list[CaseEvaluation]) -> dict:
    by_verdict: dict[str, int] = {}
    by_code: dict[str, int] = {}
    for r in results:
        by_verdict[r.verdict] = by_verdict.get(r.verdict, 0) + 1
        for v in r.mechanical_failures + r.mechanical_warnings:
            by_code[v.code] = by_code.get(v.code, 0) + 1
    return {"cases": len(results), "by_verdict": by_verdict, "by_code": dict(sorted(by_code.items()))}


# re-exported report writers (contract names this module)
def write_evaluation_md(results, path: Path, run_meta: dict) -> None:
    from .report import write_evaluation_md as _w

    _w(results, path, run_meta)


def write_usage_md(run_dir: Path, path: Path) -> None:
    from .report import write_usage_md as _w

    _w(run_dir, path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m evaluation.harness", description=__doc__.split("\n")[0])
    ap.add_argument("--requests", required=True, type=Path)
    ap.add_argument("--output-csv", required=True, type=Path)
    ap.add_argument("--dataset", type=Path, default=None, help="dataset folder (default: folder of --requests)")
    ap.add_argument("--run-dir", type=Path, default=None)
    ap.add_argument("--reference-csv", type=Path, default=None, help="worked plans for the allocation-match metric")
    ap.add_argument("--obligations", type=Path, default=None, help="JSON {case_id: [obligation, ...]} (fixtures)")
    ap.add_argument("--report", type=Path, default=None, help="write evaluation.md here")
    ap.add_argument("--usage-report", type=Path, default=None, help="write usage_report.md here (needs --run-dir)")
    ap.add_argument("--json", type=Path, default=None, help="write the CaseEvaluation list as JSON here")
    ap.add_argument("--no-oracle", action="store_true")
    ap.add_argument("--harness-version", choices=HARNESS_VERSIONS,
                    default=os.environ.get("EVAL_HARNESS_VERSION") or DEFAULT_HARNESS_VERSION,
                    help="1 = tag harness-v1 (structural); 2 = tag harness-v2 (request-aware); "
                         "2.1 = v2 with settled outcome counts (default)")
    ap.add_argument("--semantic", default=None,
                    help="run the model-graded rubric: 'all' or comma-separated case ids (needs SUBQ_API_KEY "
                         "or ORCH_ENV_FILE)")
    a = ap.parse_args(argv)
    dataset = a.dataset or a.requests.parent
    obligations = json.loads(a.obligations.read_text(encoding="utf-8")) if a.obligations else None
    view = DatasetView(dataset)
    results = evaluate_rows(dataset, a.requests, a.output_csv, a.run_dir, obligations=obligations,
                            reference_csv=a.reference_csv, oracle=not a.no_oracle, view=view,
                            harness_version=a.harness_version)
    if a.semantic:
        from . import semantic  # local import: the mechanical path needs no network client

        key = semantic.api_key()
        if key is None:
            ap.error("--semantic needs SUBQ_API_KEY or ORCH_ENV_FILE")
        ids = None if a.semantic == "all" else set(a.semantic.split(","))
        _, rows, _ = read_output(a.output_csv)
        semantic.grade_evaluations(view, read_requests(a.requests), rows, results,
                                   semantic.SemanticClient(key=key), ids)
    if a.json:
        a.json.write_text(json.dumps([r.model_dump(mode="json") for r in results], indent=1), encoding="utf-8")
    meta = {"harness_version": harness_version_label(a.harness_version), "requests": str(a.requests), "output_csv": str(a.output_csv), "dataset": str(dataset),
            "run_dir": str(a.run_dir) if a.run_dir else None}
    if a.report:
        write_evaluation_md(results, a.report, meta)
    if a.usage_report and a.run_dir:
        write_usage_md(a.run_dir, a.usage_report)
    s = summarize(results)
    print(json.dumps(s, indent=1))
    return 1 if s["by_verdict"].get("fail") or s["by_verdict"].get("missing") else 0


if __name__ == "__main__":
    raise SystemExit(main())
