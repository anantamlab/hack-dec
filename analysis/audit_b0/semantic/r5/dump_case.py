"""Dump all dataset rows for one case (read-only). Usage: python dump_case.py case_N"""
import csv, sqlite3, sys, os, glob, re

D = "C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/dataset"
cid = sys.argv[1]
sys.stdout.reconfigure(encoding="utf-8")


def q(db, sql, args=()):
    c = sqlite3.connect(f"file:{D}/{db}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    r = [dict(x) for x in c.execute(sql, args)]
    c.close()
    return r


def p(tag, d):
    print(tag, {k: v for k, v in d.items() if v is not None})


req = [r for r in csv.DictReader(open(f"{D}/marketing_requests.csv", encoding="utf-8")) if r["case_id"] == cid][0]
for k, v in req.items():
    print(f"REQ {k}: {v}")
camp = req["campaign_id"]
for f in glob.glob(f"{D}/campaign_briefs/*.md"):
    t = open(f, encoding="utf-8").read()
    if f"`{camp}`" in t:
        print("BRIEF", os.path.basename(f))
        print(t)
scopes = q("case_scopes.sqlite", "select * from case_scopes where case_id=?", (cid,))
for s in scopes:
    p("SCOPE", s)
sids = [s["scope_id"] for s in scopes]
ph = ",".join("?" * len(sids))
dels = q("delivery_report.sqlite", f"select * from delivery_report where scope_id in ({ph})", sids)
for d in dels:
    p("DEL", d)
ads = sorted({d["ad_id"] for d in dels})
pa = q("ads.sqlite", "select * from ads where campaign_id=?", (camp,))
for a in pa:
    if a["ad_id"] in ads or a["ad_source"] == "peer":
        p("AD", a)
dids = [d["delivery_id"] for d in dels]
ph2 = ",".join("?" * len(dids))
for r in q("outcome_reports.sqlite", f"select * from outcome_reports where delivery_id in ({ph2}) order by delivery_id,event,reported_on", dids):
    p("OUT", r)
for r in q("secondary_reports.sqlite", f"select * from secondary_reports where delivery_id in ({ph2}) order by delivery_id,metric,reported_on", dids):
    p("SEC", r)
for r in q("ad_limits.sqlite", f"select * from ad_limits where scope_id in ({ph}) order by scope_id,ad_id,effective_on", sids):
    p("LIM", r)
for r in q("ab_tests.sqlite", f"select * from ab_tests where delivery_id in ({ph2})", dids):
    p("AB", r)
vs = q("video_segment_metrics.sqlite", f"select * from video_segment_metrics where delivery_id in ({ph2}) order by delivery_id,segment_start_ms", dids)
for r in vs:
    p("VS", r)
