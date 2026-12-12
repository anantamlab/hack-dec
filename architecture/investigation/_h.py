"""Shared read-only helpers for Phase 2 investigations. Reuses the Phase 1 loaders. Analysis only: no agent logic."""
import sys, os, json, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "analysis", "analysis_scripts"))
from common import requests, q, ROOT  # noqa
from evidence import con, case_cells, cell_metrics  # noqa
LABELS = json.load(open(os.path.join(ROOT, "analysis", "raw", "archetype_labels.json"), encoding="utf-8"))
def reqs(sample=False):
    return {r["case_id"]: r for r in requests(sample)}
def limits_in_force(lims, asof):
    """Latest version per (scope, ad) with reported_on<=as_of and effective_on<=as_of."""
    out = {}
    for l in lims:
        if l["reported_on"] <= asof and l["effective_on"] <= asof:
            k = (l["scope_id"], l["ad_id"])
            if k not in out or (l["effective_on"], l["reported_on"]) >= (out[k]["effective_on"], out[k]["reported_on"]):
                out[k] = l
    return out
def cell_line(key, cell, req, lif, scopes):
    m = cell_metrics(cell, req); sc = scopes[key[0]]
    l = lif.get(key)
    return (f"  {key[0]}/{key[1]} elig={sc['eligible']} cap={sc['max_spend_usd']} lim={l['max_spend_usd'] if l else None}"
            f" rc={l['remaining_capacity'] if l else None} spend={cell['spend']:.2f} n={m['n']}({m['pstat']}) cpo={m['cpo'] and round(m['cpo'],2)}"
            f" sec={m['num']}/{m['den']}({m['sstat']}) meets={m['meets']} ndel={len(cell['deliveries'])}")
