"""Usage: dump_case.py case_id [case_id...]  -- compact full evidence dump for a case (read-only)."""
import sys, os; sys.path.insert(0, os.path.dirname(__file__))
from common import *
con = attach_all()
allreq = {r['case_id']: r for r in requests() + requests(True)}
def trunc(v, n=140): s = str(v); return s if len(s) <= n else s[:n] + "..."
for cid in sys.argv[1:]:
    r = allreq[cid]
    print(f"\n######## {cid} {'(sample)' if cid in {x['case_id'] for x in requests(True)} else '(scored)'}")
    print({k: (trunc(v, 700) if k == 'question' else v) for k, v in r.items()})
    for s in q(con, "select * from case_scopes.case_scopes where case_id=? order by scope_id", (cid,)):
        print("SCOPE", {k: trunc(v, 70) for k, v in s.items() if k != 'case_id'})
    ds = q(con, "select d.*, a.ad_source, a.cta, a.media_path from delivery_report.delivery_report d join case_scopes.case_scopes s using(scope_id) join ads.ads a using(ad_id) where s.case_id=? order by delivery_date, delivery_id", (cid,))
    for d in ds:
        print("DELIV", d['delivery_id'], d['scope_id'], d['ad_id'], d['delivery_date'], f"imp={d['impressions']} clk={d['clicks']} int={d['interactions']} vs={d['video_starts']} $={d['spend_usd']}", d['cta'], d['media_path'][-40:])
        for o in q(con, "select * from outcome_reports.outcome_reports where delivery_id=? order by reported_on, report_id", (d['delivery_id'],)):
            print("   OUT", o['report_id'], o['stage'], o['event'], o['count'], "rep", o['reported_on'], "settles", o['settles_on'], trunc(o['measurement_definition'], 100))
        for o in q(con, "select * from secondary_reports.secondary_reports where delivery_id=? order by reported_on", (d['delivery_id'],)):
            print("   SEC", o['report_id'], o['metric'], f"{o['numerator']}/{o['denominator']}", "win", o['window_days'], "rep", o['reported_on'], "settles", o['settles_on'])
        for o in q(con, "select * from video_segment_metrics.video_segment_metrics where delivery_id=? order by segment_start_ms", (d['delivery_id'],)):
            print("   VID", o['segment_report_id'], o['segment_start_ms'], o['segment_end_ms'], o['playbacks_at_start'], o['playbacks_at_end'], o['cta_clicks'], o['reported_on'])
        for o in q(con, "select * from ab_tests.ab_tests where delivery_id=?", (d['delivery_id'],)):
            print("   AB", o['comparison_id'], o['arm_id'], "rep", o['reported_on'])
    for l in q(con, "select l.* from ad_limits.ad_limits l join case_scopes.case_scopes s using(scope_id) where s.case_id=?", (cid,)):
        print("LIMIT", {k: trunc(v, 130) for k, v in l.items()})
