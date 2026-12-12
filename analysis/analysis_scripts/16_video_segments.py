"""Video segment metrics integrity: contiguity, overlap, monotonic playbacks, bounds vs real video duration, CTA rate per 100 playbacks."""
import sys, os, json, collections; sys.path.insert(0, os.path.dirname(__file__))
from common import *
con = attach_all(); req = {r['case_id']: r for r in requests() + requests(True)}; sample = {r['case_id'] for r in requests(True)}
info = json.load(open(os.path.join(os.path.dirname(__file__), "..", "raw", "media_inventory.json")))
rows = q(con, "select v.*, a.media_path, a.ad_id, s.case_id, s.eligible, d.video_starts from video_segment_metrics.video_segment_metrics v join delivery_report.delivery_report d using(delivery_id) join ads.ads a using(ad_id) join case_scopes.case_scopes s using(scope_id) order by v.delivery_id, v.segment_start_ms")
g = collections.defaultdict(list)
for r in rows: g[r['delivery_id']].append(r)
c = collections.Counter(); ex = collections.defaultdict(list)
def flag(k, grp, d): c[(grp, k)] += 1; ex[k].append(d) if len(ex[k]) < 3 else None
for did, segs in g.items():
    case = segs[0]['case_id']; grp = "SAMPLE" if case in sample else "SCORED"; c[(grp, "deliveries_with_segments")] += 1
    dur = info.get(segs[0]['media_path'].split("\n")[0], {}).get("duration_s")
    flag("segments_n=%d" % len(segs), grp, did)
    for a, b in zip(segs, segs[1:]):
        if b['segment_start_ms'] < a['segment_end_ms']: flag("overlapping_segments", grp, did)
        elif b['segment_start_ms'] > a['segment_end_ms']: flag("gap_between_segments", grp, did)
        if a['playbacks_at_end'] != b['playbacks_at_start']: flag("chain_break_playbacks_end!=next_start", grp, did)
    if segs[0]['segment_start_ms'] != 0: flag("first_segment_not_at_0ms", grp, did)
    if dur and max(s['segment_end_ms'] for s in segs) / 1000 > dur + 0.05: flag("segment_end_beyond_video_duration", grp, did)
    if segs[0]['video_starts'] is not None and segs[0]['playbacks_at_start'] != segs[0]['video_starts']: flag("first_playbacks_!=delivery.video_starts", grp, did)
    if any(s['cta_clicks'] is None for s in segs): flag("cta_clicks_null", grp, did)
    if any(s['cta_clicks'] == 0 for s in segs): flag("cta_clicks_zero_measured", grp, did)
    if any(s['playbacks_at_start'] == 0 for s in segs): flag("zero_playbacks_at_start_(rate_undefined)", grp, did)
    if any(s['playbacks_at_end'] == s['playbacks_at_start'] for s in segs): flag("no_dropoff_in_segment", grp, did)
    if any(s['reported_on'] > req[case]['as_of'] for s in segs): flag("segment_reported_after_as_of", grp, did)
    if not segs[0]['eligible']: flag("segments_on_ineligible_scope", grp, did)
    if len({s['reported_on'] for s in segs}) > 1: flag("mixed_reported_on_within_delivery", grp, did)
for (grp, k), n in sorted(c.items()): print(f"{grp:6s} {n:4d} {k}  {ex[k] if grp=='SCORED' and n else ''}")
print("segment len ms dist:", collections.Counter((r['segment_end_ms'] - r['segment_start_ms']) for r in rows).most_common(8))
print("deliveries w/ video ads but no segments:", q(con, "select count(*) n from delivery_report.delivery_report d join ads.ads a using(ad_id) where a.media_path like '%.mp4' and d.delivery_id not in (select delivery_id from video_segment_metrics.video_segment_metrics)")[0]['n'])
# precision traps: ms boundaries at second boundaries vs sub-second
print("non-1000ms-aligned boundaries:", sum(1 for r in rows if r['segment_start_ms'] % 1000 or r['segment_end_ms'] % 1000), "of", len(rows))
