"""Temporal evidence analysis relative to each request's as_of: which rows are visible, future, pending, snapshotted."""
import sys, os, collections; sys.path.insert(0, os.path.dirname(__file__))
from common import *
con = attach_all()
req = {r['case_id']: r for r in requests() + requests(True)}
sample_ids = {r['case_id'] for r in requests(True)}
# delivery -> case
d2c = {r['delivery_id']: (r['case_id'], r['scope_id']) for r in q(con, "select d.delivery_id, s.case_id, d.scope_id from delivery_report.delivery_report d join case_scopes.case_scopes s using(scope_id) where s.case_id is not null")}
peer_deliv = {r['delivery_id'] for r in q(con, "select d.delivery_id from delivery_report.delivery_report d join case_scopes.case_scopes s using(scope_id) where s.case_id is null")}
def grp(cid): return "SAMPLE" if cid in sample_ids else "SCORED"
def cmp_table(name, sql, datecols):
    rows = q(con, sql)
    c = collections.Counter()
    for r in rows:
        cid = d2c.get(r['delivery_id'], (None,))[0]
        if cid is None: c[("peer", "rows")] += 1; continue
        a = req[cid]['as_of']
        g = grp(cid)
        c[(g, "rows")] += 1
        for col in datecols:
            v = r[col]
            if v is None: c[(g, col + " NULL")] += 1
            elif v > a: c[(g, col + " > as_of")] += 1
            elif v == a: c[(g, col + " == as_of")] += 1
    print(f"\n## {name}")
    for k in sorted(c, key=str): print("  ", k, c[k])
cmp_table("delivery_report", "select * from delivery_report.delivery_report", ["delivery_date"])
cmp_table("outcome_reports", "select * from outcome_reports.outcome_reports", ["reported_on", "settles_on"])
cmp_table("secondary_reports", "select * from secondary_reports.secondary_reports", ["reported_on", "settles_on"])
cmp_table("video_segment_metrics", "select * from video_segment_metrics.video_segment_metrics", ["reported_on"])
cmp_table("ab_tests", "select * from ab_tests.ab_tests", ["reported_on"])
# ad_limits and scopes by case
rows = q(con, "select l.*, s.case_id from ad_limits.ad_limits l join case_scopes.case_scopes s using(scope_id)")
c = collections.Counter()
for r in rows:
    a = req[r['case_id']]['as_of']; g = grp(r['case_id']); c[(g, 'rows')] += 1
    for col in ["effective_on", "reported_on"]:
        if r[col] > a: c[(g, col + " > as_of")] += 1
        elif r[col] == a: c[(g, col + " == as_of")] += 1
        else: c[(g, col + " < as_of")] += 1
print("\n## ad_limits"); [print("  ", k, c[k]) for k in sorted(c, key=str)]
# delivery_date relative to as_of days
c = collections.Counter()
import datetime as dt
for did, (cid, sid) in d2c.items(): pass
rows = q(con, "select * from delivery_report.delivery_report")
gaps = collections.defaultdict(list)
for r in rows:
    if r['delivery_id'] in d2c:
        cid = d2c[r['delivery_id']][0]
        gaps[grp(cid)].append((dt.date.fromisoformat(req[cid]['as_of']) - dt.date.fromisoformat(r['delivery_date'])).days)
for g, v in gaps.items():
    v.sort(); print(f"\nas_of - delivery_date days [{g}] min={v[0]} p10={v[len(v)//10]} med={v[len(v)//2]} p90={v[9*len(v)//10]} max={v[-1]}")
