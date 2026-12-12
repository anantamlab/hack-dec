"""Compare reconstructed per-(scope,ad) metrics with sample_output decision_metrics; report discrepancies."""
import sys, os, csv, json, collections; sys.path.insert(0, os.path.dirname(__file__))
from evidence import *
req = {r['case_id']: r for r in requests(True)}
out = {r['case_id']: r for r in csv.DictReader(open(os.path.join(DS, "sample_output.csv"), encoding="utf-8", newline=""))}
tot = collections.Counter(); issues = []
for cid, r in req.items():
    scopes, cells, lim = case_cells(r)
    dm = json.loads(out[cid]['decision_metrics_json'])
    for o in dm:
        key = (o['scope']['scope_id'], o['ad_variant_id']); cell = cells.get(key)
        if cell is None: tot['dm_row_without_cell'] += 1; issues.append((cid, key, 'NO CELL')); continue
        m = cell_metrics(cell, r); p, s = o['primary'], o['secondary']
        tot['dm_rows'] += 1
        # primary
        if r['objective'] == 'cost_per_outcome':
            ok = (m['cpo'] is None and p['value'] is None) or (m['cpo'] is not None and p['value'] is not None and abs(round(m['cpo'], 2) - p['value']) < 0.011)
        else:
            ok = (m['n'] == p['value'])
        tot['primary_ok' if ok else 'primary_BAD'] += 1
        if not ok: issues.append((cid, key, 'PRIMARY', m['cpo'], m['n'], p))
        ok2 = (m['rate'] is None and s['value'] is None) or (m['rate'] is not None and s['value'] is not None and abs(round(m['rate'], 2) - s['value']) < 0.011)
        tot['secondary_ok' if ok2 else 'secondary_BAD'] += 1
        if not ok2: issues.append((cid, key, 'SECONDARY', m['rate'], s))
        ok3 = (m['meets'] == s['meets_limit']); tot['meets_ok' if ok3 else 'meets_BAD'] += 1
        if not ok3: issues.append((cid, key, 'MEETS', m['rate'], s['value'], s['meets_limit'], s['operator'], s['limit']))
        ok4 = (m['sstat'] == s['status']); tot['sstatus_ok' if ok4 else 'sstatus_BAD'] += 1
        if not ok4: issues.append((cid, key, 'SSTATUS', m['sstat'], s['status']))
        ok5 = (m['pstat'] == p['status']); tot['pstatus_ok' if ok5 else 'pstatus_BAD'] += 1
        if not ok5: issues.append((cid, key, 'PSTATUS', m['pstat'], p['status']))
print(dict(tot)); print(len(issues), "issues")
for i in issues[:25]: print(i)
