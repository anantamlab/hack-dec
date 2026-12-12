"""H-3 ties, H-6 2025 deliveries, min-evidence binding. Read-only."""
from _h import *
import collections
from fractions import Fraction
R = reqs()
print("== H-3 ties (equal exact cost per outcome among eligible, confirmed, passing cells)")
tie_kind = collections.Counter(); ex = []
for cid, r in R.items():
    if r["objective"] != "cost_per_outcome": continue
    scopes, cells, lims = case_cells(r); lif = limits_in_force(lims, r["as_of"])
    ok = []
    for k, cell in cells.items():
        m = cell_metrics(cell, r)
        if scopes[k[0]]["eligible"] and m["pstat"] == "confirmed" and m["n"] and m["meets"]:
            ok.append((Fraction(str(round(cell["spend"], 2))) / m["n"], k, m, cell))
    by = collections.defaultdict(list)
    for f, k, m, cell in ok: by[f].append((k, m, cell))
    best = min(by) if by else None
    for f, lst in by.items():
        if len(lst) > 1:
            def room(k):
                cap = scopes[k[0]]["max_spend_usd"]; l = lif.get(k); B = float(r["budget_usd"])
                return min(x for x in [B, cap, l["max_spend_usd"] if l else None] if x is not None)
            rooms = [room(k) for k, m, c in lst]; B = float(r["budget_usd"])
            same_scope = len({k[0] for k, m, c in lst}) == 1
            kind = ("best" if f == best else "nonbest", "same_scope" if same_scope else "diff_scope", "matters" if (f == best and (max(rooms) >= B or same_scope) and len(ok) > 1) else "maybe_not",
                    "same_n" if len({m["n"] for k, m, c in lst}) == 1 else "diff_n", "same_sec" if len({(m["num"], m["den"]) for k, m, c in lst}) == 1 else "diff_sec")
            tie_kind[kind] += 1
            if len(ex) < 3 or cid == "case_61": ex.append((cid, r, lst, rooms))
for k, v in sorted(tie_kind.items()): print("  ", k, v)
for cid, r, lst, rooms in ex[:4]:
    print(f" {cid} {LABELS[cid]} B={r['budget_usd']} Q: {r['question'][:330]}")
    for (k, m, c), rm in zip(lst, rooms): print(f"    {k} n={m['n']} spend={c['spend']:.2f} sec={m['num']}/{m['den']} room={rm}")
print("== H-6 deliveries dated in a year before as_of year")
st = collections.Counter(); gaps = []
import datetime as dt
for cid, r in R.items():
    scopes, cells, lims = case_cells(r)
    old = new = 0
    for k, cell in cells.items():
        for d in cell["deliveries"]:
            g = (dt.date.fromisoformat(r["as_of"]) - dt.date.fromisoformat(d["d"]["delivery_date"])).days
            if g > 180: old += 1; gaps.append(g)
            else: new += 1
    if old: st["cases_with_old"] += 1; st["all_old" if not new else "mixed"] += 1
print("  ", dict(st), "gap days min/median/max:", min(gaps), sorted(gaps)[len(gaps)//2], max(gaps))
print("  requests with wording about recency (recent|stale|last year|2025|current flight|older):", sum(bool(re.search(r"recent|stale|last year|2025|older|outdated", r["question"], re.I)) for r in R.values()))
ex6 = [cid for cid, r in R.items() if re.search(r"2025|last year|stale|older", r["question"], re.I)][:2]
for cid in ex6: print("   ", cid, R[cid]["as_of"], R[cid]["question"][:420])
