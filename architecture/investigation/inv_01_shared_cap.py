"""Shared-cap cases: request text caps vs per-ad limits vs scope caps. Read-only."""
from _h import *
R = reqs(); c = con()
ids = [k for k, v in LABELS.items() if v == "SHARED_CAP_ROLLOUT"]
shown = 0
for cid in ids:
    r = R[cid]; scopes, cells, lims = case_cells(r); lif = limits_in_force(lims, r["as_of"])
    caps = re.findall(r"shared cap published and effective on (\d{4}-\d\d-\d\d) (?:was|is) \$(\d+)", r["question"])
    vis = [(d, int(v)) for d, v in caps if d <= r["as_of"]]
    cur = max(vis)[1] if vis else None
    names = re.findall(r"shared cap covers (ad_\d+) and (ad_\d+)", r["question"])
    elig = [k for k in cells if scopes[k[0]]["eligible"]]
    sumlim = sum((lif[k]["max_spend_usd"] or 0) for k in elig if k in lif)
    print(f"{cid} asof={r['as_of']} B={r['budget_usd']} obj={r['objective']} caps={caps} in_force={cur} named={names} sum_perad_lim(elig)={sumlim} future_caps={[x for x in caps if x[0]>r['as_of']]}")
    if shown < 3:
        print("  Q:", r["question"]); shown += 1
        for k, cell in cells.items(): print(cell_line(k, cell, r, lif, scopes))
        for l in lims: print("   LIM", l["limit_id"], l["scope_id"], l["ad_id"], l["max_spend_usd"], l["remaining_capacity"], "eff", l["effective_on"], "rep", l["reported_on"], "|", l["reason"][:160])
