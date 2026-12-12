"""Tie archetypes (does a creative requirement decide the tie?) and min-evidence clause shape. Read-only."""
from _h import *
import collections
from fractions import Fraction
R = reqs()
arch = collections.Counter(); headroom_vs_text = []
for cid, r in R.items():
    scopes, cells, lims = case_cells(r)
    ok = collections.defaultdict(list)
    for k, cell in cells.items():
        m = cell_metrics(cell, r)
        if scopes[k[0]]["eligible"] and m["pstat"] == "confirmed" and m["n"] and m["meets"]:
            ok[(Fraction(str(round(cell["spend"], 2))), m["n"])].append((k, m))
    tied = [v for v in ok.values() if len(v) > 1]
    if tied:
        arch[(LABELS[cid], r["objective"], "requires-clause" if re.search(r"requires|required|must (show|use|keep)|signed placement note|handoff|approved", r["question"], re.I) else "no-clause")] += 1
print("== cases with eligible passing cells that have identical spend and outcome count")
for k, v in sorted(arch.items()): print("  ", k, v)
print("== min-evidence clause: N vs confirmed counts of eligible cells")
st = collections.Counter(); shown = 0
for cid, r in R.items():
    m_ = re.search(r"Require at least (\d+) confirmed outcomes", r["question"])
    if not m_: continue
    N = int(m_.group(1)); scopes, cells, lims = case_cells(r); lif = limits_in_force(lims, r["as_of"])
    ms = [(k, cell_metrics(c_, r)) for k, c_ in cells.items() if scopes[k[0]]["eligible"]]
    below = [k for k, m in ms if m["pstat"] == "confirmed" and m["n"] is not None and m["n"] < N]
    pend = [k for k, m in ms if m["pstat"] != "confirmed"]
    passing_below = [k for k, m in ms if m["pstat"] == "confirmed" and m["n"] is not None and m["n"] < N and m["meets"]]
    st[("has_confirmed_below_N", bool(below))] += 1; st[("has_pending_or_unavailable", bool(pend))] += 1; st[("below_N_and_passing_secondary", bool(passing_below))] += 1
    if shown < 2 and (below or pend):
        shown += 1; print(f" {cid} N={N} B={r['budget_usd']} Q: {r['question'][:260]}")
        for k, cell in cells.items(): print(cell_line(k, cell, r, lif, scopes))
for k, v in sorted(st.items()): print("  ", k, v)
