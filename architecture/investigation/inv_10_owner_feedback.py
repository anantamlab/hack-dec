"""Phase 2 owner feedback: read-only measurements behind three review concerns. Analysis only: no agent logic.

A. Allocation precision: do budgets, caps, limits or text amounts carry cents?
B. Rollout obligations: how often do several legal vectors reach the same maximum total?
C. Creative compliance: where does a placement requirement live, and is its wording mandatory?
"""
import re, csv, os, json, collections
from _h import reqs, limits_in_force, LABELS, case_cells, cell_metrics, q, ROOT
from common import db

AMT = re.compile(r"\$\s?(\d[\d,]*)(\.\d+)?")


def frac_amounts(text):
    out = []
    for m in AMT.finditer(text or ""):
        if m.group(2) and int(m.group(2)[1:] or 0) != 0:
            out.append(text[max(0, m.start() - 45):m.end() + 25].replace("\n", " "))
    return out


print("== A. Allocation precision ==")
for sample in (False, True):
    R = reqs(sample)
    nonint_budget = [c for c, r in R.items() if float(r["budget_usd"]) != int(float(r["budget_usd"]))]
    hits = {c: frac_amounts(r["question"]) for c, r in R.items()}
    hits = {c: h for c, h in hits.items() if h}
    print(f"requests sample={sample}: n={len(R)} non-integer budgets={len(nonint_budget)} requests with a cent amount in text={len(hits)}")
    by_arch = collections.Counter(LABELS.get(c, "?") if not sample else "sample" for c in hits)
    print("   by archetype:", dict(by_arch))
    for c in list(hits)[:6]:
        print("   ", c, "|", hits[c][0])
lim = q(db("ad_limits"), "select limit_id, max_spend_usd, reason from ad_limits")
sc = q(db("case_scopes"), "select scope_id, max_spend_usd from case_scopes where max_spend_usd is not null")
print("ad_limits rows:", len(lim), "non-integer max_spend:", sum(1 for l in lim if l["max_spend_usd"] is not None and l["max_spend_usd"] != int(l["max_spend_usd"])))
print("scope caps:", len(sc), "non-integer:", sum(1 for s in sc if s["max_spend_usd"] != int(s["max_spend_usd"])))
lh = {l["limit_id"]: frac_amounts(l["reason"]) for l in lim}
lh = {k: v for k, v in lh.items() if v}
print("limit reason texts with a cent amount:", len(lh))
for k in list(lh)[:6]:
    print("   ", k, "|", lh[k][0])
# Which cent amounts are prices of a fundable unit (block, reservation, package) and which are unit economics?
PRICE = re.compile(r"(block|reservation|package|slot|booking|bundle)[^.$]{0,60}\$\s?\d[\d,]*\.\d*[1-9]|\$\s?\d[\d,]*\.\d*[1-9]\d*[^.$]{0,40}(block|reservation|package|slot|booking|bundle)", re.I)
allq = {**reqs(False), **reqs(True)}
pq = [c for c, r in allq.items() if PRICE.search(r["question"])]
pl = [l["limit_id"] for l in lim if PRICE.search(l["reason"])]
print("texts where a cent amount stands next to a fundable-unit word: requests", len(pq), "limit rows", len(pl))
for c in pq[:4]:
    m = PRICE.search(allq[c]["question"]); print("   ", c, "|", allq[c]["question"][max(0, m.start() - 20):m.end() + 20])
for k in pl[:4]:
    r = next(l for l in lim if l["limit_id"] == k); m = PRICE.search(r["reason"]); print("   ", k, "|", r["reason"][max(0, m.start() - 20):m.end() + 20])
so = list(csv.DictReader(open(os.path.join(ROOT, "dataset", "sample_output.csv"), encoding="utf-8", newline="")))
al = [a["allocation_usd"] for r in so for a in json.loads(r["allocations_json"])]
print("worked allocations:", len(al), "non-integer:", sum(1 for a in al if a != int(a)))

print("\n== B. Rollout: equivalent maximum vectors ==")
# For each scored case: legal passing cells (eligible, secondary confirmed and passing, cap > 0), their individual caps,
# and whether the budget is below the sum of caps with two or more such cells. Then every split of the budget
# over those cells that respects the caps reaches the same maximum total.
multi = 0; n_cases = 0; ex = []
for c, r in reqs(False).items():
    scopes, cells, lims = case_cells(r)
    lif = limits_in_force(lims, r["as_of"])
    caps = []
    for key, cell in cells.items():
        s = scopes[key[0]]
        if not s["eligible"]:
            continue
        m = cell_metrics(cell, r)
        if m["meets"] is not True:
            continue
        cap = float(r["budget_usd"])
        if s["max_spend_usd"] is not None:
            cap = min(cap, s["max_spend_usd"])
        l = lif.get(key)
        if l is not None and l["max_spend_usd"] is not None:
            cap = min(cap, l["max_spend_usd"])
        if l is not None and l["remaining_capacity"] == 0:
            cap = 0
        if cap > 0:
            caps.append(cap)
    n_cases += 1
    if len(caps) >= 2 and sum(caps) > float(r["budget_usd"]):
        multi += 1
        if len(ex) < 4:
            ex.append((c, r["budget_usd"], caps))
print(f"scored cases: {n_cases}; cases with >= 2 legal passing cells whose caps sum above the budget: {multi}")
for e in ex:
    print("   ", e)
r91 = reqs(False).get("case_91")
if r91:
    print("case_91 budget", r91["budget_usd"], "|", r91["question"][:420])
duty = re.compile(r"up to (their|its|the) (applicable )?(cap|limit)s?|fully fund|fund .{0,40} first", re.I)
dq = [c for c, r in reqs(False).items() if duty.search(r["question"])]
print("scored requests with rollout-duty wording (count only, not a routing rule):", len(dq), dq[:8])

print("\n== C. Placement requirement wording ==")
pl_cases = [c for c in reqs(False) if LABELS.get(c) == "PLACEMENT_REVIEW_CREATIVE_REQUIREMENT"]
print("scored PLACEMENT_REVIEW_CREATIVE_REQUIREMENT:", len(pl_cases))
mand = re.compile(r"\b(must|required|requires|requirement|only if|cannot|may not|not eligible|has to)\b", re.I)
nreq = sum(1 for c in pl_cases if mand.search(reqs(False)[c]["question"]))
print("  with mandatory wording in the request text:", nreq)
for c in pl_cases[:2]:
    r = reqs(False)[c]
    print("  ", c, "|", r["question"][:520])
    scopes, cells, lims = case_cells(r)
    for l in lims[:3]:
        if l["reported_on"] <= r["as_of"]:
            print("      limit", l["limit_id"], l["effective_on"], "|", l["reason"][:260])
