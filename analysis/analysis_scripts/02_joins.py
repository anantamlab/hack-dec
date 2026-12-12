"""Verify every join path, key cardinality, orphan counts, and request<->scope overlap."""
import sys, os; sys.path.insert(0, os.path.dirname(__file__))
from common import *
con = attach_all()
def one(sql): return con.execute(sql).fetchone()[0]
P = lambda *a: print(*a)
P("## orphan / coverage checks")
checks = {
 "delivery.ad_id not in ads": "select count(*) from delivery_report.delivery_report d left join ads.ads a using(ad_id) where a.ad_id is null",
 "delivery.scope_id not in scopes": "select count(*) from delivery_report.delivery_report d left join case_scopes.case_scopes s using(scope_id) where s.scope_id is null",
 "ads with no delivery": "select count(*) from ads.ads a where ad_id not in (select ad_id from delivery_report.delivery_report)",
 "scopes with no delivery": "select count(*) from case_scopes.case_scopes where scope_id not in (select scope_id from delivery_report.delivery_report)",
 "outcome.delivery not in delivery": "select count(*) from outcome_reports.outcome_reports where delivery_id not in (select delivery_id from delivery_report.delivery_report)",
 "delivery with no outcome rows": "select count(*) from delivery_report.delivery_report where delivery_id not in (select delivery_id from outcome_reports.outcome_reports)",
 "secondary.delivery not in delivery": "select count(*) from secondary_reports.secondary_reports where delivery_id not in (select delivery_id from delivery_report.delivery_report)",
 "delivery with no secondary rows": "select count(*) from delivery_report.delivery_report where delivery_id not in (select delivery_id from secondary_reports.secondary_reports)",
 "ab.delivery not in delivery": "select count(*) from ab_tests.ab_tests where delivery_id not in (select delivery_id from delivery_report.delivery_report)",
 "video.delivery not in delivery": "select count(*) from video_segment_metrics.video_segment_metrics where delivery_id not in (select delivery_id from delivery_report.delivery_report)",
 "ad_limits.scope not in scopes": "select count(*) from ad_limits.ad_limits where scope_id not in (select scope_id from case_scopes.case_scopes)",
 "ad_limits.ad not in ads": "select count(*) from ad_limits.ad_limits where ad_id not in (select ad_id from ads.ads)",
 "ad_limits (scope,ad) w/o delivery": "select count(*) from ad_limits.ad_limits l where not exists (select 1 from delivery_report.delivery_report d where d.scope_id=l.scope_id and d.ad_id=l.ad_id)",
 "ad_limits (scope,ad) dup pairs": "select count(*) from (select scope_id,ad_id,count(*) c from ad_limits.ad_limits group by 1,2 having c>1)",
 "(scope,ad) pairs w/ >1 delivery": "select count(*) from (select scope_id,ad_id,count(*) c from delivery_report.delivery_report group by 1,2 having c>1)",
 "scopes shared by >1 ad": "select count(*) from (select scope_id,count(distinct ad_id) c from delivery_report.delivery_report group by 1 having c>1)",
 "ad appears in >1 scope": "select count(*) from (select ad_id,count(distinct scope_id) c from delivery_report.delivery_report group by 1 having c>1)",
 "ads.media_path empty": "select count(*) from ads.ads where media_path=''",
 "ads peer": "select count(*) from ads.ads where ad_source='peer'",
 "ads campaign": "select count(*) from ads.ads where ad_source='campaign'",
}
for k, s in checks.items(): P(f"{k}: {one(s)}")
P("\n## requests vs scopes")
import collections
req = requests(); smp = requests(True)
rid = {r['case_id'] for r in req}; sid = {r['case_id'] for r in smp}
P("scored_and_sample case_ids:", sorted(rid & sid))
scase = {r[0] for r in con.execute("select distinct case_id from case_scopes.case_scopes where case_id is not null")}
P("scope case_ids:", len(scase), "scored covered:", len(rid & scase), "sample covered:", len(sid & scase), "other:", len(scase - rid - sid))
P("scored w/o scopes:", sorted(rid - scase)[:10], "sample w/o scopes:", sorted(sid - scase))
P("scope rows case_id NULL (peer/archive):", one("select count(*) from case_scopes.case_scopes where case_id is null"))
# campaign consistency: scope case -> request campaign vs ad campaign of deliveries in that scope
cmap = {r['case_id']: r['campaign_id'] for r in req + smp}
rows = q(con, "select s.scope_id, s.case_id, a.campaign_id, a.ad_source from case_scopes.case_scopes s join delivery_report.delivery_report d using(scope_id) join ads.ads a using(ad_id) where s.case_id is not null")
bad = [r for r in rows if cmap.get(r['case_id']) != r['campaign_id']]
P("client-scope deliveries total:", len(rows), "ad.campaign != request.campaign:", len(bad), collections.Counter(r['ad_source'] for r in bad))
P("sample of mismatches:", bad[:3])
rows = q(con, "select d.delivery_id, a.ad_source, s.case_id is null as peer_scope from delivery_report.delivery_report d join ads.ads a using(ad_id) join case_scopes.case_scopes s using(scope_id)")
P("ad_source x scope-has-case:", collections.Counter((r['ad_source'], r['peer_scope']) for r in rows))
P("\n## keys: delivery id formats"); 
P(q(con,"select min(delivery_id),max(delivery_id) from delivery_report.delivery_report"))
