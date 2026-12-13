"""Dump evidence rows for one case (read-only). Usage: python _dump_case.py case_N [--brief] [--peers]"""
import csv, sqlite3, sys, os, re, glob
M = "C:/Users/arsat/OneDrive/Desktop/hack-dec/hackerrank-orchestrate-december26/dataset"
case = sys.argv[1]
def db(n):
    return sqlite3.connect(f"file:{M}/{n}.sqlite?mode=ro", uri=True)
req = next(r for r in csv.DictReader(open(f"{M}/marketing_requests.csv", encoding="utf-8")) if r["case_id"] == case)
asof = req["as_of"]
print("REQ", {k: v for k, v in req.items() if k != "question"})
print("Q:", req["question"])
if "--brief" in sys.argv:
    for f in glob.glob(f"{M}/campaign_briefs/*.md"):
        t = open(f, encoding="utf-8").read()
        if re.search(r"\b" + req["campaign_id"] + r"\b", t):
            print("BRIEF", os.path.basename(f)); print(t)
def fut(d):
    return " [FUTURE]" if d and d > asof else ""
sc = db("case_scopes").execute("select * from case_scopes where case_id=?", (case,)).fetchall()
print("SCOPES (scope,country,region,audience,platform,channel,device,os,lang,age,elig,max)")
for r in sc: print(" ", r[0], r[2:])
sids = [r[0] for r in sc]
q = ",".join("?" * len(sids))
dl = db("delivery_report").execute(f"select * from delivery_report where scope_id in ({q}) order by scope_id", sids).fetchall()
print("DELIV (id,scope,date,impr,clk,inter,vstart,spend,ad)")
for r in dl: print(" ", r)
dids = [r[0] for r in dl]; qd = ",".join("?" * len(dids))
ads = sorted({r[8] for r in dl})
for r in db("ads").execute(f"select * from ads where ad_id in ({','.join('?'*len(ads))})", ads):
    print("AD", r[0], r[5], "| copy:", r[2], "| cta:", r[3], "| media:", (r[4] or "").replace("\n", " ; "))
print("OUTCOME (id,deliv,event,stage,count,rep,settles,def)")
for r in db("outcome_reports").execute(f"select * from outcome_reports where delivery_id in ({qd}) order by delivery_id,event,reported_on", dids):
    print(" ", r[:7], "|", r[7], fut(r[5]))
print("SECONDARY (id,deliv,metric,num,den,win,rep,settles)")
for r in db("secondary_reports").execute(f"select * from secondary_reports where delivery_id in ({qd}) order by delivery_id,metric,reported_on", dids):
    print(" ", r, fut(r[6]))
print("LIMITS (id,scope,ad,max,remcap,eff,rep,reason)")
for r in db("ad_limits").execute(f"select * from ad_limits where scope_id in ({q}) order by scope_id,ad_id,effective_on", sids):
    print(" ", r[:7], "|", r[7], fut(r[5]) or fut(r[6]))
print("ABTESTS")
for r in db("ab_tests").execute(f"select * from ab_tests where delivery_id in ({qd}) order by comparison_id,arm_id", dids):
    print(" ", r, fut(r[6]))
print("VIDEOSEG (id,deliv,start,end,pstart,pend,cta,rep)")
for r in db("video_segment_metrics").execute(f"select * from video_segment_metrics where delivery_id in ({qd}) order by delivery_id,segment_start_ms", dids):
    print(" ", r, fut(r[7]))
if "--peers" in sys.argv:
    for r in db("ads").execute("select * from ads where campaign_id=? and ad_source='peer'", (req["campaign_id"],)):
        print("PEERAD", r[0], r[6], "|", r[2], "|", r[3], "|", r[4])
        for d in db("delivery_report").execute("select * from delivery_report where ad_id=?", (r[0],)):
            print("   PD", d)
            for o in db("outcome_reports").execute("select * from outcome_reports where delivery_id=?", (d[0],)):
                print("     PO", o)
            for o in db("secondary_reports").execute("select * from secondary_reports where delivery_id=?", (d[0],)):
                print("     PS", o)
