"""Dump all rows of one case (read-only). Usage: python dump_case.py case_N [--brief]"""
import csv, sqlite3, sys, glob, os, re

M = "C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/dataset"
cid = sys.argv[1]
show_brief = "--brief" in sys.argv


def db(name):
    return sqlite3.connect(f"file:{M}/{name}.sqlite?mode=ro", uri=True)


req = next(r for r in csv.DictReader(open(f"{M}/marketing_requests.csv", encoding="utf-8")) if r["case_id"] == cid)
asof = req["as_of"]
for k, v in req.items():
    print(f"{k}: {v}")

for f in glob.glob(f"{M}/campaign_briefs/*.md"):
    t = open(f, encoding="utf-8").read()
    if re.search(rf"\b{re.escape(req['campaign_id'])}\b", t):
        print("BRIEF", os.path.basename(f))
        if show_brief:
            print(t)
        else:
            for line in t.splitlines():
                if re.search(r"Campaign ID|Primary metric|Qualifying outcome|budget|Testing|deadline|Secondary|limit", line, re.I):
                    print("  ", line.strip()[:300])

fut = lambda d: " *FUTURE*" if d and d > asof else ""
sc = db("case_scopes")
scopes = sc.execute("select * from case_scopes where case_id=?", (cid,)).fetchall()
print("\nSCOPES")
for s in scopes:
    print(" ", s)
sids = [s[0] for s in scopes]
q = ",".join("?" * len(sids))
dl = db("delivery_report").execute(f"select * from delivery_report where scope_id in ({q}) order by scope_id, ad_id", sids).fetchall()
print("\nDELIVERIES (id, scope, date, impr, clicks, inter, vstarts, spend, ad)")
for d in dl:
    print(" ", d, fut(d[2]))
dids = [d[0] for d in dl]
qd = ",".join("?" * len(dids))
ads = sorted({d[8] for d in dl})
print("\nADS")
qa = ",".join("?" * len(ads))
for a in db("ads").execute(f"select * from ads where ad_id in ({qa})", ads):
    print(" ", a)
print("\nOUTCOMES")
for o in db("outcome_reports").execute(f"select * from outcome_reports where delivery_id in ({qd}) order by delivery_id, event, reported_on", dids):
    print(" ", o, fut(o[5]))
print("\nSECONDARY")
for o in db("secondary_reports").execute(f"select * from secondary_reports where delivery_id in ({qd}) order by delivery_id, metric, reported_on", dids):
    print(" ", o, fut(o[6]))
print("\nAD_LIMITS")
for o in db("ad_limits").execute(f"select * from ad_limits where scope_id in ({q}) order by scope_id, ad_id, effective_on", sids):
    print(" ", o, fut(o[5]), fut(o[6]))
print("\nAB_TESTS")
for o in db("ab_tests").execute(f"select * from ab_tests where delivery_id in ({qd}) order by comparison_id, arm_id", dids):
    print(" ", o, fut(o[6]))
print("\nVIDEO_SEGMENTS")
for o in db("video_segment_metrics").execute(f"select * from video_segment_metrics where delivery_id in ({qd}) order by delivery_id, segment_start_ms", dids):
    print(" ", o, fut(o[7]))
