"""Analysis-only evidence view for one case at its as_of (NOT the agent). Builds per (scope, ad) cells."""
import sys, os, collections; sys.path.insert(0, os.path.dirname(__file__))
from common import *
_con = None
def con():
    global _con
    if _con is None: _con = attach_all()
    return _con
def case_cells(req):
    """Return (scopes, cells). A cell aggregates deliveries of one (scope, ad). Latest snapshot with reported_on<=as_of."""
    c = con(); cid, asof = req['case_id'], req['as_of']
    scopes = {s['scope_id']: s for s in q(c, "select * from case_scopes.case_scopes where case_id=?", (cid,))}
    dels = q(c, "select d.* from delivery_report.delivery_report d join case_scopes.case_scopes s using(scope_id) where s.case_id=? order by delivery_date, delivery_id", (cid,))
    cells = collections.OrderedDict()
    for d in dels:
        key = (d['scope_id'], d['ad_id'])
        cell = cells.setdefault(key, {"scope_id": d['scope_id'], "ad_id": d['ad_id'], "deliveries": [], "spend": 0.0, "future_rows": 0})
        outs = q(c, "select * from outcome_reports.outcome_reports where delivery_id=? and event=? order by reported_on", (d['delivery_id'], req['success_event']))
        vis = [o for o in outs if o['reported_on'] <= asof]; cell['future_rows'] += len(outs) - len(vis)
        o = vis[-1] if vis else None
        secs = q(c, "select * from secondary_reports.secondary_reports where delivery_id=? and metric=? order by reported_on", (d['delivery_id'], req['secondary_metric']))
        visS = [s for s in secs if s['reported_on'] <= asof]; cell['future_rows'] += len(secs) - len(visS)
        s = visS[-1] if visS else None
        cell['deliveries'].append({"d": d, "out": o, "sec": s, "n_out_snap": len(outs), "n_sec_snap": len(secs)})
        cell['spend'] += d['spend_usd']
    lim = q(c, "select l.* from ad_limits.ad_limits l join case_scopes.case_scopes s using(scope_id) where s.case_id=? order by l.effective_on", (cid,))
    return scopes, cells, lim
def cell_metrics(cell, req):
    """Per-cell primary/secondary with statuses. Pooling = simple sum if all deliveries have settled reports."""
    outs = [x['out'] for x in cell['deliveries']]; secs = [x['sec'] for x in cell['deliveries']]
    if any(o is None for o in outs): ps, n = "unavailable", None
    elif any(o['count'] is None for o in outs): ps, n = "pending", None
    else: ps, n = "confirmed", sum(o['count'] for o in outs)
    cpo = (cell['spend'] / n) if (ps == "confirmed" and n) else None
    if any(s is None for s in secs): ss, num, den = "unavailable", None, None
    elif any(s['numerator'] is None for s in secs): ss, num, den = "pending", None, None
    else:
        ss, num, den = "confirmed", sum(s['numerator'] for s in secs), sum(s['denominator'] for s in secs)
        if den == 0: ss = "unavailable"
    rate = (100.0 * num / den) if (ss == "confirmed" and den) else None
    op, lim = req['secondary_operator'], float(req['secondary_limit_pct'])
    meets = None if rate is None else ((rate <= lim) if op == "<=" else (rate >= lim))
    return {"pstat": ps, "n": n, "cpo": cpo, "sstat": ss, "num": num, "den": den, "rate": rate, "meets": meets}
