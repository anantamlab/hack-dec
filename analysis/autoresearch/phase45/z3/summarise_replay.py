"""Summarise replay_all.json into replay_metrics.json (small)."""
import collections, json, statistics, sys
d = json.load(open(sys.argv[1]))
R = d["records"]
C = collections.Counter
kinds = C()
for r in R:
    for n in r["cons"]:
        kinds[n.split(":")[0] if ":" in n else ("obligation" if n.startswith("O") else n)] += 1
dev = [r for r in R if r["run"].endswith("-d") or r["run"].startswith(("cmp", "int-rep"))]
out = {
    "summary": d["summary"],
    "solve_calls": len(R), "dev_calls": len(dev), "sample_calls": len(R) - len(dev),
    "distinct_dev_cases": len({r["case"] for r in dev}), "distinct_sample_cases": len({r["case"] for r in R if r["run"].endswith("-s")}),
    "by_objective": dict(C(r["objective"] for r in R)), "by_method": dict(C(r["method"] for r in R)),
    "unit": dict(C(r["unit"] for r in R)),
    "cents_checks": sum(1 for r in R if "cents_gain" in r),
    "cents_gain_nonzero": [(r["run"], r["case"], r["cents_gain"]) for r in R if r.get("cents_gain") not in (None, "0")],
    "constraint_kinds_seen": dict(kinds),
    "cp_sat_cases": sorted({r["case"] for r in R if r["method"] == "cp_sat"}),
    "greedy_fill_cases": sorted({(r["case"], r["objective"]) for r in R if r["method"] == "greedy_fill"}),
    "linear_clause_cases": sorted({r["case"] for r in R if any(n.startswith("O") and False for n in r["cons"])}),
    "infeasible_solver": sum(1 for r in R if r["solver_status"] == "infeasible"),
    "z3_unsat": sum(1 for r in R if r["z3_status"] == "unsat"),
    "violations": sum(1 for r in R if r["violations"]),
    "disagreements": sum(1 for r in R if not (r["feasibility_agree"] and r.get("objective_agree"))),
    "cells_per_call_max": max(r["cells"] for r in R), "cells_per_call_median": statistics.median(r["cells"] for r in R),
    "z3_s_median": statistics.median(r["z3_s"] for r in R), "z3_s_max": max(r["z3_s"] for r in R),
    "z3_s_total": round(sum(r["z3_s"] for r in R), 1),
}
json.dump(out, open(sys.argv[2], "w"), indent=1, default=str)
print(json.dumps({k: v for k, v in out.items() if k not in ("cp_sat_cases",)}, default=str)[:2500])
