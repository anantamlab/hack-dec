"""Evidence for H-1 (NULL cap), H-2 (remaining_capacity), H-3 (ties), H-4 (testing allowance), H-6 (2025 deliveries). Read-only."""
from _h import *
import collections, csv, glob
R = reqs(); S = reqs(True); c = con()
# ---- H-1
print("== H-1 NULL scope cap on eligible scopes")
arch = collections.Counter(); nolim = []; cap_words = collections.Counter()
for cid, r in R.items():
    scopes, cells, lims = case_cells(r); lif = limits_in_force(lims, r["as_of"])
    for sid, s in scopes.items():
        if s["eligible"] and s["max_spend_usd"] is None:
            keys = [k for k in cells if k[0] == sid]
            has = [k for k in keys if k in lif]
            arch[(LABELS[cid], "limit" if has else "no_limit")] += 1
            if not has: nolim.append((cid, sid, keys))
            for w in ["shared cap", "available room", "cap", "ceiling", "limit", "block", "reservation"]:
                if w in r["question"].lower(): cap_words[w] += 1
for k, v in sorted(arch.items()): print("  ", k, v)
print("  wording in those requests:", dict(cap_words))
for cid, sid, keys in nolim[:4]:
    r = R[cid]; scopes, cells, lims = case_cells(r); lif = limits_in_force(lims, r["as_of"])
    print(f" {cid} {LABELS[cid]} B={r['budget_usd']} obj={r['objective']} Q: {r['question'][:520]}")
    for k, cell in cells.items(): print(cell_line(k, cell, r, lif, scopes))
    print("   all limits:", [(l['scope_id'], l['ad_id'], l['max_spend_usd'], l['effective_on'], l['reported_on']) for l in lims])
# among no-limit scopes: would budget be absorbed elsewhere anyway?
# ---- H-2
print("== H-2 remaining_capacity rows")
rows = q(c, "select l.*, s.case_id from ad_limits.ad_limits l join case_scopes.case_scopes s using(scope_id) where remaining_capacity is not null")
cnt = collections.Counter((x["remaining_capacity"], x["max_spend_usd"]) for x in rows); print("  (rc, max_spend):", dict(cnt))
for x in rows:
    if x["remaining_capacity"] != 0 or x["case_id"] in ("case_62",):
        print("  ", x["case_id"], x["limit_id"], x["scope_id"], x["ad_id"], x["max_spend_usd"], x["remaining_capacity"], x["effective_on"], "|", x["reason"])
so = {r["case_id"]: r for r in csv.DictReader(open(os.path.join(ROOT, "dataset", "sample_output.csv"), encoding="utf-8", newline=""))}
r1 = S["case_01"]; print("  case_01 budget", r1["budget_usd"], "success_event", r1["success_event"], "Q:", r1["question"][:400])
print("  case_01 alloc:", so["case_01"]["allocations_json"], "unalloc", so["case_01"]["unallocated_budget_usd"])
print("  case_01 rationale:", so["case_01"]["rationale"])
scopes, cells, lims = case_cells(r1); lif = limits_in_force(lims, r1["as_of"])
for k, cell in cells.items():
    if scopes[k[0]]["eligible"]: print(cell_line(k, cell, r1, lif, scopes))
# ---- H-4
print("== H-4 testing allowance")
print("  'allowance' in scored questions:", sum("allowance" in r["question"].lower() for r in R.values()), "in sample questions:", sum("allowance" in r["question"].lower() for r in S.values()),
      "in sample outputs:", sum("allowance" in json.dumps(v).lower() for v in so.values()))
briefs = {}
for p in glob.glob(os.path.join(ROOT, "dataset", "campaign_briefs", "*.md")):
    t = open(p, encoding="utf-8").read(); m = re.search(r"campaign_\d+", t); a = re.search(r"Testing allowance[^\d$]*\$?([\d,]+)", t)
    briefs[m.group(0)] = (int(a.group(1).replace(",", "")) if a else None, os.path.basename(p))
p0 = glob.glob(os.path.join(ROOT, "dataset", "campaign_briefs", "*.md"))[0]; print("  brief sample:\n" + open(p0, encoding="utf-8").read()[:1500])
for cid, v in so.items():
    for cmp_ in json.loads(v["comparisons_json"]):
        if "estimated_cost_usd" in cmp_:
            print("  ", cid, "B", S[cid]["budget_usd"], "allowance", briefs[S[cid]["campaign_id"]][0], {k: cmp_.get(k) for k in ["estimated_cost_usd", "available_for_test_usd", "fits_budget", "fits_deadline"]})
