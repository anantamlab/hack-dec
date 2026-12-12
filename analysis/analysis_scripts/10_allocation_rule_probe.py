"""Probe: does a naive greedy (best passing cell per scope, capped by scope/ad limits) reproduce sample allocations?
Analysis-only hypothesis test; mismatches are printed for study (they reveal conventions), not encoded as rules."""
import sys, os, csv, json, collections; sys.path.insert(0, os.path.dirname(__file__))
from evidence import *
req = {r['case_id']: r for r in requests(True)}
out = {r['case_id']: r for r in csv.DictReader(open(os.path.join(DS, "sample_output.csv"), encoding="utf-8", newline=""))}
def plan(r, mode="visible_limits"):
    scopes, cells, lim = case_cells(r)
    asof = r['as_of']; B = float(r['budget_usd'])
    adcap = {}
    for l in lim:
        if mode == "visible_limits" and (l['effective_on'] > asof or l['reported_on'] > asof): continue
        adcap[(l['scope_id'], l['ad_id'])] = l['max_spend_usd']          # later effective_on overrides earlier
    cand = []
    for key, cell in cells.items():
        s = scopes[key[0]]
        if not s['eligible']: continue
        m = cell_metrics(cell, r)
        if m['meets'] is not True or not m['n']: continue
        net = m['n'] * float(r['outcome_value_usd'] or 0) - cell['spend'] if r['objective'] == 'net_value' else None
        score = {"cost_per_outcome": m['cpo'], "max_confirmed_outcomes": -m['n'], "net_value": -(net or 0) / max(cell['spend'], 1e-9)}[r['objective']]
        cand.append((score, key, m))
    cand.sort(key=lambda x: (x[0], x[1]))
    rem = B; srem = {k: (v['max_spend_usd'] if v['max_spend_usd'] is not None else 0) for k, v in scopes.items()}
    res = []
    for score, (sid, aid), m in cand:
        cap = min(rem, srem[sid], adcap.get((sid, aid), 1e18))
        if cap > 0: res.append((aid, sid, cap)); rem -= cap; srem[sid] -= cap
    return res, rem
match = 0; rows = []
for cid, r in req.items():
    got, rem = plan(r)
    exp = [(a['ad_variant_id'], a['scope']['scope_id'], a['allocation_usd']) for a in json.loads(out[cid]['allocations_json'])]
    ok = sorted(got) == sorted(exp); match += ok
    if not ok: rows.append((cid, r['objective'], "EXP", sorted(exp), "GOT", sorted(got)))
print("exact allocation matches:", match, "/", len(req))
for x in rows: print(x)
