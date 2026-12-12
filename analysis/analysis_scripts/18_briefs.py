"""Parse campaign briefs; compare with request fields (budget, deadline gap, success event, secondary)."""
import sys, os, re, glob, collections; sys.path.insert(0, os.path.dirname(__file__))
from common import *
import datetime as dt
B = {}
for f in sorted(glob.glob(os.path.join(DS, "campaign_briefs", "*.md"))):
    t = open(f, encoding="utf-8").read()
    cid = re.search(r"Campaign ID\*\*\s*`(campaign_\d+)`", t).group(1)
    fields = dict(re.findall(r"- \*\*(.+?)\*\*\s*(.+)", t))
    B[cid] = dict(file=os.path.basename(f), title=t.splitlines()[0], fields=fields, text=t)
print("briefs:", len(B), "distinct field names:", collections.Counter(k for v in B.values() for k in v['fields']))
rows = []
for cid, b in sorted(B.items()):
    fl = b['fields']; tot = re.search(r"USD\s*([\d,]+)", fl.get("Total budget", "")); ta = re.search(r"USD\s*([\d,]+)", fl.get("Testing allowance", ""))
    rows.append((cid, b['file'], int(tot.group(1).replace(",", "")) if tot else None, int(ta.group(1).replace(",", "")) if ta else None, fl.get("Decision deadline", "")[:60]))
for r in rows: print(r)
print("deadline texts:", collections.Counter(r[4] for r in rows))
req = requests(); reqs = requests(True)
by = collections.defaultdict(list)
for r in req + reqs: by[r['campaign_id']].append(r)
print("\nrequest budget_usd vs brief total/testing allowance:")
bad = 0
for cid, tot, ta in [(r[0], r[2], r[3]) for r in rows]:
    bs = [float(x['budget_usd']) for x in by[cid]]
    if max(bs) > tot: bad += 1
    print(f"  {cid}: brief total={tot} testing={ta} | request budgets min/max={min(bs):.0f}/{max(bs):.0f} n={len(bs)}", "<-- request budget > brief total" if max(bs) > tot else "")
print("campaigns where some request budget exceeds the brief total:", bad)
gap = collections.Counter((dt.date.fromisoformat(r['decision_deadline']) - dt.date.fromisoformat(r['as_of'])).days for r in req + reqs)
print("request deadline-as_of gaps:", gap)
# success event / secondary names across requests within a campaign
for cid in sorted(by)[:0]: pass
mult = {cid: (len({x['success_event'] for x in v}), len({x['secondary_metric'] for x in v}), len({(x['secondary_operator'], x['secondary_limit_pct']) for x in v})) for cid, v in by.items()}
print("campaigns with >1 success_event / secondary_metric / (op,limit) variants:", {k: v for k, v in mult.items() if v != (1, 1, 1)})
