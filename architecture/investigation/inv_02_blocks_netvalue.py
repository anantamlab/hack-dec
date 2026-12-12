"""Block and net-value cases: recipes in text, signed quotes, finance terms. Read-only."""
from _h import *
import collections, sys
R = reqs()
for arch in ["INDIVISIBLE_BLOCK_PROJECTION", "NET_VALUE_RESERVATION_ALTERNATIVES", "NET_VALUE_PRODUCT_BLOCK"]:
    ids = [k for k, v in LABELS.items() if v == arch]
    print("=====", arch, len(ids), ids)
    for i, cid in enumerate(ids[:1]):
        r = R[cid]; scopes, cells, lims = case_cells(r); lif = limits_in_force(lims, r["as_of"])
        print(f"{cid} asof={r['as_of']} B={r['budget_usd']} obj={r['objective']} val={r['outcome_value_usd']} inc={r['incentive_cost_usd']} sec={r['secondary_metric']}{r['secondary_operator']}{r['secondary_limit_pct']}")
        print("  Q:", r["question"])
        for k, cell in cells.items(): print(cell_line(k, cell, r, lif, scopes))
        for l in lims: print("   LIM", l["limit_id"], l["scope_id"], l["ad_id"], l["max_spend_usd"], l["remaining_capacity"], "eff", l["effective_on"], "rep", l["reported_on"], "|", l["reason"][:420])
# net_value across all archetypes: where does unit value live?
nv = [r for r in R.values() if r["objective"] == "net_value"]
cnt = collections.Counter((LABELS[r["case_id"]], bool(r["outcome_value_usd"]), bool(r["incentive_cost_usd"])) for r in nv)
print("===== net_value by (archetype, has_value_field, has_incentive_field)")
for k, v in sorted(cnt.items()): print("  ", k, v)
