"""Summarise fixtures JSON files (before/after the CP-SAT fix) into fixtures_metrics.json."""
import collections, json, sys
out = {}
for tag, p in (("before_fix", "fixtures_prefix.json"), ("after_fix", "fixtures.json")):
    d = json.load(open(p))
    tot = collections.Counter()
    for fam, s in d["random"].items():
        for k, v in s.items():
            tot[k] += v
    cls = collections.Counter()
    for b in d["disagreements"]:
        if "slow_solver_s" in b:
            cls["slow_solver_gt5s"] += 1
        elif not b.get("feasibility_agree", True):
            cls["fill_wrong_infeasible(>=/= clause checked after fill)"] += 1
        elif b.get("method") == "cp_sat" and b.get("unit") == 100:
            cls["cp_sat_cents_block_weight"] += 1
        elif b.get("method") == "greedy_fill":
            cls["fill_vs_lex_max(non-downward-closed)"] += 1
        else:
            cls["other"] += 1
    out[tag] = {"random_totals": {k: round(v, 2) for k, v in tot.items()}, "per_family": d["random"],
                "disagreement_classes": dict(cls), "n_disagreements": d["n_disagreements"],
                "contradictions": [{k: c[k] for k in ("name", "expected", "solver_status", "solver_names_expected", "z3_core", "core_equals_expected", "core_s")} for c in d["contradictions"]],
                "adversarial": d["adversarial"]}
json.dump(out, open("fixtures_metrics.json", "w"), indent=1)
for t in out:
    print(t, out[t]["n_disagreements"], out[t]["disagreement_classes"], {k: out[t]["random_totals"].get(k) for k in ("calls", "agree", "DISAGREE", "both_infeasible", "solver_infeasible", "z3_unsat", "cp_sat_unproved", "fill_not_downward_closed", "fill_differs_from_lex_max", "cents_gain_positive", "solver_s", "z3_s", "method_cp_sat", "method_greedy_fill", "method_greedy_exact")})
print([ (c["name"], c["core_equals_expected"], c["core_s"]) for c in out["after_fix"]["contradictions"]])
