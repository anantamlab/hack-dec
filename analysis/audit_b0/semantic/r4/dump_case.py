"""Dump all dataset rows for one case (read-only). Usage: python dump_case.py case_N [--brief]"""
import csv, sqlite3, sys, glob, os, re

D = "C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/dataset"
cid = sys.argv[1]
show_brief = "--brief" in sys.argv


def q(db, sql, args=()):
    con = sqlite3.connect(f"file:{D}/{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(sql, args)]
    con.close()
    return rows


def short(d, drop=()):
    return " | ".join(f"{k}={v}" for k, v in d.items() if k not in drop and v is not None)


req = next(r for r in csv.DictReader(open(f"{D}/marketing_requests.csv", encoding="utf-8")) if r["case_id"] == cid)
print("REQUEST:")
for k, v in req.items():
    print(f"  {k}: {v}")
if show_brief:
    for f in glob.glob(f"{D}/campaign_briefs/*.md"):
        t = open(f, encoding="utf-8").read()
        if f"`{req['campaign_id']}`" in t:
            print("BRIEF", os.path.basename(f))
            print(t)
scopes = q("case_scopes.sqlite", "select * from case_scopes where case_id=?", (cid,))
print("SCOPES:")
for s in scopes:
    print("  " + short(s, ("case_id",)))
sids = [s["scope_id"] for s in scopes]
ph = ",".join("?" * len(sids))
dels = q("delivery_report.sqlite", f"select * from delivery_report where scope_id in ({ph}) order by scope_id, ad_id", sids)
print("DELIVERIES:")
for d in dels:
    print("  " + short(d))
dids = [d["delivery_id"] for d in dels]
aids = sorted({d["ad_id"] for d in dels})
ph2 = ",".join("?" * len(dids))
print("OUTCOMES:")
for o in q("outcome_reports.sqlite", f"select * from outcome_reports where delivery_id in ({ph2}) order by delivery_id, event, reported_on", dids):
    print("  " + short(o))
print("SECONDARY:")
for o in q("secondary_reports.sqlite", f"select * from secondary_reports where delivery_id in ({ph2}) order by delivery_id, metric, reported_on", dids):
    print("  " + short(o))
print("AD_LIMITS:")
for o in q("ad_limits.sqlite", f"select * from ad_limits where scope_id in ({ph}) order by scope_id, ad_id, effective_on", sids):
    print("  " + short(o))
print("AB_TESTS:")
for o in q("ab_tests.sqlite", f"select * from ab_tests where delivery_id in ({ph2}) order by comparison_id, arm_id", dids):
    print("  " + short(o))
print("VIDEO_SEGMENTS:")
for o in q("video_segment_metrics.sqlite", f"select * from video_segment_metrics where delivery_id in ({ph2}) order by delivery_id, segment_start_ms", dids):
    print("  " + short(o))
print("ADS:")
ph3 = ",".join("?" * len(aids))
for o in q("ads.sqlite", f"select * from ads where ad_id in ({ph3})", aids):
    print("  " + short(o))
peers = q("ads.sqlite", "select ad_id, media_path from ads where campaign_id=? and ad_source='peer'", (req["campaign_id"],))
print("PEER_ADS_IN_CAMPAIGN:", peers)
