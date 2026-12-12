"""Sample-plan invariants: net_value formula, unallocated reconciliation, caps never exceeded, JSON shape/field conventions."""
import sys, os, csv, json, collections; sys.path.insert(0, os.path.dirname(__file__))
from evidence import *
req = {r['case_id']: r for r in requests(True)}
out = list(csv.DictReader(open(os.path.join(DS, "sample_output.csv"), encoding="utf-8", newline="")))
c = collections.Counter()
raw = open(os.path.join(DS, "sample_output.csv"), "rb").read()
print("CRLF in sample_output.csv:", b"\r\n" in raw, "| BOM:", raw[:3] == b"\xef\xbb\xbf", "| rows:", len(out), "| header:", list(out[0].keys()) == "case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,creative_recommendations_json,comparisons_json,evidence_refs_json,rationale".split(","))
for r in out:
    cid = r['case_id']; rq = req[cid]; B = float(rq['budget_usd']); al = json.loads(r['allocations_json']); un = float(r['unallocated_budget_usd']); scopes, cells, lim = case_cells(rq)
    tot = sum(a['allocation_usd'] for a in al); c["unallocated==budget-sum" if abs(B - tot - un) < 1e-6 else "UNALLOC_MISMATCH"] += 1
    c["alloc<=budget" if tot <= B + 1e-9 else "OVER_BUDGET"] += 1
    per = collections.Counter()
    for a in al: per[a['scope']['scope_id']] += a['allocation_usd']
    for sid, v in per.items():
        cap = scopes[sid]['max_spend_usd']; c["scope_cap_ok" if cap is None or v <= cap + 1e-9 else "SCOPE_CAP_EXCEEDED"] += 1
        c["alloc_scope_eligible" if scopes[sid]['eligible'] else "ALLOC_IN_INELIGIBLE_SCOPE"] += 1
    for a in al:
        if (a['scope']['scope_id'], a['ad_variant_id']) not in cells: c["ALLOC_WITHOUT_DELIVERY"] += 1
        else:
            m = cell_metrics(cells[(a['scope']['scope_id'], a['ad_variant_id'])], rq); c["alloc_cell_meets_limit_confirmed" if m['meets'] is True else "ALLOC_CELL_NOT_CONFIRMED_PASS"] += 1
    c["amount_is_integer" if all(float(a['allocation_usd']).is_integer() for a in al) else "non_integer_amount"] += 1
    if rq['objective'] == 'net_value':
        for o in json.loads(r['decision_metrics_json']):
            m = cell_metrics(cells[(o['scope']['scope_id'], o['ad_variant_id'])], rq); nv = m['n'] * float(rq['outcome_value_usd']) - cells[(o['scope']['scope_id'], o['ad_variant_id'])]['spend']
            c["net_value=n*value-spend ok" if abs(nv - o['primary']['value']) < 0.51 else "NET_VALUE_FORMULA_BAD"] += 1
    for col in ("allocations_json", "decision_metrics_json", "creative_recommendations_json", "comparisons_json", "evidence_refs_json"):
        s = r[col]; c["compact_json" if (s == json.dumps(json.loads(s), separators=(",", ":"), ensure_ascii=False) or s == json.dumps(json.loads(s), separators=(",", ":"))) else "non_compact_json"] += 1
print(dict(c))
