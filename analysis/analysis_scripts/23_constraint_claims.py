"""Verify numeric claims in constraint_catalog.md. Read-only. Run: python -P -X utf8 23_constraint_claims.py"""
import os, sys, re, collections
sys.path.insert(0, os.path.dirname(__file__))
from common import attach_all, requests, q

con = attach_all()
req = requests()
sam = requests(True)
sc_case = {r["case_id"] for r in req}

print("-- scope caps (scored client scopes)")
sc = q(con, "select * from case_scopes.case_scopes where case_id is not null")
bud = {r["case_id"]: float(r["budget_usd"]) for r in req}
cnt = collections.Counter()
for s in sc:
    if s["case_id"] not in bud: continue
    e, c = s["eligible"], s["max_spend_usd"]
    if e == 0: cnt["inelig"] += 1; continue
    if c is None: cnt["elig_null"] += 1
    elif c == 0: cnt["elig_zero"] += 1
    else:
        cnt["elig_pos"] += 1
        cnt["pos_ge_budget" if c >= bud[s["case_id"]] else "pos_lt_budget"] += 1
print(dict(cnt))
print("ineligible with non-null cap:", sum(1 for s in sc if s["case_id"] in bud and s["eligible"] == 0 and s["max_spend_usd"] is not None))

print("-- ineligible vs nearest eligible sibling attr diffs")
attrs = ["country", "region", "audience", "platform", "channel", "device", "os", "language", "age_band"]
by = collections.defaultdict(list)
for s in sc:
    if s["case_id"] in bud: by[s["case_id"]].append(s)
dc = collections.Counter(); per_attr = collections.Counter(); n = 0
for cid, ss in by.items():
    el = [x for x in ss if x["eligible"] == 1]
    for x in ss:
        if x["eligible"] != 0 or not el: continue
        n += 1
        best = min(el, key=lambda y: sum(x[a] != y[a] for a in attrs))
        d = tuple(a for a in attrs if x[a] != best[a])
        dc[d] += 1
        for a in d: per_attr[a] += 1
print("n inelig with eligible sibling:", n)
for k, v in dc.most_common(8): print(v, k)
print("per attr:", dict(per_attr))

print("-- ad_limits versions")
al = q(con, "select * from ad_limits.ad_limits")
bk = collections.Counter((r["scope_id"], r["ad_id"]) for r in al)
print("versions per key:", collections.Counter(bk.values()))
print("effective==reported:", sum(r["effective_on"] == r["reported_on"] for r in al),
      "effective>reported:", sum(r["effective_on"] > r["reported_on"] for r in al),
      "effective<reported:", sum(r["effective_on"] < r["reported_on"] for r in al), "total", len(al))

print("-- briefs")
import glob
bf = glob.glob(os.path.join(os.path.dirname(__file__), "..", "..", "dataset", "campaign_briefs", "*"))
print(len(bf))
tw = []
for f in bf:
    t = open(f, encoding="utf-8", errors="replace").read()
    m = re.search(r"Testing allowance[^\d$]*\$?([\d,]+)", t)
    if m: tw.append(int(m.group(1).replace(",", "")))
print("testing allowance n", len(tw), "min", min(tw) if tw else None, "max", max(tw) if tw else None)

print("-- test-pricing text")
pat = re.compile(r"(per arm|each arm|for each arm|setup)", re.I)
print("scored requests with per-arm/setup wording:", sum(bool(pat.search(r["question"])) for r in req))
print("ad_limits reasons with per-arm/setup wording:", sum(bool(pat.search(r["reason"])) for r in al),
      "cases:", len({r["scope_id"] for r in al if pat.search(r["reason"])}))

print("-- named cases")
for cid in ["case_03", "case_17", "case_26", "case_36", "case_50", "case_138", "case_62"]:
    r = next((x for x in req + sam if x["case_id"] == cid), None)
    print(cid, "found" if r else "NOT FOUND", (r or {}).get("budget_usd"))

print("-- locales / scripts")
lang = collections.Counter(s["language"] for s in sc if s["case_id"] in bud)
print(lang.most_common(20))
ads = q(con, "select * from ads.ads")
print("ads with non-ascii-letter copy:", sum(1 for a in ads if re.search(r"[^\x00-\x7f]", " ".join(str(v) for v in a.values() if isinstance(v, str)))))
print("-- remaining_capacity")
print(collections.Counter(r["remaining_capacity"] for r in al if r["remaining_capacity"] is not None))
