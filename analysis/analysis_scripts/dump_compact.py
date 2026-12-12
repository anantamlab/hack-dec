"""Usage: dump_compact.py [-q] case_id... -- compact one-line-per-delivery evidence dump; -q also prints the question."""
import sys, os; sys.path.insert(0, os.path.dirname(__file__))
from common import *
con = attach_all(); allreq = {r['case_id']: r for r in requests() + requests(True)}
args = sys.argv[1:]; showq = "-q" in args; args = [a for a in args if a != "-q"]
t = lambda v, n: (lambda s: s if len(s) <= n else s[:n] + "~")(str(v))
for cid in args:
    r = allreq[cid]
    print(f"\n## {cid} {r['campaign_id']} asof={r['as_of']} dl={r['decision_deadline']} B={r['budget_usd']} {r['objective']} ev={r['success_event']} val={r['outcome_value_usd']} inc={r['incentive_cost_usd']} sec={r['secondary_metric']}{r['secondary_operator']}{r['secondary_limit_pct']}")
    if showq: print("Q:", r['question'])
    for s in q(con, "select * from case_scopes.case_scopes where case_id=? order by scope_id", (cid,)):
        print(f" S {s['scope_id']} {s['country']}/{t(s['region'],14)} {t(s['audience'],34)} {s['platform']}/{s['channel']} {s['device']}/{s['os']} {s['language']} {s['age_band']} el={s['eligible']} cap={s['max_spend_usd']}")
    for d in q(con, "select d.*, a.cta, a.ad_source from delivery_report.delivery_report d join case_scopes.case_scopes s using(scope_id) join ads.ads a using(ad_id) where s.case_id=? order by scope_id, ad_id, delivery_date", (cid,)):
        o = " ".join(f"{x['event'][:22]}={x['count']}@{x['reported_on'][5:]}" + (f"(settles {x['settles_on'][5:]})" if x['settles_on'] else "") for x in q(con, "select * from outcome_reports.outcome_reports where delivery_id=? order by reported_on", (d['delivery_id'],)))
        s = " ".join(f"{x['metric'][:18]}={x['numerator']}/{x['denominator']}w{x['window_days']}@{x['reported_on'][5:]}" + (f"(settles {x['settles_on'][5:]})" if x['settles_on'] else "") for x in q(con, "select * from secondary_reports.secondary_reports where delivery_id=?", (d['delivery_id'],)))
        extra = ""
        n = con.execute("select count(*) from video_segment_metrics.video_segment_metrics where delivery_id=?", (d['delivery_id'],)).fetchone()[0]
        if n: extra += f" VID×{n}"
        ab = q(con, "select comparison_id,arm_id from ab_tests.ab_tests where delivery_id=?", (d['delivery_id'],))
        if ab: extra += f" AB={ab[0]['comparison_id']}/{ab[0]['arm_id']}"
        print(f" D {d['delivery_id']} {d['scope_id']} {d['ad_id']} {d['delivery_date'][5:]} imp={d['impressions']} $={d['spend_usd']} | {o} | {s}{extra}")
    for l in q(con, "select l.* from ad_limits.ad_limits l join case_scopes.case_scopes s using(scope_id) where s.case_id=? order by scope_id, ad_id, effective_on", (cid,)):
        print(f" L {l['limit_id']} {l['scope_id']} {l['ad_id']} max={l['max_spend_usd']} cap#={l['remaining_capacity']} eff={l['effective_on']} rep={l['reported_on']} | {t(l['reason'],110)}")
