"""Multimodal requirement probes: placement-review ties, video-slot handoffs, played windows. Read-only."""
from _h import *
import sys
R = reqs(); c = con()
for cid in sys.argv[1:]:
    r = R[cid]; scopes, cells, lims = case_cells(r); lif = limits_in_force(lims, r["as_of"])
    print(f"##### {cid} {LABELS[cid]} asof={r['as_of']} B={r['budget_usd']} obj={r['objective']} sec={r['secondary_metric']}{r['secondary_operator']}{r['secondary_limit_pct']}")
    print("Q:", r["question"])
    ads = set()
    for k, cell in cells.items():
        print(cell_line(k, cell, r, lif, scopes)); ads.add(k[1])
        for d in cell["deliveries"]:
            segs = q(c, "select * from video_segment_metrics.video_segment_metrics where delivery_id=? order by segment_start_ms", (d["d"]["delivery_id"],))
            if segs: print("     segs", d["d"]["delivery_id"], [(s["segment_report_id"], s["segment_start_ms"], s["segment_end_ms"], s["playbacks_at_start"], s["playbacks_at_end"], s["cta_clicks"], s["reported_on"]) for s in segs])
            ab = q(c, "select * from ab_tests.ab_tests where delivery_id=?", (d["d"]["delivery_id"],))
            for a in ab: print("     AB", {k2: (str(v)[:230]) for k2, v in dict(a).items()})
    for l in lims: print("  LIM", l["limit_id"], l["scope_id"], l["ad_id"], l["max_spend_usd"], "eff", l["effective_on"], "rep", l["reported_on"], "|", l["reason"])
    for a in q(c, f"select * from ads.ads where ad_id in ({','.join('?'*len(ads))})", tuple(ads)):
        print("  AD", a["ad_id"], a["ad_source"], a["brand"], "| copy:", (a["ad_copy"] or "")[:400].replace("\n", " / "), "| cta:", a["cta"], "| media:", (a["media_path"] or "").replace("\n", ";"))
    peers = q(c, "select * from ads.ads where campaign_id=? and ad_source='peer'", (r["campaign_id"],))
    for a in peers: print("  PEER", a["ad_id"], a["brand"], "| copy:", (a["ad_copy"] or "")[:200].replace("\n", " / "), "| media:", a["media_path"])
