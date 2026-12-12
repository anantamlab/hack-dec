"""Snapshots (multiple reports per delivery/event), null counts, event vocab, metric vocab, window days, definitions."""
import sys, os, collections; sys.path.insert(0, os.path.dirname(__file__))
from common import *
con = attach_all()
P = print
P("## outcome_reports: snapshots per (delivery,event)")
P(collections.Counter(r['n'] for r in q(con, "select count(*) n from outcome_reports.outcome_reports group by delivery_id,event")))
P("## stage x (count null) x (settles_on null):", q(con, "select stage, count is null as cnull, settles_on is null as snull, count(*) n from outcome_reports.outcome_reports group by 1,2,3"))
P("## events per stage (top):"); 
for r in q(con, "select stage,event,count(*) n, count(distinct delivery_id) d from outcome_reports.outcome_reports group by 1,2 order by 3 desc limit 14"): P("  ", r)
P("distinct funnel events:", con.execute("select count(distinct event) from outcome_reports.outcome_reports where stage='funnel'").fetchone()[0], " outcome events:", con.execute("select count(distinct event) from outcome_reports.outcome_reports where stage='outcome'").fetchone()[0])
P("## outcome events per delivery: ", collections.Counter((r['f'], r['o']) for r in q(con, "select sum(stage='funnel') f, sum(stage='outcome') o from (select distinct delivery_id,event,stage from outcome_reports.outcome_reports) group by delivery_id")))
P("## secondary snapshots per (delivery,metric):", collections.Counter(r['n'] for r in q(con, "select count(*) n from secondary_reports.secondary_reports group by delivery_id,metric")))
P("## secondary metrics per delivery:", collections.Counter(r['n'] for r in q(con, "select count(distinct metric) n from secondary_reports.secondary_reports group by delivery_id")))
P("## secondary window_days:", q(con, "select window_days, count(*) n from secondary_reports.secondary_reports group by 1"))
P("## secondary: num null/den zero:", q(con, "select numerator is null nn, denominator=0 dz, settles_on is null sn, count(*) n from secondary_reports.secondary_reports group by 1,2,3"))
P("## secondary num==den?", con.execute("select count(*) from secondary_reports.secondary_reports where numerator=denominator and denominator>0").fetchone()[0], " num=0:", con.execute("select count(*) from secondary_reports.secondary_reports where numerator=0").fetchone()[0])
P("## outcome zero counts:", con.execute("select count(*) from outcome_reports.outcome_reports where count=0").fetchone()[0], " null:", con.execute("select count(*) from outcome_reports.outcome_reports where count is null").fetchone()[0])
P("## measurement_definition non-null by stage:", q(con, "select stage, measurement_definition is null isnull, count(*) n from outcome_reports.outcome_reports group by 1,2"))
P("## delivery nulls: interactions null:", con.execute("select count(*) from delivery_report.delivery_report where interactions is null").fetchone()[0], "video_starts null:", con.execute("select count(*) from delivery_report.delivery_report where video_starts is null").fetchone()[0],
  "zero spend:", con.execute("select count(*) from delivery_report.delivery_report where spend_usd=0").fetchone()[0], "zero impr:", con.execute("select count(*) from delivery_report.delivery_report where impressions=0").fetchone()[0],
  "clicks>impr:", con.execute("select count(*) from delivery_report.delivery_report where clicks>impressions").fetchone()[0], "inter<clicks:", con.execute("select count(*) from delivery_report.delivery_report where interactions<clicks").fetchone()[0],
  "video_starts>impr:", con.execute("select count(*) from delivery_report.delivery_report where video_starts>impressions").fetchone()[0])
P("## spend dist:", q(con, "select min(spend_usd) mn, max(spend_usd) mx, avg(spend_usd) av from delivery_report.delivery_report"))
P("## ad has video media (mp4) vs video_starts non-null:", q(con, "select (a.media_path like '%.mp4') mp4, (d.video_starts is not null) vs, count(*) n from delivery_report.delivery_report d join ads.ads a using(ad_id) group by 1,2"))
P("## (delivery,event) multi-snapshot examples:")
for r in q(con, "select delivery_id,event,count(*) n from outcome_reports.outcome_reports group by 1,2 having n>1 limit 4"):
    P("  ", r, [(x['report_id'], x['count'], x['reported_on'], x['settles_on']) for x in q(con, "select * from outcome_reports.outcome_reports where delivery_id=? and event=? order by reported_on", (r['delivery_id'], r['event']))])
