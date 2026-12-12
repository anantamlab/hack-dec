"""Funnel reconstruction & distributions: impressions->clicks->interactions->funnel event->outcome; secondary denominator provenance."""
import sys, os, collections, statistics as st; sys.path.insert(0, os.path.dirname(__file__))
from common import *
con = attach_all()
d = q(con, "select d.*, s.case_id, s.eligible from delivery_report.delivery_report d join case_scopes.case_scopes s using(scope_id)")
def dist(name, v):
    v = sorted(v); n = len(v); print(f"{name}: n={n} min={v[0]:.4g} p10={v[n//10]:.4g} med={v[n//2]:.4g} p90={v[9*n//10]:.4g} max={v[-1]:.4g}")
dist("CTR clicks/impressions", [x['clicks'] / x['impressions'] for x in d]); dist("interactions/clicks", [x['interactions'] / x['clicks'] for x in d if x['clicks']])
dist("CPC spend/clicks", [x['spend_usd'] / x['clicks'] for x in d if x['clicks']]); dist("spend_usd", [x['spend_usd'] for x in d]); dist("impressions", [x['impressions'] for x in d])
dist("video_starts/impressions (video)", [x['video_starts'] / x['impressions'] for x in d if x['video_starts']])
# funnel->outcome conversion (latest snapshot, settled only)
o = q(con, "select o.* from outcome_reports.outcome_reports o order by delivery_id, reported_on")
by = collections.defaultdict(lambda: collections.defaultdict(list))
for r in o: by[r['delivery_id']][r['stage']].append(r)
conv = []; fun_gt_click = 0
dd = {x['delivery_id']: x for x in d}
for did, st_ in by.items():
    f = [x for x in st_['funnel'] if x['count'] is not None]; oc = [x for x in st_['outcome'] if x['count'] is not None]
    if f and oc and f[-1]['count'] > 0: conv.append(oc[-1]['count'] / f[-1]['count'])
    if f and f[-1]['count'] > dd[did]['clicks'] * 3: fun_gt_click += 1
dist("outcome/funnel conversion", conv)
# secondary denominator provenance
s = q(con, "select * from secondary_reports.secondary_reports where numerator is not null")
prov = collections.Counter()
for r in s:
    st_ = by.get(r['delivery_id'], {}); fcs = {x['count'] for x in st_.get('funnel', []) if x['count'] is not None}; ocs = {x['count'] for x in st_.get('outcome', []) if x['count'] is not None}
    prov["denominator == some funnel count" if r['denominator'] in fcs else "denominator == outcome count" if r['denominator'] in ocs else "neither (own reviewed cohort)"] += 1
print("secondary denominator provenance:", dict(prov), "of", len(s))
dist("secondary rate % (settled)", [100 * r['numerator'] / r['denominator'] for r in s if r['denominator']]); dist("secondary denominators", [r['denominator'] for r in s])
# per-case spend scale vs budget
req = {r['case_id']: r for r in requests() + requests(True)}
sc = collections.defaultdict(float)
for x in d: sc[x['case_id']] += x['spend_usd'] if x['eligible'] else 0
print("scored: median eligible historical spend per case / budget =", st.median(sc[c] / float(req[c]['budget_usd']) for c in sc if c in {r['case_id'] for r in requests()} and float(req[c]['budget_usd'])>0))
print("sample: same =", st.median(sc[c] / float(req[c]['budget_usd']) for c in sc if c in {r['case_id'] for r in requests(True)} and float(req[c]['budget_usd'])>0))
# events overlap: the request's success_event present in outcomes for the case; secondary metric present
miss_e = []; miss_s = []
for r in requests() + requests(True):
    ev = q(con, "select count(*) n from outcome_reports.outcome_reports o join delivery_report.delivery_report d using(delivery_id) join case_scopes.case_scopes s using(scope_id) where s.case_id=? and o.event=?", (r['case_id'], r['success_event']))[0]['n']
    sm = q(con, "select count(*) n from secondary_reports.secondary_reports o join delivery_report.delivery_report d using(delivery_id) join case_scopes.case_scopes s using(scope_id) where s.case_id=? and o.metric=?", (r['case_id'], r['secondary_metric']))[0]['n']
    if ev == 0: miss_e.append(r['case_id'])
    if sm == 0: miss_s.append(r['case_id'])
print("cases whose success_event never appears in outcome rows:", len(miss_e), miss_e[:5], "| secondary_metric never appears:", len(miss_s), miss_s[:5])
# two secondary metrics on the same delivery
print("deliveries with 2 secondary metrics:", q(con, "select count(*) n from (select delivery_id from secondary_reports.secondary_reports group by 1 having count(distinct metric)>1)")[0]['n'])
