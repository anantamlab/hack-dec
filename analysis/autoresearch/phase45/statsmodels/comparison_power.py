"""How much statistical signal do the completed comparisons of DEV cases carry?

For each comparison linked only to dev cases (holdout-linked comparisons are skipped), take the linked
case's success_event and secondary_metric, sum each arm (latest settled report per delivery), then test:
  primary   : equal spend per arm, so compare outcome counts with the exact conditional binomial test
              (Poisson rate ratio, scipy.stats.binomtest) and per-impression rates with Fisher exact;
  secondary : numerator/denominator per arm with Fisher exact and the pooled two-proportion z-test.
Prints counts only (no case text). SciPy only.
"""
import csv, json, sqlite3, sys
from collections import defaultdict
from pathlib import Path
from scipy import stats
ROOT = Path(__file__).resolve().parents[4]
D = ROOT / "dataset"
split = json.loads((ROOT / "analysis/audit_b0/split.json").read_text())
dev, hold = set(split["dev"]), set(split["holdout"])
req = {r["case_id"]: r for r in csv.DictReader(open(D / "marketing_requests.csv", encoding="utf-8")) if r["case_id"] in dev}
scope_case = defaultdict(set)
for s, c in sqlite3.connect(D / "case_scopes.sqlite").execute("select scope_id, case_id from case_scopes"):
    scope_case[s].add(c)
dl = {r[0]: r for r in sqlite3.connect(D / "delivery_report.sqlite").execute(
    "select delivery_id, scope_id, impressions, spend_usd from delivery_report")}
arms = defaultdict(lambda: defaultdict(list))
for cid, arm, did in sqlite3.connect(D / "ab_tests.sqlite").execute("select comparison_id, arm_id, delivery_id from ab_tests"):
    arms[cid][arm].append(did)
def latest(rows):
    best = {}
    for key, rep_on, rid, val in rows:
        if key not in best or (rep_on, rid) > best[key][:2]:
            best[key] = (rep_on, rid, val)
    return {k: v[2] for k, v in best.items()}
oc = latest(((d, e), ro, rid, cnt) for rid, d, e, ro, cnt in sqlite3.connect(D / "outcome_reports.sqlite").execute(
    "select report_id, delivery_id, event, reported_on, count from outcome_reports where stage='outcome'"))
sc = latest(((d, m), ro, rid, (n, den)) for rid, d, m, ro, n, den in sqlite3.connect(D / "secondary_reports.sqlite").execute(
    "select report_id, delivery_id, metric, reported_on, numerator, denominator from secondary_reports"))
res = {"comparisons_total": len(arms), "dev_only": 0, "holdout_linked_skipped": 0, "primary": [], "secondary": []}
for comp, a in sorted(arms.items()):
    cases = set().union(*(scope_case[dl[d][1]] for ds in a.values() for d in ds))
    if cases & hold:
        res["holdout_linked_skipped"] += 1; continue
    dcases = sorted(cases & dev)
    if not dcases or len(a) != 2: continue
    res["dev_only"] += 1
    r = req[dcases[0]]
    ev, met = r["success_event"], r["secondary_metric"]
    (a1, d1), (a2, d2) = sorted(a.items())
    k = [sum(oc.get((d, ev)) or 0 for d in ds) for ds in (d1, d2)]
    pend = any(oc.get((d, ev)) is None for d in d1 + d2)
    imp = [sum(dl[d][2] for d in ds) for ds in (d1, d2)]
    sp = [sum(dl[d][3] for d in ds) for ds in (d1, d2)]
    if not pend and sum(k) > 0:
        pb = stats.binomtest(k[0], sum(k), sp[0] / sum(sp)).pvalue
        pf = stats.fisher_exact([[k[0], imp[0] - k[0]], [k[1], imp[1] - k[1]]]).pvalue
        res["primary"].append({"comparison": comp, "cases": dcases[:3], "k": k, "impr": imp, "spend": sp,
                               "p_count": round(pb, 4), "p_fisher_impr": round(pf, 4)})
    sv = [[sc.get((d, met)) for d in ds] for ds in (d1, d2)]
    if all(x is not None and x[0] is not None for arm in sv for x in arm):
        n = [sum(x[0] for x in arm) for arm in sv]; m = [sum(x[1] for x in arm) for arm in sv]
        if min(m) > 0:
            pf = stats.fisher_exact([[n[0], m[0] - n[0]], [n[1], m[1] - n[1]]]).pvalue
            pool = sum(n) / sum(m)
            se = (pool * (1 - pool) * (1 / m[0] + 1 / m[1])) ** 0.5
            pz = 2 * stats.norm.sf(abs(n[0] / m[0] - n[1] / m[1]) / se) if se > 0 else 1.0
            exp_min = min(pool * mm for mm in m)
            res["secondary"].append({"comparison": comp, "num": n, "den": m, "p_fisher": round(pf, 4),
                                     "p_z": round(pz, 4), "min_expected_events": round(exp_min, 2)})
P, S = res["primary"], res["secondary"]
res["summary"] = {
    "primary_tested": len(P),
    "primary_p_count_lt_0.05": sum(x["p_count"] < 0.05 for x in P),
    "primary_total_outcomes_median": sorted(sum(x["k"]) for x in P)[len(P) // 2] if P else None,
    "primary_equal_spend": sum(abs(x["spend"][0] - x["spend"][1]) < 1e-9 for x in P),
    "secondary_tested": len(S),
    "secondary_fisher_lt_0.05": sum(x["p_fisher"] < 0.05 for x in S),
    "secondary_z_lt_0.05": sum(x["p_z"] < 0.05 for x in S),
    "secondary_z_vs_fisher_disagree_at_0.05": sum((x["p_z"] < 0.05) != (x["p_fisher"] < 0.05) for x in S),
    "secondary_min_expected_lt_5": sum(x["min_expected_events"] < 5 for x in S),
    "secondary_den_lt_20": sum(min(x["den"]) < 20 for x in S),
}
json.dump(res, sys.stdout, indent=1, default=lambda o: o.item())
