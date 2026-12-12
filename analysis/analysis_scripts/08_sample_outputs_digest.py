"""Compact digest of sample_output.csv: allocations, unallocated, metric statuses, comparisons, key names, rationale."""
import sys, os, csv, json, collections; sys.path.insert(0, os.path.dirname(__file__))
from common import *
rows = list(csv.DictReader(open(os.path.join(DS, "sample_output.csv"), encoding="utf-8", newline="")))
req = {r['case_id']: r for r in requests(True)}
keysets = collections.defaultdict(collections.Counter)
for r in rows:
    cid = r['case_id']; rq = req[cid]
    al = json.loads(r['allocations_json']); dm = json.loads(r['decision_metrics_json']); cr = json.loads(r['creative_recommendations_json']); cp = json.loads(r['comparisons_json']); ev = json.loads(r['evidence_refs_json'])
    for col, arr in [("alloc", al), ("dm", dm), ("cr", cr), ("cmp", cp), ("ev", ev)]:
        for o in arr: keysets[col].update(o.keys())
    for o in dm:
        for s in ("primary", "secondary"):
            if o.get(s): keysets["dm." + s].update(o[s].keys())
    tot = sum(a['allocation_usd'] for a in al)
    print(f"\n### {cid} B={rq['budget_usd']} obj={rq['objective']} | alloc_total={tot} unalloc={r['unallocated_budget_usd']} | n_dm={len(dm)} n_cr={len(cr)} n_cmp={len(cp)} n_ev={len(ev)}")
    print(" ALLOC:", [(a['ad_variant_id'], a['scope']['scope_id'], a['allocation_usd']) for a in al])
    for o in dm:
        p, s = o.get('primary') or {}, o.get('secondary') or {}
        print(f"  DM {o.get('ad_variant_id')}@{(o.get('scope') or {}).get('scope_id')} P={p.get('name')}={p.get('value')}{p.get('unit')}[{p.get('status')}] S={s.get('name')}={s.get('value')}[{s.get('status')}] {s.get('operator')}{s.get('limit')} meets={s.get('meets_limit')}" + "".join(f" +{k}={str(v)[:40]}" for k, v in o.items() if k not in ('ad_variant_id', 'scope', 'primary', 'secondary')))
    for c in cr: print("  CR", {k: str(v)[:110] for k, v in c.items()})
    for c in cp: print("  CMP", {k: (str(v)[:260] if k in ('finding', 'decision_rule', 'feasibility') else v) for k, v in c.items() if k not in ('arms',)} if False else {k: str(v)[:200] for k, v in c.items()})
    print("  RAT:", r['rationale'][:600])
print("\n## KEYSETS"); [print(k, dict(v)) for k, v in keysets.items()]
