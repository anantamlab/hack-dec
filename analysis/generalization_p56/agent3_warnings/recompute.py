"""Hand recomputation of METRIC_UNVERIFIED net_value rows (p5f-2-d). Read-only; dev cases only.
Run from code/:  python ../analysis/generalization_p56/agent3_warnings/recompute.py"""
import csv, json, re, sys
from fractions import Fraction
from decimal import Decimal
from pathlib import Path
sys.path.insert(0, '.')
from evaluation.data import DatasetView
from evaluation.harness import CaseFacts, cell_key
csv.field_size_limit(10**9)
ROOT = Path('..')
R = {r['case_id']: r for r in csv.DictReader(open(ROOT/'dataset/marketing_requests.csv', encoding='utf-8'))}
O = {r['case_id']: r for r in csv.DictReader(open(ROOT/'runs/p5f-2-d/output.csv', encoding='utf-8'))}
CASES = ['case_36','case_158','case_245','case_282','case_291','case_296','case_343','case_470','case_518','case_569']
view = DatasetView(ROOT/'dataset')
out = {}
for c in CASES:
    req = R[c]; f = CaseFacts(view, req, settled=True)
    inc = Fraction(Decimal(req['incentive_cost_usd'])) if req['incentive_cost_usd'] else Fraction(0)
    q = req['question']
    rows = []
    for m in json.loads(O[c]['decision_metrics_json']):
        sid, aid = cell_key(m)
        cell = f.cell(sid, aid)
        n, sp, st = cell.outcomes, cell.spend, cell.outcome_status
        prim = m['primary']
        # unit value stated in the question for this ad
        mm = re.search(r'\$(\d+(?:\.\d+)?)[^$.;]*?\b' + re.escape(aid) + r'\b', q) or \
             re.search(r'\b' + re.escape(aid) + r'\b[^$.;]*?\$(\d+(?:\.\d+)?)', q)
        uv = Fraction(Decimal(mm.group(1))) if mm else None
        implied = None
        if prim.get('value') is not None and n:
            implied = (Fraction(Decimal(str(prim['value']))) + sp) / n + inc
        exp = (n * (uv - inc) - sp) if (uv is not None and st == 'confirmed') else None
        rows.append(dict(scope=sid, ad=aid, status_ds=st, n_ds=n, spend_ds=float(sp), n_out=m.get('qualifying_outcomes'),
                         spend_out=m.get('spend_usd'), prim_status=prim.get('status'), prim_value=prim.get('value'),
                         unit_value_in_question=None if uv is None else float(uv), incentive=float(inc),
                         implied_unit_value=None if implied is None else float(implied),
                         expected=None if exp is None else float(exp),
                         match=None if exp is None or prim.get('value') is None else abs(float(exp) - float(prim['value'])) < 0.006))
    out[c] = rows
    print(c, req['incentive_cost_usd'] or '-', [(r['ad'], r['status_ds'], r['n_ds'], r['n_out'], r['spend_ds'], r['spend_out'], r['prim_status'], r['prim_value'], r['unit_value_in_question'], r['implied_unit_value'], r['match']) for r in rows])
Path('../analysis/generalization_p56/agent3_warnings/recompute.json').write_text(json.dumps(out, indent=1))

# reservation alternatives: unit value from the signed ad_limits row of the cell
import sqlite3
con = sqlite3.connect(str(ROOT/'dataset/ad_limits.sqlite'))
for c in ['case_245','case_282','case_291','case_343','case_470','case_518']:
    asof = R[c]['as_of']
    for r in out[c]:
        hits = con.execute("select limit_id, reported_on, reason from ad_limits where scope_id=? and ad_id=? and reason like 'Signed%' and reported_on<=?", (r['scope'], r['ad'], asof)).fetchall()
        m = [re.search(r'Contribution is \$([\d.]+)', h[2]) for h in hits]
        uv = [float(x.group(1)) for x in m if x]
        r['signed_rows'] = [h[0] for h in hits]; r['signed_unit_value'] = uv
        if r['prim_status'] == 'confirmed' and len(uv) == 1:
            exp = r['n_ds'] * (uv[0] - r['incentive']) - r['spend_ds']
            r['expected'] = round(exp, 4); r['match'] = abs(exp - r['prim_value']) < 0.006
        print(c, r['ad'], r['scope'], r['prim_status'], r['prim_value'], 'signed', r['signed_rows'], uv, 'match', r['match'])
Path('../analysis/generalization_p56/agent3_warnings/recompute.json').write_text(json.dumps(out, indent=1))
