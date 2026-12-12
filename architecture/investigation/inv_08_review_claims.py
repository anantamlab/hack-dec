"""Verification of claims made in the independent review (Astra 6.2). Read-only."""
from _h import *
import collections, glob
R = reqs(); c = con()
# (a) Finding 1: case_429 uses two separate secondary metrics / windows.
r = R["case_429"]; print("== case_429", r["secondary_metric"], r["secondary_operator"], r["secondary_limit_pct"]); print("  Q:", r["question"][:900])
rows = q(c, """select d.delivery_id, d.scope_id, d.ad_id, s.metric, s.numerator, s.denominator, s.window_days, s.reported_on
               from secondary_reports.secondary_reports s join delivery_report.delivery_report d using(delivery_id)
               join case_scopes.case_scopes cs using(scope_id) where cs.case_id='case_429' and s.reported_on<=? order by d.delivery_id, s.metric""", (r["as_of"],))
for x in rows: print("  ", dict(x))
# How many scored cases have >1 visible secondary metric name on eligible deliveries, and does the question name a second requirement?
multi = collections.Counter()
for cid, rq in R.items():
    ms = q(c, """select distinct s.metric from secondary_reports.secondary_reports s join delivery_report.delivery_report d using(delivery_id)
                 join case_scopes.case_scopes cs using(scope_id) where cs.case_id=? and s.reported_on<=?""", (cid, rq["as_of"]))
    if len(ms) > 1: multi[LABELS[cid]] += 1
print("== cases with more than one visible secondary metric:", dict(multi))
# (b) Finding 2 / Q2: impact of P-EVID. Eligible cells with confirmed passing secondary but primary not confirmed-positive.
st = collections.Counter()
for cid, rq in R.items():
    scopes, cells, lims = case_cells(rq); minev = "Require at least" in rq["question"]
    kinds = set()
    for k, cell in cells.items():
        m = cell_metrics(cell, rq)
        if scopes[k[0]]["eligible"] and m["meets"] and not (m["pstat"] == "confirmed" and m["n"]):
            kinds.add("pending" if m["pstat"] == "pending" else "unavailable" if m["pstat"] == "unavailable" else "zero")
    for kd in kinds: st[(kd, "min-evidence clause" if minev else "no such clause", LABELS[cid])] += 1
print("== cases where only P-EVID (not the secondary limit) stops a cell")
for k, v in sorted(st.items()): print("  ", k, v)
# (c) Q8 H-4: allowance against request budgets.
al = []
for p in glob.glob(os.path.join(ROOT, "dataset", "campaign_briefs", "*.md")):
    t = open(p, encoding="utf-8").read(); a = re.search(r"Testing allowance\*\*\s*(.*)", t); al.append(a.group(1))
nums = [int(re.search(r"USD ([\d,]+)", x).group(1).replace(",", "")) for x in al]
print("== allowance wording 'Up to USD N of the total':", sum(x.startswith("Up to USD") and "of the total" in x for x in al), "of", len(al), "min", min(nums), "max", max(nums), "| max scored budget", max(float(x["budget_usd"]) for x in R.values()))
# (d) Frame timing claim.
import av
vid = os.path.join(ROOT, "dataset", "media", "jbl", "soundgear-sisters-training-1022795287549995.mp4")
with av.open(vid) as cont:
    v = cont.streams.video[0]; ts = []
    for fr in cont.decode(v):
        ts.append(round(fr.time * 1000, 3))
        if len(ts) >= 5: break
    print("== first frame times (ms):", ts, "avg fps", float(v.average_rate), "frames", v.frames)
