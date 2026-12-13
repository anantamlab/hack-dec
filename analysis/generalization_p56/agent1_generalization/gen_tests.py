"""Phase 5.6 Agent 1: offline generalization probes of the solver (hand-derived expectations).

Run from code/:  python ../analysis/generalization_p56/agent1_generalization/gen_tests.py
Writes results.json next to this file. No model calls, no dataset run, no sealed data.
"""
import json
import os
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

assert not os.environ.get("AUDIT_SEALED_DIR")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "code"))

from orchestrate.contracts import obligations as ob  # noqa: E402
from orchestrate.contracts.sandbox import OutcomeRow, SecondaryRow  # noqa: E402
from orchestrate.solver import analyse, solve  # noqa: E402
from tests.test_a_solver import SP, make_sb, reg  # noqa: E402

RESULTS = []


def rebuild(sb, **upd):
    d = sb.model_dump()
    d.update(upd)
    return type(sb).model_validate(d)


def alloc(r):
    return {f'{a["scope_id"]}|{a["ad_id"]}': float(a["allocation_usd"]) for a in r["allocations"] if a["allocation_usd"]}


def run(sb, objective="max_projected_outcomes", budget=None, obs=()):
    budget = budget if budget is not None else sb.request.budget_usd
    try:
        r = solve(sb, {}, list(obs), objective, Decimal(budget))
        return {"alloc": alloc(r), "excluded": r["excluded"], "total": float(r["total_usd"])}
    except Exception as e:  # record crashes as actual output
        return {"error": f"{type(e).__name__}: {e}"}


def check(cat, name, expected, actual, ok):
    RESULTS.append({"category": cat, "case": name, "expected": expected, "actual": actual, "pass": bool(ok) and "error" not in actual})


# ---------------------------------------------------------------- A. secondary limit boundary
for name, num, lim, op, legal in [
    ("A1 sec 10% vs <=10 (equal)", 1, 10, "<=", True),
    ("A2 sec 20% vs <=10", 2, 10, "<=", False),
    ("A3 sec 10% vs <=9.99", 1, "9.99", "<=", False),
    ("A4 sec 10% vs >=10 (equal)", 1, 10, ">=", True),
    ("A5 sec 10% vs >=10.01", 1, "10.01", ">=", False),
]:
    sb = make_sb([("s1", "a1", 10, 5, num, 10)], budget=10, limit_pct=lim, op=op)
    r = run(sb)
    check("secondary_limit", name, {"legal": legal}, r, ("s1|a1" in r.get("alloc", {})) == legal)

# A6 pending secondary, no audit -> must not be treated as proven (SECONDARY_PROOF_UNVERIFIED class)
sb = make_sb([("s1", "a1", 10, 5, None, 10)], budget=10)
r = run(sb)
check("secondary_limit", "A6 pending secondary unproven", {"legal": False},
      r, "s1|a1" not in r.get("alloc", {}))
# A7 pending secondary, audit for a different metric -> invalid
aud = dict(spans=SP, report_id="secondary-report_0", delivery_id="delivery_0", metric="other", denominator=10,
           unresolved=1, adjudicated=9, known_events=0)
r = run(sb, obs=reg(ob.BoundedAudit(**aud)))
check("secondary_limit", "A7 audit wrong metric", {"legal": False, "reason": "bounded_audit_invalid"},
      r, "s1|a1" not in r.get("alloc", {}) and str(r.get("excluded", {}).get("s1|a1", "")).startswith("bounded_audit_invalid"))
# A8 audit worst case exactly at limit: known 0 + 1 unresolved *1 = 1/10 = 10% <= 10 -> legal
r = run(sb, obs=reg(ob.BoundedAudit(**{**aud, "metric": "sec"})))
check("secondary_limit", "A8 audit worst case == limit", {"legal": True}, r, "s1|a1" in r.get("alloc", {}))
# A9 two-delivery cell: one confirmed, one pending without audit -> unproven
sb = make_sb([("s1", "a1", 5, 3, 0, 10), ("s1", "a1", 5, 3, None, 10)], budget=10)
r = run(sb)
check("secondary_limit", "A9 pooled cell, one delivery pending", {"legal": False}, r, "s1|a1" not in r.get("alloc", {}))

# ---------------------------------------------------------------- B. conflicting evidence (snapshots)
base = make_sb([("s1", "a1", 10, 5, 0, 10), ("s1", "a2", 10, 2, 0, 10)], budget=10)
b0 = run(base)
check("conflicting_evidence", "B0 base: best rate a1", {"alloc": {"s1|a1": 10.0}}, b0, b0.get("alloc") == {"s1|a1": 10.0})
# B1 superseded outcome row claims a2 had 50 outcomes -> must be ignored
sup = OutcomeRow(report_id="outcome-report_old", delivery_id="delivery_1", event="ev", stage="outcome", count=50,
                 reported_on=date(2026, 6, 2), settles_on=None, measurement_definition=None, snapshot="superseded")
r = run(rebuild(base, outcomes=[o.model_dump() for o in base.outcomes] + [sup.model_dump()]))
check("conflicting_evidence", "B1 superseded high count ignored", {"alloc": {"s1|a1": 10.0}}, r, r.get("alloc") == b0.get("alloc"))
# B2 superseded secondary row failing limit for a1 -> ignored (current row passes)
ssup = SecondaryRow(report_id="secondary-report_old", delivery_id="delivery_0", metric="sec", numerator=9, denominator=10,
                    window_days=7, reported_on=date(2026, 6, 2), settles_on=None, snapshot="superseded")
r = run(rebuild(base, secondaries=[s.model_dump() for s in base.secondaries] + [ssup.model_dump()]))
check("conflicting_evidence", "B2 superseded failing secondary ignored", {"alloc": {"s1|a1": 10.0}}, r, r.get("alloc") == b0.get("alloc"))
# B3 funnel-stage (dashboard-like) row with big count for a2 must not count as settled outcomes
fun = OutcomeRow(report_id="funnel-report", delivery_id="delivery_1", event="ev_click", stage="funnel", count=500,
                 reported_on=date(2026, 6, 5), settles_on=None, measurement_definition=None, snapshot="current")
r = run(rebuild(base, outcomes=[o.model_dump() for o in base.outcomes] + [fun.model_dump()]))
check("conflicting_evidence", "B3 funnel count not a settled outcome", {"alloc": {"s1|a1": 10.0}}, r, r.get("alloc") == b0.get("alloc"))
# B4 a1 outcomes pending (not settled) -> a1 has no confirmed rate; a2 gets budget
pend = make_sb([("s1", "a1", 10, None, 0, 10), ("s1", "a2", 10, 2, 0, 10)], budget=10)
r = run(pend)
check("conflicting_evidence", "B4 pending outcomes not counted", {"alloc": {"s1|a2": 10.0}}, r, r.get("alloc") == {"s1|a2": 10.0})
# B5 only a contested snapshot for a1 outcome -> a1 not supported
con = [o.model_dump() for o in base.outcomes]
con[0]["snapshot"] = "contested"
r = run(rebuild(base, outcomes=con))
check("conflicting_evidence", "B5 contested-only outcome not used", {"a1_alloc": 0}, r, "s1|a1" not in r.get("alloc", {}))

# ---------------------------------------------------------------- C. counterfactual budgets / caps
cells = [("s1", "a1", 10, 5, 0, 10), ("s2", "a2", 10, 2, 0, 10)]
for name, budget, caps, exp in [
    ("C1 budget 10 under cap", 10, {"s1": 15}, {"s1|a1": 10.0}),
    ("C2 budget 15 == cap", 15, {"s1": 15}, {"s1|a1": 15.0}),
    ("C3 budget 16 crosses cap", 16, {"s1": 15}, {"s1|a1": 15.0, "s2|a2": 1.0}),
    ("C4 budget 40 both caps", 40, {"s1": 15, "s2": 20}, {"s1|a1": 15.0, "s2|a2": 20.0}),
]:
    r = run(make_sb(cells, budget=budget, scope_caps=caps))
    check("counterfactual_budget", name, {"alloc": exp}, r, r.get("alloc") == exp)
# C4 unallocated remainder: total must be 35 under budget 40
r = run(make_sb(cells, budget=40, scope_caps={"s1": 15, "s2": 20}))
check("counterfactual_budget", "C5 total respects caps (35 of 40)", {"total": 35.0}, r, r.get("total") == 35.0)
# C6 in-force ad limit below scope cap
r = run(make_sb(cells, budget=20, scope_caps={"s1": 15}, limits=[("s1", "a1", 8, None)]))
check("counterfactual_budget", "C6 ad limit 8 binds", {"alloc": {"s1|a1": 8.0, "s2|a2": 12.0}}, r,
      r.get("alloc") == {"s1|a1": 8.0, "s2|a2": 12.0})

# ---------------------------------------------------------------- D. net value boundary / missing unit value
nv = [("s1", "a1", 10, 5, 0, 10)]
for name, value, legal in [("D1 value 3 net 0 not positive", 3, False), ("D2 value 3.01 net +0.05", "3.01", True)]:
    sb = make_sb(nv, budget=10, objective="net_value", value=value, incentive=1)
    r = run(sb, "max_net_value", obs=reg(ob.PositiveNetValueRequired(spans=SP)))
    check("net_value", name, {"legal": legal}, r, ("s1|a1" in r.get("alloc", {})) == legal)
sb = make_sb(nv, budget=10, objective="net_value")
r = run(sb, "max_net_value", obs=reg(ob.PositiveNetValueRequired(spans=SP)))
check("net_value", "D3 no unit value -> no allocation, no crash", {"alloc": {}, "error": None}, r,
      "error" not in r and not r.get("alloc"))
r = run(sb, "max_net_value")
check("net_value", "D4 no unit value, max_net_value without obligation", {"alloc": {}, "error": None}, r,
      "error" not in r and not r.get("alloc"))
# D5 future-effective UnitEconomics clause must not apply
r = run(sb, "max_net_value", obs=reg(ob.UnitEconomics(spans=SP, value_per_outcome_usd=Decimal(10),
                                                       incentive_per_outcome_usd=Decimal(0), effective_on=date(2026, 7, 1))))
check("net_value", "D5 future UnitEconomics ignored", {"alloc": {}}, r, "error" not in r and not r.get("alloc"))

# ---------------------------------------------------------------- E. invariance (irrelevant changes)
ref_cells = [("s1", "a1", 10, 5, 0, 10), ("s2", "a2", 10, 2, 0, 10), ("s3", "a3", 10, 4, 0, 10)]
ref = run(make_sb(ref_cells, budget=25, scope_caps={"s1": 10, "s3": 10}))
check("invariance", "E0 reference", {"alloc": {"s1|a1": 10.0, "s3|a3": 10.0, "s2|a2": 5.0}}, ref,
      ref.get("alloc") == {"s1|a1": 10.0, "s3|a3": 10.0, "s2|a2": 5.0})
r = run(make_sb(list(reversed(ref_cells)), budget=25, scope_caps={"s1": 10, "s3": 10}))
check("invariance", "E1 row order reversed", ref.get("alloc"), r, r.get("alloc") == ref.get("alloc"))
ren = {"s1": "zz_s9", "s2": "aa_s0", "s3": "mm_s5", "a1": "ad_z", "a2": "ad_a", "a3": "ad_m"}
rc = [(ren[s], ren[a], *rest) for s, a, *rest in ref_cells]
r = run(make_sb(rc, budget=25, scope_caps={"zz_s9": 10, "mm_s5": 10}))
mapped = {f"{ren[k.split('|')[0]]}|{ren[k.split('|')[1]]}": v for k, v in ref.get("alloc", {}).items()}
check("invariance", "E2 identifiers renamed", mapped, r, r.get("alloc") == mapped)
sb = make_sb(ref_cells, budget=25, scope_caps={"s1": 10, "s3": 10})
d = [x.model_dump() for x in sb.deliveries]
for x in d:
    x["impressions"] *= 7
    x["clicks"] += 99
r = run(rebuild(sb, deliveries=d, brief={**sb.brief.model_dump(), "brand": "OtherBrand"}))
check("invariance", "E3 impressions/clicks/brand changed", ref.get("alloc"), r, r.get("alloc") == ref.get("alloc"))
# E4 meaningful change: a2 rate jumps above a1 -> decision must change
mc = [("s1", "a1", 10, 5, 0, 10), ("s2", "a2", 10, 9, 0, 10), ("s3", "a3", 10, 4, 0, 10)]
r = run(make_sb(mc, budget=25, scope_caps={"s1": 10, "s3": 10}))
check("invariance", "E4 meaningful rate change flips choice", {"alloc": {"s2|a2": 25.0}}, r, r.get("alloc") == {"s2|a2": 25.0})
# E5 superseded ad limit must not bind
sb = make_sb(cells, budget=20, limits=[("s1", "a1", 3, None)])
lims = [x.model_dump() for x in sb.limits]
lims[0]["limit_class"] = "superseded"
r = run(rebuild(sb, limits=lims))
check("invariance", "E5 superseded ad limit ignored", {"alloc": {"s1|a1": 20.0}}, r, r.get("alloc") == {"s1|a1": 20.0})
lims[0]["limit_class"] = "announced_not_effective"
r = run(rebuild(sb, limits=lims))
check("invariance", "E6 announced-not-effective limit ignored", {"alloc": {"s1|a1": 20.0}}, r, r.get("alloc") == {"s1|a1": 20.0})

summary = {}
for x in RESULTS:
    s = summary.setdefault(x["category"], {"pass": 0, "fail": 0})
    s["pass" if x["pass"] else "fail"] += 1
(HERE / "results.json").write_text(json.dumps({"summary": summary, "cases": RESULTS}, indent=1, default=str), encoding="utf-8")
print(json.dumps(summary))
for x in RESULTS:
    if not x["pass"]:
        print("FAIL", x["case"], "| expected", x["expected"], "| actual", json.dumps(x["actual"], default=str)[:300])
