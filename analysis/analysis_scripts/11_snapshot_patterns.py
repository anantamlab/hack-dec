"""Classify multi-snapshot (delivery,event) series for outcome_reports and (delivery,metric) for secondary_reports vs as_of."""
import sys, os, collections; sys.path.insert(0, os.path.dirname(__file__))
from common import *
con = attach_all()
req = {r['case_id']: r for r in requests() + requests(True)}; sample = {r['case_id'] for r in requests(True)}
d2c = {r['delivery_id']: r['case_id'] for r in q(con, "select d.delivery_id, s.case_id from delivery_report.delivery_report d join case_scopes.case_scopes s using(scope_id) where s.case_id is not null")}
def classify(series, asof, relevant):
    """series sorted by reported_on: list of dicts with val (count or numerator), reported_on, settles_on, mdef"""
    pat = []
    for s in series:
        vis = "V" if s['reported_on'] <= asof else "F"       # visible / future
        kind = "P" if s['val'] is None else "S"              # pending / settled
        pat.append(vis + kind)
    return "+".join(pat)
for table, keycols, valcol, extra in [("outcome_reports", ("delivery_id", "event"), "count", "measurement_definition"), ("secondary_reports", ("delivery_id", "metric"), "numerator", "settles_on")]:
    rows = q(con, f"select * from {table}.{table} order by reported_on")
    g = collections.defaultdict(list)
    for r in rows: g[(r[keycols[0]], r[keycols[1]])].append(dict(val=r[valcol], reported_on=r['reported_on'], settles_on=r['settles_on'], mdef=r.get('measurement_definition') if isinstance(r, dict) else None, rid=r['report_id']))
    c = collections.Counter(); ex = {}
    for (did, k), ser in g.items():
        cid = d2c.get(did); 
        if cid is None: c[("peer",)] += 1; continue
        pat = classify(ser, req[cid]['as_of'], True)
        grp = "SAMPLE" if cid in sample else "SCORED"
        key = (grp, len(ser), pat)
        # restatement type for 2 settled snapshots
        if len(ser) >= 2 and all(s['val'] is not None for s in ser): key += ("restated", "up" if ser[-1]['val'] > ser[0]['val'] else "down" if ser[-1]['val'] < ser[0]['val'] else "same")
        c[key] += 1; ex.setdefault(key, (cid, did, k, [(s['rid'], s['val'], s['reported_on'], s['settles_on']) for s in ser]))
    print(f"\n## {table}: pattern (V=visible at as_of, F=future; P=pending(null), S=settled)")
    for k, v in sorted(c.items(), key=lambda x: (str(x[0][0]), -x[1])):
        print(f"{v:5d} {k}", (ex.get(k) or "")[:3] if k in ex and len(k) > 0 and k[0] != 'SAMPLE' and False else "")
        if k in ex and len(ser) and k[0] in ("SCORED", "SAMPLE") and k[1] >= 2: print("        e.g.", ex[k][:3], ex[k][3])
